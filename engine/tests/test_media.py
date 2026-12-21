"""Synthetic hands only. Never post events or open the camera."""
from unittest.mock import Mock, call

import numpy as np
import pytest

from argus_engine.desktop import ClickFeedback
from argus_engine.mouse import Mouse, Mock as Recorder, pose
from argus_engine.platform_mac import PyAutoGUI
from test_mouse import sample
from test_commands import armed, hand


def rock(ms, dx=0., dy=0., angle=0.):
    frame = sample(ms)
    h = frame.hands[0]
    p = h.points[:, :2]
    p[:, 1] -= .15
    p[6], p[18] = [.42, .46], [.58, .50]
    p[8], p[20] = [.38, .32], [.62, .39]
    p[4] = p[12]  # thumb rests on the curled middle finger
    origin = h.center
    c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    p[:] = (p - origin) @ [[c, s], [-s, c]] + origin + [dx, dy]
    return frame


def ready():
    mouse = Mouse(Recorder(), (1440, 900))
    mouse.active = True
    mouse.feedback = Mock()
    for t in range(0, 201, 33):
        mouse.step(rock(t))
    mouse.feedback.assert_called_once_with("rock_ready")
    assert not mouse.out.actions
    return mouse


@pytest.mark.parametrize("dt", [17, 33, 67])
@pytest.mark.parametrize("dx,dy,turn,expected", [
    (.17, 0, 0, "next_track"), (-.17, 0, 0, "previous_track"),
    (0, .10, 0, "volume_down"), (0, -.10, 0, "volume_up"),
    (.02, 0, 24, "brightness_up"), (0, .02, -24, "brightness_down"),
])
def test_rock_gesture(dt, dx, dy, turn, expected):
    mouse = ready()
    for i in range(1, 75):
        f = min(1., i * dt / 200)
        mouse.step(rock(mouse.last + dt, dx*f, dy*f, turn*f))
    assert mouse.out.actions == [(expected,)]
    assert expected in ClickFeedback.labels


@pytest.mark.parametrize("motion", [(.15, .15, 0), (.15, 0, 30), (.05, .03, 4)])
def test_ambiguous_motion_never_becomes_play_pause(motion):
    mouse = ready()
    for _ in range(40):
        mouse.step(rock(mouse.last + 33, *motion))
    assert not mouse.out.actions


def test_adjustment_stays_on_one_axis_and_reverses():
    mouse = ready()
    for angle, y in [(23, 0), (47, 0), (47, .12), (23, .12)]:
        for _ in range(8):
            mouse.step(rock(mouse.last + 33, dy=y, angle=angle))
    assert mouse.out.actions == [("brightness_up",), ("brightness_up",), ("brightness_down",)]


def shaka(ms, shift=0.):
    frame = hand(ms, "fist", shift)
    p = frame.hands[0].points
    p[3, :2] = [.38 + shift, .57]
    p[4, :2] = [.27 + shift, .52]
    p[18, :2] = [.61 + shift, .46]
    p[20, :2] = [.68 + shift, .35]
    return frame


def peace(ms, shift=0.):
    frame = sample(ms, "scroll", shift=shift)
    frame.hands[0].points[:, 1] -= .15
    frame.hands[0].points[8, 0] -= .07
    return frame


def active():
    mouse = Mouse(Recorder(), (1440, 900))
    mouse.active = True
    return mouse


@pytest.mark.parametrize("dt", [17, 33, 67])
def test_direct_shaka_on_entry_once(dt):
    mouse = active()
    for t in range(0, 1800, dt):
        mouse.step(shaka(t, max(0, .18 - t / 1000)))
        assert mouse.out.actions == ([] if t < 350 else [("play_pause",)])


def test_fist_to_peace_no_longer_toggles():
    mouse = armed("fist")
    for _ in range(35):
        mouse.step(peace(mouse.last + 33))
    assert not mouse.out.actions


@pytest.mark.parametrize("pose", ["palm", "fist", "none"])
def test_peace_without_ready_fist_never_toggles(pose):
    mouse = active()
    if pose != "none":
        for t in range(0, 160, 33):
            mouse.step(hand(t, pose))
    for t in range(165, 1800, 33):
        mouse.step(peace(t))
    assert not mouse.out.actions


