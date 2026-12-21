"""Synthetic sequences and mocked platform dispatch only."""
from unittest.mock import Mock as Stub, call

import pytest

from argus_engine.commands import COMMANDS
from argus_engine.desktop import ClickFeedback
from argus_engine.mouse import Mock, Mouse
from argus_engine.platform_mac import PyAutoGUI
from test_mouse import sample


def hand(ms, shape, dx=0., dy=0.):
    frame = sample(ms)
    p = frame.hands[0].points
    p[:, 1] -= .15
    for tip, x in zip((8, 12, 16, 20), (.41, .47, .53, .59)):
        p[tip, :2] = [x, .27 if shape == "palm" else .60]
    p[:, :2] += [dx, dy]
    return frame


def armed(shape="palm"):
    mouse = Mouse(Mock(), (1440, 900))
    mouse.active = True
    for t in range(0, 301, 33):
        mouse.step(hand(t, shape))
    assert mouse.commands.armed
    assert not mouse.out.actions
    return mouse


@pytest.mark.parametrize("source,target,command", [
    ("palm", "fist", "open_launcher"), ("fist", "palm", "close_launcher")])
def test_launcher_transition(source, target, command):
    mouse = armed(source)
    mouse.step(sample(mouse.last + 33))  # transitional pointing frame
    for _ in range(40):
        mouse.step(hand(mouse.last + 33, target))
    assert mouse.out.actions == [(command,)]


@pytest.mark.parametrize("dx,dy,expected", [
    (-1, 0, "desktop_right"), (1, 0, "desktop_left"),
    (0, -1, "mission_control"), (0, 1, "app_expose")])
@pytest.mark.parametrize("interval", [17, 33, 67])
def test_swipe(dx, dy, expected, interval):
    mouse = armed()
    for i in range(15):
        d = min(.2, i*interval/1000)
        mouse.step(hand(mouse.last + interval, "palm", dx*d, dy*d))
    assert mouse.out.actions == [(expected,)]
    assert ClickFeedback.labels[expected] == COMMANDS[expected]


@pytest.mark.parametrize("case", ["pause", "lost", "two", "id", "gap", "unknown"])
def test_no_command_across_interrupt(case):
    mouse = armed()
    frame = sample(mouse.last + 33)
    if case == "pause":
        mouse.stop()
    elif case == "lost":
        frame.hands.clear()
    elif case == "two":
        other = sample(frame.ms).hands[0]
        other.id = 1
        frame.hands.append(other)
    elif case == "id":
        frame.hands[0].id = 2
    elif case == "gap":
        frame.ms += 200
    else:
        frame.hands[0].points[:] = 0
    mouse.step(frame)
    for _ in range(15):
        mouse.step(hand(mouse.last + 33, "fist"))
    assert not mouse.out.actions


@pytest.mark.parametrize("dx,dy", [(.04, .02), (.2, .19), (-.16, .18)])
def test_small_motion_and_diagonals_do_nothing(dx, dy):
    mouse = armed()
    for _ in range(30):
        mouse.step(hand(mouse.last + 33, "palm", dx, dy))
    assert not mouse.out.actions


def test_short_pose_cannot_arm_or_switch_desktops():
    mouse = Mouse(Mock(), (1440, 900))
    mouse.active = True
    for i in range(4):
        mouse.step(hand(i*33, "palm"))
    for i in range(4, 12):
        mouse.step(hand(i*33, "palm", .22))
    assert not mouse.out.actions


@pytest.fixture
def backend(monkeypatch):
    api, q, run = Stub(), Stub(), Stub()
    monkeypatch.setattr("argus_engine.platform_mac.sleep", lambda _: None)
    monkeypatch.setattr("argus_engine.platform_mac.subprocess.run", run)
    q.kCGEventFlagMaskControl = 1 << 18
    q.kCGEventFlagMaskSecondaryFn = 1 << 23
    q.CGEventCreateKeyboardEvent.side_effect = ["down", "up"]
    q.CGWindowListCopyWindowInfo.return_value = []
    out = PyAutoGUI(api, q, (1440, 900))
    out.feedback = Stub()
    return out, run


@pytest.mark.parametrize("action,key", [("desktop_left", 123), ("desktop_right", 124), ("app_expose", 125)])
def test_control_arrow(backend, action, key):
    out, run = backend
    out.emit(action)
    q = out.q
    assert q.CGEventCreateKeyboardEvent.call_args_list == [call(None, key, b) for b in (True, False)]
    assert q.CGEventSetFlags.call_args_list == [call(e, 8650752) for e in ("down", "up")]
    assert q.CGEventPost.call_count == 2
    out.feedback.assert_called_once_with(action)
    run.assert_not_called()


