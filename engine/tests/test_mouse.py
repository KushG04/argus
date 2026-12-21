import io
import numpy as np
import pytest
from argus_engine.mouse import Mock, Mouse
from argus_engine.tracking import Frame, Hand, replay


def sample(t, state="point", x=.5, y=.3, shift=0.):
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
    p[:, 0] += shift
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


def drag_steps():
    # Translate the whole hand after a hold, preserving fingertip contact.
    return [("left",)] * 5 + [("left", .5, .3, shift) for shift in (.05, .08)]


@pytest.mark.parametrize("end", [[], [("lost",)], [()], [("right",)]])
def test_drag(end):
    actions = run(*drag_steps(), *end)
    assert [a[0] for a in actions] == ["move", "down", "move", "up"]


def test_scroll():
    assert run(("scroll",), ("scroll", .6), ("scroll", .6, .4))[-2:] == [
        ("scroll", -90, 0), ("scroll", 0, 90)]


def test_motion():
    assert run(("point", .6), relative=True)[-1] == ("move", 56, 50)
    assert run(("point", .6))[-1][1] == 55


@pytest.mark.parametrize("reason", ["escape", "timeout", "eof"])
def test_supervisor(reason):
    from threading import Event
    from argus_engine.platform_mac import supervise

    frames = [sample(i*80, *s) for i, s in enumerate([(), (), ()] + drag_steps())]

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


@pytest.mark.parametrize("drag", [False, True])
@pytest.mark.parametrize(("target", "expected"), [
    ((0, 0), (4, 4)), ((1511, 0), (1500, 4)),
    ((0, 981), (4, 970)), ((1511, 981), (1500, 970)),
    ((756, 0), (756, 0)), ((756, 981), (756, 981)),
    ((756, 491), (756, 491)), ((-12, 1400), (4, 970)),
])
def test_safe_quartz_movement(target, expected, drag):
    from unittest.mock import Mock as Backend
    from argus_engine.platform_mac import PyAutoGUI
    api, q = Backend(FAILSAFE=True), Backend()
    controller = PyAutoGUI(api, q, (1512, 982))
    if drag:
        controller.emit("down")
    controller.emit("move", *target)
    api.failSafeCheck.assert_called_once()
    kind = q.kCGEventLeftMouseDragged if drag else q.kCGEventMouseMoved
    q.CGEventCreateMouseEvent.assert_called_once_with(None, kind, expected, q.kCGMouseButtonLeft)
    q.CGEventPost.assert_called_once_with(q.kCGHIDEventTap, q.CGEventCreateMouseEvent.return_value)
    assert api.FAILSAFE


def test_manual_corner_stop_releases_drag():
    from unittest.mock import Mock as Backend
    from argus_engine.platform_mac import PyAutoGUI
    api, q = Backend(FAILSAFE=True), Backend()
    api.position.return_value = (0, 0)
    api.failSafeCheck.side_effect = RuntimeError("corner")
    controller = PyAutoGUI(api, q, (1512, 982))
    controller.emit("down")
    with pytest.raises(RuntimeError, match="corner"):
        controller.emit("move", 250, 300)
    q.CGEventPost.assert_not_called()
    controller.release()
    controller.release()
    q.CGEventCreateMouseEvent.assert_called_once_with(None, q.kCGEventLeftMouseUp, (0, 0),
                                                    q.kCGMouseButtonLeft)
    q.CGEventPost.assert_called_once()
    assert api.FAILSAFE


@pytest.mark.parametrize("relative", [False, True])
@pytest.mark.parametrize("rest", ["thumb_on_middle", "relaxed_middle", "relaxed_ring"])
def test_relaxed_pointing_moves_without_pinch(relative, rest):
    out = Mock()
    mouse = Mouse(out, (1001, 801), relative, kind="one-euro")
    mouse.active = True
    for i in range(18):
        frame = sample(i * 33, x=.4 + i * .012)
        p = frame.hands[0].points
        if rest == "thumb_on_middle":
            p[4] = p[12]
        else:
            p[12 if rest == "relaxed_middle" else 16, 1] = .65
        mouse.step(frame)
    assert len(out.actions) >= 12
    assert all(a[0] == "move" for a in out.actions)
    assert out.actions[-1][1] - out.actions[0][1] > 120


