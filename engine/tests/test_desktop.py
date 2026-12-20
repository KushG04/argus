import base64
import io
import os
import sys
from queue import SimpleQueue
from threading import Event

import pytest

from argus_engine import desktop


@pytest.mark.parametrize("end", ["1 stop\n", "2 activate\n", ""])
def test_commands(monkeypatch, end):
    queue, stop = SimpleQueue(), Event()
    monkeypatch.setattr(sys, "stdin", io.StringIO("1 activate\n1 pause\n" + end))
    desktop.commands(queue, stop)
    assert stop.is_set()
    assert [queue.get_nowait(), queue.get_nowait()] == ["activate", "pause"]
    assert queue.empty()


@pytest.mark.parametrize("calibrate", [False, True])
def test_preview(monkeypatch, calibrate):
    path = os.getenv("ARGUS_TEST_IMAGE")
    if not path:
        pytest.skip("Requires MediaPipe test image")
    from argus_engine import vision

    image = vision.cv2.imread(path)
    frames = []
    done = Event()

    def source(slot, stop, *args):
        stop.wait(.02)
        slot.append((vision.now(), image))

    def listen(queue, stop):
        if calibrate:
            queue.put("activate")
        done.wait(4)
        stop.set()

    def receive(state, **payload):
        frames.append((state, payload))
        done.set()

    monkeypatch.setattr(vision, "capture", source)
    monkeypatch.setattr(desktop, "commands", listen)
    monkeypatch.setattr(desktop, "send", receive)
    # Never allow this integration test to spawn an OS controller.
    monkeypatch.setattr(desktop, "worker", lambda *_: pytest.fail("Unexpected input worker"))
    desktop.run(0, 30, False, {"kind": "one-euro", "neutral": [.5, .5]}, calibrate)
    state, data = frames[0]
    assert state == ("calibrating" if calibrate else "preview")
    if calibrate:
        assert data["guide"]["step"] == 0
    else:
        assert data["cursor"] is None
    assert len(data["hands"]) == 2
    assert base64.b64decode(data["image"]).startswith(b"\xff\xd8")


def test_latest_overwrites_and_disconnect_clears():
    slot = desktop.Latest()
    for n in range(100):
        slot.append(n)
    assert slot.take(0) == 99
    assert slot.take(0) is None
    slot.append(100)
    slot.clear()
    assert slot.take(0) is None
    slot.close()
    slot.append(101)
    assert slot.take(0) is None


def test_slow_publisher_keeps_only_the_newest_preview():
    from types import SimpleNamespace

    started, resume, done, stop = Event(), Event(), Event(), Event()
    received = []

    def send(state, image):
        received.append(image)
        if image == 1:
            started.set()
            resume.wait(2)
        else:
            done.set()

    pub = desktop.Publisher(send, stop)
    try:
        for i in range(1, 101):
            pub.slot.append(SimpleNamespace(state="preview", data={}, encode=lambda n=i: n))
            if i == 1:
                assert started.wait(1)
        resume.set()
        assert done.wait(1)
        assert received == [1, 100]
    finally:
        resume.set()
        pub.close()
    assert not pub.thread.is_alive()


def test_broken_preview_pipe_stops_control():
    from types import SimpleNamespace

    stop = Event()

    def fail(*args, **kwargs):
        raise BrokenPipeError

    pub = desktop.Publisher(fail, stop)
    pub.slot.append(SimpleNamespace(state="active", data={}, encode=lambda: "sample"))
    assert stop.wait(1)
    pub.close()
    assert isinstance(pub.error, BrokenPipeError)


def test_background_command_does_not_arm(monkeypatch):
    queue, stop = SimpleQueue(), Event()
    monkeypatch.setattr(sys, "stdin", io.StringIO("1 background\n1 foreground\n1 stop\n"))
    desktop.commands(queue, stop)
    assert [queue.get_nowait(), queue.get_nowait()] == ["background", "foreground"]
    assert stop.is_set() and queue.empty()