def test_key_up_even_if_post_raises(backend):
    out, _ = backend
    out.q.CGEventPost.side_effect = [RuntimeError("interrupt"), None]
    with pytest.raises(RuntimeError):
        out.emit("desktop_left")
    assert out.q.CGEventPost.call_args.args[1] == "up"
    out.feedback.assert_not_called()


@pytest.mark.parametrize("action,args", [
    ("open_launcher", ["Apps.app"]),
    ("mission_control", ["Mission Control.app"])])
def test_native_command(backend, action, args):
    out, run = backend
    out.emit(action)
    assert run.call_args.args[0] == ["/usr/bin/open", "/System/Applications/" + args[0], *args[1:]]
    out.feedback.assert_called_once_with(action)


def test_close_never_sends_global_escape(backend):
    out, run = backend
    out.emit("close_launcher")
    out.feedback.assert_called_once_with("launcher_hidden")
    out.q.CGEventPost.assert_not_called()
    out.q.CGEventPostToPid.assert_not_called()
    run.assert_not_called()


def test_close_only_targets_visible_launcher(backend):
    out, run = backend
    out.q.CGWindowListCopyWindowInfo.return_value = [
        {"kCGWindowOwnerName": "Spotlight", "kCGWindowOwnerPID": 42,
         "kCGWindowBounds": {"Width": 600, "Height": 500}}]
    out.emit("open_launcher")
    run.assert_not_called()
    out.q.CGWindowListCopyWindowInfo.side_effect = [out.q.CGWindowListCopyWindowInfo.return_value, []]
    out.emit("close_launcher")
    assert out.q.CGEventPostToPid.call_args_list == [call(42, e) for e in ("down", "up")]
    out.q.CGEventPost.assert_not_called()


def test_ready_feedback_once_and_rearm_after_launcher():
    mouse = Mouse(Mock(), (1440, 900))
    notices = []
    mouse.feedback = notices.append
    mouse.active = True
    for i, shape in enumerate(["palm"]*10 + ["fist"]*35 + ["palm"]*10):
        mouse.step(hand(i*33, shape))
    assert notices == ["palm_ready", "fist_ready"]
    assert mouse.out.actions == [("open_launcher",), ("close_launcher",)]


@pytest.mark.parametrize("remaining_pid", [42, 43])
def test_launcher_dismisses_search_only_in_original_process(backend, remaining_pid):
    out, run = backend
    q = out.q

    def window(pid, height):
        return [{"kCGWindowOwnerName": "Spotlight", "kCGWindowOwnerPID": pid,
                 "kCGWindowBounds": {"Width": 640, "Height": height}}]

    q.CGWindowListCopyWindowInfo.side_effect = [window(42, 540), window(remaining_pid, 62)]
    q.CGEventCreateKeyboardEvent.side_effect = ["down", "up", "down2", "up2"]
    out.emit("close_launcher")
    expected = [call(42, "down"), call(42, "up")]
    if remaining_pid == 42:
        expected += [call(42, "down2"), call(42, "up2")]
    assert q.CGEventPostToPid.call_args_list == expected
    assert all(c.args[1] == 53 for c in q.CGEventCreateKeyboardEvent.call_args_list)
    q.CGEventPost.assert_not_called()
    run.assert_not_called()


@pytest.mark.parametrize("dx,dy,expected", [
    (-1, 0, "app_previous"), (1, 0, "app_next"),
    (0, -1, "fullscreen"), (0, 1, "minimize")])
@pytest.mark.parametrize("interval", [17, 33, 67])
def test_fist_swipe(dx, dy, expected, interval):
    mouse = armed("fist")
    for i in range(15):
        d = min(.2, i*interval/1000)
        mouse.step(hand(mouse.last + interval, "fist", dx*d, dy*d))
    assert mouse.out.actions == [(expected,)]
    assert ClickFeedback.labels[expected] == COMMANDS[expected]


@pytest.mark.parametrize("action,key,flags", [
    ("minimize", 46, 1 << 20), ("fullscreen", 3, (1 << 20) | (1 << 18))])
def test_window_command(backend, action, key, flags):
    out, run = backend
    q = out.q
    q.kCGEventFlagMaskCommand = 1 << 20
    out.emit(action)
    assert q.CGEventCreateKeyboardEvent.call_args_list == [call(None, key, b) for b in (True, False)]
    assert q.CGEventSetFlags.call_args_list == [call(e, flags) for e in ("down", "up")]
    assert q.CGEventPost.call_args_list == [call(q.kCGHIDEventTap, e) for e in ("down", "up")]
    out.feedback.assert_called_once_with(action)
    run.assert_not_called()


