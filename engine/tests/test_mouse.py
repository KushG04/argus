import io
import numpy as np
import pytest
from argus_engine.mouse import Mock, Mouse
from argus_engine.tracking import Frame, Hand, replay


def sample(t, state="point", x=.5, y=.3):
    if state == "lost":
        return Frame(t, [])
    p = np.zeros((21, 3))
    p[:, :2] = [.5, .7]
    p[0, 1] = .9
    p[4, :2] = [.25, .55]
    p[8, :2] = [x, y]
    if state in ("right", "scroll"):
        p[12, :2] = [.62, .3]
    if state in ("left", "right", "near"):
        p[4] = p[12 if state == "right" else 8]
        if state == "near":
            p[4, 0] += .07
    return Frame(t, [Hand(0, "Right", p)])


def run(*steps, relative=False):
    out = Mock()
    mouse = Mouse(out, (101, 101), relative)
    mouse.active = True
    data = "".join(sample(i*80, *s).encode() for i, s in enumerate([(), (), (), *steps]))
    for frame in replay(io.StringIO(data)):
        mouse.step(frame)
    mouse.stop()
    return out.actions


@pytest.mark.parametrize("name", ["left", "right"])
def test_click(name):
    assert run((name,), (name,), ())[-1] == (name,)


def test_double():
    assert run(("left",), (), ("left",), ())[-2:] == [("left",), ("second_click",)]


def test_near_and_loss():
    assert all(a[0] == "move" for a in run(("near",), (), ("left",), ("lost",), ()))


@pytest.mark.parametrize("end", [[], [("lost",)], [()], [("right",)]])
def test_drag(end):
    actions = run(*([("left",)] * 5), ("left", .6), *end)
    assert [a[0] for a in actions] == ["move", "down", "move", "up"]


def test_scroll():
    assert run(("scroll",), ("scroll", .6), ("scroll", .6, .4))[-2:] == [
        ("scroll", 1, 0), ("scroll", 0, -1)]


def test_motion():
    assert run(("point", .6), relative=True)[-1] == ("move", 56, 50)
    assert run(("point", .6))[-1][1] == 55


@pytest.mark.parametrize("reason", ["escape", "timeout", "eof"])
def test_supervisor(reason):
    from threading import Event
    from argus_engine.platform_mac import supervise

    frames = [sample(i*80, *s) for i, s in enumerate([(), (), ()] + [("left",)]*5 + [("left", .6)])]

    class Pipe:
        time = 0

        def poll(self, timeout):
            if not frames:
                self.time += 250
                return reason == "eof"
            return True

        def recv(self):
            if not frames:
                raise EOFError
            f = frames.pop(0)
            self.time = f.ms
            return f.ms, f

    pipe, out, stop = Pipe(), Mock(), Event()
    supervise(pipe, stop, Mouse(out, (100, 100)), lambda: not frames and reason == "escape", lambda: pipe.time)
    assert stop.is_set()
    assert [a[0] for a in out.actions][-3:] == ["down", "move", "up"]


def test_failsafe_release():
    from unittest.mock import Mock as Backend
    from argus_engine.platform_mac import PyAutoGUI
    api = Backend(FAILSAFE=True)
    controller = PyAutoGUI(api)
    controller.emit("down")
    controller.emit("move", 4, 5)
    controller.release()
    controller.release()
    api.mouseUp.assert_called_once()
    api.dragTo.assert_called_once_with(4, 5, mouseDownUp=False)
    assert api.FAILSAFE