def test_fist_and_palm_do_not_move():
    out = Mock()
    mouse = Mouse(out, (1001, 801))
    mouse.active = True
    for i in range(18):
        frame = sample(i * 33)
        p = frame.hands[0].points
        p[[8, 12, 16, 20], 1] = .7 if i < 9 else .3
        mouse.step(frame)
    assert not out.actions


def test_resting_thumb_release_cannot_right_click():
    mouse = Mouse(Mock(), (1001, 801))
    mouse.active = True
    for i in range(16):
        frame = sample(i * 33)
        p = frame.hands[0].points
        p[10, 1], p[12, 1] = .58, .62
        if 7 <= i <= 12:
            p[4] = p[12]
        mouse.step(frame)
    assert [a[0] for a in mouse.out.actions] == ["move"] * 11


@pytest.mark.parametrize(("ax", "monitor", "reason"), [
    (False, True, "Accessibility"),
    (True, False, "Input Monitoring"),
    (False, False, "Accessibility and Input Monitoring"),
    (True, True, "RuntimeError: Display unavailable"),
])
def test_worker_reports_actual_failure(monkeypatch, ax, monitor, reason):
    import sys
    from threading import Event
    from unittest.mock import Mock as Stub
    from argus_engine import platform_mac

    appkit = Stub()
    monkeypatch.setitem(sys.modules, "AppKit", appkit)
    framework = Stub()
    framework.AXIsProcessTrusted.return_value = ax
    quartz = Stub()
    quartz.CGPreflightListenEventAccess.return_value = monitor
    api = Stub()
    api.size.side_effect = RuntimeError("Display unavailable")
    monkeypatch.setitem(sys.modules, "Quartz", quartz)
    monkeypatch.setitem(sys.modules, "pyautogui", api)
    monkeypatch.setattr(platform_mac.ctypes, "CDLL", lambda _: framework)
    pipe, report, stop = Stub(), Stub(), Event()
    platform_mac.worker(pipe, stop, False, handshake=True, errors=report)
    appkit.NSApplication.sharedApplication.return_value.setActivationPolicy_.assert_called_once_with(
        appkit.NSApplicationActivationPolicyProhibited)
    report.send.assert_called_once()
    assert reason in report.send.call_args.args[0]
    pipe.send.assert_not_called()
    assert stop.is_set()