@pytest.mark.parametrize("action", ["app_next", "app_previous", "fullscreen", "minimize"])
def test_window_gestures_never_dispatch_during_drag(backend, action):
    out, run = backend
    out.held = True
    out.emit(action)
    run.assert_not_called()
    out.q.CGEventPost.assert_not_called()
    out.feedback.assert_called_once_with("command_failed")


def test_diagonal_fist_does_not_minimize_or_switch():
    mouse = armed("fist")
    for i in range(12):
        mouse.step(hand(mouse.last + 33, "fist", .017*i, .017*i))
    assert not mouse.out.actions


def picker():
    mouse = armed("fist")
    for x in (.06, .11, .16, .2):
        mouse.step(hand(mouse.last + 33, "fist", x))
    assert mouse.out.actions == [("app_next",)]
    return mouse


@pytest.mark.parametrize("interval", [17, 33, 67])
def test_picker_tracks_fist_without_recentering(interval):
    mouse = picker()
    for x in (.22, .24, .26, .27, .29, .32, .33, .34, .31, .28, .25, .24):
        mouse.step(hand(mouse.last + interval, "fist", x))
    for _ in range(8):
        mouse.step(hand(mouse.last + interval, "palm", .24))
    assert mouse.out.actions == [("app_next",)] * 3 + [("app_previous",), ("app_select",)]
    assert not mouse.commands.switching


def test_picker_ignores_jitter_spikes_and_pose_changes():
    mouse = picker()
    for x in (.21, .19, .28, .20, .18, .21):
        mouse.step(hand(mouse.last + 33, "fist", x))
    mouse.step(hand(mouse.last + 33, "palm", .1))
    for x in (.08, .08, -.2, -.2, -.2):
        mouse.step(hand(mouse.last + 33, "fist", x))
    assert mouse.out.actions == [("app_next",)]


def test_picker_fast_motion_stops_when_hand_stops():
    mouse = picker()
    for _ in range(10):
        mouse.step(hand(mouse.last + 33, "fist", .05))
    assert mouse.out.actions == [("app_next",), ("app_previous",)]


@pytest.mark.parametrize("case", ["lost", "pause", "gap", "second_hand", "timeout", "unknown"])
def test_picker_cancel(case):
    mouse = picker()
    if case == "pause":
        mouse.stop()
    elif case == "timeout":
        for _ in range(95):
            mouse.step(hand(mouse.last + 33, "fist", .2))
    else:
        frame = hand(mouse.last + 33, "fist", .2)
        if case == "lost":
            frame.hands.clear()
        elif case == "gap":
            frame.ms += 220
        elif case == "second_hand":
            other = sample(frame.ms).hands[0]
            other.id = 1
            frame.hands.append(other)
        else:
            frame.hands[0].points[:] = 0
        mouse.step(frame)
    mouse.stop()
    assert mouse.out.actions == [("app_next",), ("app_cancel",)]


def switch_keys(q):
    q.kCGEventFlagMaskCommand = 1 << 20
    q.kCGEventFlagMaskShift = 1 << 17
    q.CGEventCreateKeyboardEvent.side_effect = lambda _, key, down: (key, down)


def test_native_picker_holds_command_and_steps_both_ways(backend):
    out, run = backend
    q = out.q
    switch_keys(q)
    out.emit("app_next")
    out.emit("app_previous")
    out.emit("app_select")
    out.release()
    assert [c.args[1] for c in q.CGEventPost.call_args_list] == [
        (55, True), (48, True), (48, False), (48, True), (48, False), (55, False)]
    assert [c.args[1] for c in q.CGEventSetFlags.call_args_list] == [
        1 << 20, 0, 1 << 20, 1 << 20, 9 << 17, 9 << 17]
    assert out.command_up is None
    run.assert_not_called()


@pytest.mark.parametrize("failure", ["tab", "escape", "none"])
def test_picker_releases_command_even_on_failure(backend, failure):
    out, _ = backend
    q = out.q
    switch_keys(q)
    def post(_, event):
        if event == ({"tab": 48, "escape": 53}.get(failure), True):
            raise RuntimeError("interrupted")
    q.CGEventPost.side_effect = post
    if failure == "none":
        out.emit("app_previous")
        out.release()
    else:
        with pytest.raises(RuntimeError):
            out.emit("app_previous")
            out.emit("app_cancel")
    out.release()
    events = [c.args[1] for c in q.CGEventPost.call_args_list]
    assert events[-1] == (55, False)
    assert events.count((55, False)) == 1
    if failure != "tab":
        assert events[-3:-1] == [(53, True), (53, False)]
