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


def test_preview(monkeypatch):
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
        done.wait(4)
        stop.set()

    def receive(state, **payload):
        frames.append((state, payload))
        done.set()

    monkeypatch.setattr(vision, "capture", source)
    monkeypatch.setattr(desktop, "commands", listen)
    monkeypatch.setattr(desktop, "send", receive)
    desktop.run(0, 30, False)
    state, data = frames[0]
    assert state == "preview"
    assert len(data["hands"]) == 2
    assert base64.b64decode(data["image"]).startswith(b"\xff\xd8")