def test_peace_interrupted_by_tracking_loss():
    mouse = armed("fist")
    start = mouse.last
    for i in range(1, 35):
        t = start + i * 33
        mouse.step(sample(t, "lost") if i == 4 else peace(t))
    assert not mouse.out.actions


def test_brief_v_during_palm_opening_is_not_playback():
    mouse = armed("fist")
    for _ in range(3):
        mouse.step(peace(mouse.last + 33))
    for _ in range(8):
        mouse.step(hand(mouse.last + 33, "palm"))
    assert mouse.out.actions == [("close_launcher",)]


def test_moving_v_after_fist_cancels_playback():
    mouse = armed("fist")
    for i in range(45):
        mouse.step(peace(mouse.last + 33, min(.25, .015*i)))
    assert mouse.out.actions
    assert all(action[0] == "scroll" for action in mouse.out.actions)


def test_moving_v_scrolls_and_pause_does_not_toggle():
    mouse = active()
    for i in range(50):
        mouse.step(peace(i*33, min(.2, .015*i)))
    assert mouse.out.actions
    assert all(action[0] == "scroll" for action in mouse.out.actions)


def test_parallel_fingers_are_scroll_even_after_long_hold():
    mouse = active()
    for t in range(0, 1300, 33):
        mouse.step(sample(t, "scroll"))
    assert not mouse.out.actions
    assert mouse.mode == "scroll"


def test_rock_requires_both_outer_fingers_and_curled_pair():
    h = rock(0).hands[0]
    assert pose(h, "") == "rock"
    for tip in (8, 12, 16, 20):
        h = rock(0).hands[0]
        h.points[tip, 1] = .6 if tip in (8, 20) else .3
        assert pose(h, "") != "rock"


@pytest.mark.parametrize("action,key", [
    ("volume_up", 0), ("volume_down", 1), ("brightness_up", 2), ("brightness_down", 3),
    ("play_pause", 16), ("next_track", 17), ("previous_track", 18)])
def test_native_media_pairs(action, key):
    q = Mock()
    factory = q.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_
    factory.return_value.CGEvent.side_effect = ["down", "up"]
    out = PyAutoGUI(Mock(), q, (1440, 900))
    out.emit(action)
    assert [c.args[6:] for c in factory.call_args_list] == [
        (8, (key << 16) | edge, -1) for edge in (0xA00, 0xB00)]
    assert q.CGEventPost.call_args_list == [call(q.kCGHIDEventTap, e) for e in ("down", "up")]


def test_native_media_release_on_failure():
    q = Mock()
    q.CGEventPost.side_effect = [RuntimeError, None]
    with pytest.raises(RuntimeError):
        PyAutoGUI(Mock(), q, (1440, 900)).emit("play_pause")
    assert q.CGEventPost.call_count == 2


def test_volume_steps_stop_and_reverse():
    mouse = ready()
    for y in (-.09, -.18, -.18, -.09):
        for _ in range(10):
            mouse.step(rock(mouse.last + 33, dy=y))
    assert mouse.out.actions == [("volume_up",), ("volume_up",), ("volume_down",)]


def test_rock_cannot_take_over_switcher():
    from test_commands import picker

    mouse = picker()
    for _ in range(10):
        mouse.step(rock(mouse.last + 33))
    assert mouse.out.actions == [("app_next",), ("app_cancel",)]


def test_rock_cannot_start_during_drag():
    mouse = Mouse(Recorder(), (1440, 900))
    mouse.active = True
    for t in range(0, 240, 40):
        mouse.step(sample(t))
    for i in range(14):
        mouse.step(sample(mouse.last + 40, "left", shift=max(0, i - 8) * .02))
    assert mouse.drag
    mouse.step(rock(mouse.last + 40))
    assert mouse.out.actions[-1] == ("up",)
    assert mouse.commands.source is None


def test_media_prepares_release_before_press():
    q = Mock()
    factory = q.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_
    factory.return_value.CGEvent.side_effect = ["down", None]
    with pytest.raises(RuntimeError):
        PyAutoGUI(Mock(), q, (1440, 900)).emit("brightness_up")
    q.CGEventPost.assert_not_called()