@pytest.mark.parametrize("relative", [False, True])
def test_minute_of_corner_sweeps(relative):
    """Drive the full gesture path on a virtual 1512×982 display at 30 FPS."""
    from types import SimpleNamespace
    from argus_engine.platform_mac import PyAutoGUI

    positions = []

    def guard():
        if positions:
            x, y = positions[-1]
            assert x not in (0, 1511) or y not in (0, 981)

    api = SimpleNamespace(failSafeCheck=guard)
    quartz = SimpleNamespace(
        kCGEventMouseMoved=5, kCGMouseButtonLeft=0, kCGHIDEventTap=0,
        CGEventCreateMouseEvent=lambda source, kind, xy, button: xy,
        CGEventPost=lambda tap, xy: positions.append(xy),
    )
    mouse = Mouse(PyAutoGUI(api, quartz, (1512, 982)), (1512, 982),
                  relative, kind="one-euro", sensitivity=3)
    mouse.active = True
    for i in range(1801):
        # Translate a pointing hand, preserving its finger geometry.
        frame = sample(i * 1000 // 30)
        frame.hands[0].points[:, :2] += [.36 * np.sin(i / 20), .2 + .36 * np.cos(i / 20)]
        mouse.step(frame)
    guard()
    assert len(positions) > 1750
    assert {(4, 4), (1500, 4), (4, 970), (1500, 970)} <= set(positions)


@pytest.mark.parametrize("name", ["left", "right"])
def test_click_dispatches_only_on_release(name):
    from unittest.mock import Mock as Backend
    from argus_engine.platform_mac import PyAutoGUI
    from unittest.mock import call
    api, q = Backend(), Backend()
    api.position.return_value = (401, 177)
    mouse = Mouse(PyAutoGUI(api, q, (800, 600)), (800, 600))
    mouse.active = True
    for t in range(0, 480, 80):
        mouse.step(sample(t, "point" if t < 240 else name))
    q.CGEventSetIntegerValueField.assert_not_called()
    q.reset_mock()
    q.CGEventCreateMouseEvent.side_effect = ["down", "up"]
    mouse.step(sample(480))
    button = q.kCGMouseButtonRight if name == "right" else q.kCGMouseButtonLeft
    down, up = ((q.kCGEventRightMouseDown, q.kCGEventRightMouseUp) if name == "right"
                else (q.kCGEventLeftMouseDown, q.kCGEventLeftMouseUp))
    assert q.CGEventCreateMouseEvent.call_args_list == [
        call(None, kind, (401, 177), button) for kind in (down, up)]
    assert q.CGEventPost.call_args_list == [call(q.kCGHIDEventTap, event) for event in ("down", "up")]


def calibrated_sequence(steps):
    mouse = Mouse(Mock(), (1512, 982), pinch=.23, release=.60, kind="one-euro")
    mouse.active = True
    for i, state in enumerate(["point"] * 6 + steps):
        frame = sample(i * 33)
        p = frame.hands[0].points
        if state == "bent":
            # The fingertip curls just below its middle joint during contact.
            p[6, 1], p[8, 1] = .56, .58
            p[4] = p[8]
        elif state == "depth":
            p[4] = p[8]
            p[4, 2] = .054
        elif state == "opening":
            p[6, 1], p[8, 1] = .56, .53
            p[4] = [.33, .53, 0]
        elif state == "released":
            p[4] = [.4, .3, 0]
        elif state == "fist":
            p[4, 1], p[8, 1] = .76, .76
            p[4, 0] = .5
        else:
            frame = sample(i * 33, state)
        mouse.step(frame)
    return [a[0] for a in mouse.out.actions if a[0] != "move"]


@pytest.mark.parametrize("steps,expected", [
    (["bent"]*5 + ["point"], ["left"]),
    (["depth"]*4 + ["point"], ["left"]),
    (["left"]*4 + ["opening", "point"], ["left"]),
    (["left"]*4 + ["opening"]*4 + ["point"], ["left"]),
    (["left"]*4 + ["released"]*18, ["left"]),
    (["right"]*5 + ["scroll", "point"], ["right"]),
    (["fist"]*5 + ["point"], []),
    (["left"]*4 + ["lost", "point"], []),
    (["near"]*5 + ["point"], []),
    (["left"]*4 + ["opening"]*8 + ["point"], []),
])
def test_pinch_transitions(steps, expected):
    assert calibrated_sequence(steps) == expected


def test_pinch_approach_holds_target():
    mouse = Mouse(Mock(), (1512, 982), kind="one-euro")
    mouse.active = True
    for t in range(0, 200, 33):
        mouse.step(sample(t))
    original = mouse.out.actions[-1]
    mouse.step(sample(231, "near", x=.47, y=.34))
    for t in range(264, 397, 33):
        mouse.step(sample(t, "left", x=.45, y=.38))
    mouse.step(sample(429))
    assert mouse.out.actions[-2:] == [original, ("left",)]


def test_native_second_click_and_feedback():
    from unittest.mock import Mock as Backend, call
    from argus_engine.platform_mac import PyAutoGUI
    q, api = Backend(), Backend()
    api.position.return_value = (51, 32)
    q.CGEventCreateMouseEvent.side_effect = ["down", "up"]
    controller = PyAutoGUI(api, q, (800, 600))
    controller.feedback = Backend()
    controller.emit("second_click")
    api.failSafeCheck.assert_called_once()
    assert q.CGEventSetIntegerValueField.call_args_list == [
        call(event, q.kCGMouseEventClickState, 2) for event in ("down", "up")]
    controller.feedback.assert_called_once_with("second_click")


def test_click_failure_still_posts_up_without_success_feedback():
    from unittest.mock import Mock as Backend, call
    from argus_engine.platform_mac import PyAutoGUI
    q, api = Backend(), Backend()
    api.position.return_value = (51, 32)
    q.CGEventCreateMouseEvent.side_effect = ["down", "up"]
    q.CGEventPost.side_effect = [RuntimeError("failed"), None]
    controller = PyAutoGUI(api, q, (800, 600))
    controller.feedback = Backend()
    with pytest.raises(RuntimeError):
        controller.emit("left")
    assert q.CGEventPost.call_args_list == [call(q.kCGHIDEventTap, e) for e in ("down", "up")]
    controller.feedback.assert_not_called()


@pytest.mark.parametrize("extent", [982, 1512])
def test_margin_keeps_small_reversals_responsive(extent):
    from argus_engine.platform_mac import safe_coordinate
    values = [safe_coordinate(i, extent) for i in range(extent)]
    assert values[0] == 4 and values[-1] == extent - 12
    assert values[1] > values[0] and values[-2] < values[-1]
    assert set(np.diff(values)) == {0, 1}
    assert values[64:-64] == list(range(64, extent - 64))


@pytest.mark.parametrize("age", [67, 100, 150, 151])
def test_delayed_release_never_clicks(age):
    from threading import Event
    from unittest.mock import Mock as Stub
    from argus_engine.platform_mac import supervise

    pipe, stop, out = Stub(), Event(), Mock()
    stamps = iter([0, 50, 100, 150, 180, 250])
    clock = [0]

    def recv():
        stamp = next(stamps, None)
        if stamp is None:
            raise EOFError
        clock[0] = stamp + (age if stamp == 250 else 0)
        return stamp, sample(stamp, "left" if stamp == 180 else "point")

    pipe.recv.side_effect = recv
    supervise(pipe, stop, Mouse(out, (100, 100)), lambda: False, lambda: clock[0])
    assert stop.is_set()
    assert [a[0] for a in out.actions] == ["move"]


def test_bottom_pinch_keeps_hovered_icon():
    mouse = Mouse(Mock(), (1512, 982), kind="one-euro")
    mouse.active = True
    for i in range(14):
        state = "left" if 9 <= i <= 12 else "point"
        frame = sample(i*33, state)
        p = frame.hands[0].points
        p[:, 1] += .44
        if i == 7:
            target = mouse.out.actions[-1]
            assert target[2] > 900
        if i in (7, 8):
            p[8, 0] += .035
            p[4] = p[8] + [.115, 0, 0]
        mouse.step(frame)
    assert mouse.out.actions[-2:] == [target, ("left",)]


def test_dock_click_releases_at_same_point_even_if_interrupted(monkeypatch):
    from unittest.mock import Mock as Backend, call
    from argus_engine import platform_mac
    q, api = Backend(), Backend()
    api.position.return_value = (760, 953)
    q.CGEventCreateMouseEvent.side_effect = ["down", "up"]
    def interrupt(seconds):
        assert seconds == .035
        assert q.CGEventPost.call_count == 1
        raise RuntimeError("interrupted")
    monkeypatch.setattr(platform_mac, "sleep", interrupt)
    with pytest.raises(RuntimeError, match="interrupted"):
        platform_mac.PyAutoGUI(api, q, (1512, 982)).emit("left")
    assert q.CGEventPost.call_args_list == [call(q.kCGHIDEventTap, e) for e in ("down", "up")]
    assert all(c.args[2] == (760, 953) for c in q.CGEventCreateMouseEvent.call_args_list)


def test_dock_press_duration(monkeypatch):
    from unittest.mock import Mock as Backend
    from argus_engine import platform_mac
    q, api = Backend(), Backend()
    api.position.return_value = (760, 953)
    q.CGEventCreateMouseEvent.side_effect = ["down", "up"]
    q.CGEventGetTimestamp.return_value = 500
    monkeypatch.setattr(platform_mac, "sleep", lambda _: None)
    monkeypatch.setattr(platform_mac, "monotonic_ns", iter([100, 35000100]).__next__)
    platform_mac.PyAutoGUI(api, q, (1512, 982)).emit("left")
    q.CGEventSetTimestamp.assert_called_once_with("up", 35000500)
    assert q.CGEventPost.call_count == 2