@pytest.mark.parametrize("dt", [17, 33, 67])
def test_direct_rock_can_wait_before_swiping(dt):
    mouse = Mouse(Recorder(), (1440, 900))
    mouse.active = True
    mouse.feedback = Mock()
    for t in range(0, 1600, dt):
        f = max(0., 1 - t / 330)
        mouse.step(rock(t, dx=.14*f, dy=.12*f, angle=24*f))
        if t < 900:
            assert not mouse.out.actions
    mouse.feedback.assert_called_once_with("rock_ready")
    assert not mouse.out.actions
    for _ in range(5):
        mouse.step(rock(mouse.last + dt, dx=.13))
    assert mouse.out.actions == [("next_track",)]


def test_direct_peace_after_leaving_view_cannot_toggle():
    mouse = active()
    for i in range(80):
        mouse.step(sample(i*33, "lost") if 26 <= i < 50 else peace(i*33))
    assert not mouse.out.actions


@pytest.mark.parametrize("sign,track,brightness", [
    (1, "next_track", "brightness_up"), (-1, "previous_track", "brightness_down")])
def test_short_swipe_and_wrist_pivot(sign, track, brightness):
    mouse = ready()
    for _ in range(8):
        mouse.step(rock(mouse.last + 33, dx=.105*sign, dy=.06, angle=16*sign))
    assert mouse.out.actions == [(track,)]
    mouse = ready()
    for _ in range(8):
        mouse.step(rock(mouse.last + 33, angle=16*sign))
    assert mouse.out.actions == [(brightness,)]
    mouse = ready()
    for _ in range(8):
        frame = rock(mouse.last + 33, angle=40*sign)
        p = frame.hands[0].points
        p[:, :2] += [.5, .75] - p[0, :2]
        mouse.step(frame)
    assert mouse.out.actions == [(brightness,)]


def test_rock_to_peace_never_toggles():
    mouse = ready()
    for _ in range(30):
        mouse.step(peace(mouse.last + 33))
    assert not mouse.out.actions


def test_peace_cannot_take_over_switcher():
    from test_commands import picker

    mouse = picker()
    for _ in range(18):
        mouse.step(peace(mouse.last + 33))
    assert mouse.out.actions == [("app_next",), ("app_cancel",)]


def test_alternate_rock_and_shaka():
    mouse = ready()
    for make_frame in (lambda t: rock(t, dy=-.10), shaka, rock, lambda t: rock(t, dy=.10)):
        for _ in range(20):
            mouse.step(make_frame(mouse.last + 33))
    assert mouse.out.actions == [("volume_up",), ("play_pause",), ("volume_down",)]


def test_repeat_toggle_needs_a_fresh_shaka():
    mouse = active()
    for t in range(0, 2500, 33):
        if 1000 <= t < 1250:
            mouse.step(sample(t))
        else:
            mouse.step(shaka(t))
    assert [a for a in mouse.out.actions if a[0] != "move"] == [("play_pause",)] * 2


@pytest.mark.parametrize("pause,expected", [(1, 1), (22, 2)])
def test_shaka_reentry(pause, expected):
    mouse = active()
    for i in range(70):
        t = i * 33
        mouse.step(sample(t, "lost") if 20 <= i < 20 + pause else shaka(t))
    assert mouse.out.actions == [("play_pause",)] * expected


def test_shaka_requires_both_extended_digits():
    h = shaka(0).hands[0]
    assert pose(h, "") == "shaka"
    for tip in (4, 20):
        h = shaka(0).hands[0]
        h.points[tip] = h.points[9]
        assert pose(h, "") != "shaka"


def test_shaka_partial_hold_lost_or_paused():
    mouse = active()
    for i in range(19):
        mouse.step(sample(i*33, "lost") if i == 9 else shaka(i*33))
    mouse.stop()
    for i in range(19, 45):
        mouse.step(shaka(i*33))
    assert not mouse.out.actions


def test_widening_fingers_during_scroll_pause_cannot_toggle():
    mouse = active()
    for t in range(0, 330, 33):
        mouse.step(sample(t, "scroll"))
    for i in range(45):
        mouse.step(peace(mouse.last + 33, min(.15, .02 * i)))
    assert mouse.out.actions
    assert all(action[0] == "scroll" for action in mouse.out.actions)


def test_shaka_after_scroll_counts_first_frame():
    mouse = active()
    for t in range(0, 400, 40):
        mouse.step(sample(t, "scroll", shift=t / 2000))
    assert mouse.out.actions[-1][0] == "scroll"
    mouse.out.actions.clear()
    for t in range(400, 751, 50):
        mouse.step(shaka(t))
    assert mouse.out.actions == [("play_pause",)]
