from unittest.mock import Mock as Stub

import pytest

from argus_engine.mouse import Mock, Mouse
from argus_engine.platform_mac import PyAutoGUI
from test_mouse import sample


def fingers(t, pair="middle-ring", dx=0., dy=0.):
    frame = sample(t, "scroll")
    p = frame.hands[0].points
    if pair == "middle-ring":
        p[8] = [.45, .65, 0]
        p[4] = p[8]  # thumb resting against the tucked index
        p[16] = [.69, .32, 0]
    p[:, :2] += [dx, dy]
    return frame


def active():
    m = Mouse(Mock(), (1440, 900))
    m.active = True
    return m


@pytest.mark.parametrize("pair", ["middle-ring", "index-middle"])
@pytest.mark.parametrize("axis,sign", [(0, 1), (0, -1), (1, 1), (1, -1)])
def test_scroll_without_pointing_first(pair, axis, sign):
    mouse = active()
    for i in range(25):
        motion = [0., 0.]
        motion[axis] = max(0, i - 8) * .006 * sign
        motion[1-axis] = .002 * (-1)**i
        mouse.step(fingers(i * 33, pair, *motion))
    assert len(mouse.out.actions) >= 6
    for name, x, y in mouse.out.actions:
        assert name == "scroll"
        assert (-x, y)[axis] * sign > 0
        assert (x, y)[1-axis] == 0


def test_rest_switch_and_loss_do_not_scroll():
    mouse = active()
    for i in range(18):
        mouse.step(fingers(i*33, dx=.002*(-1)**i))
    mouse.step(fingers(594, "index-middle", dy=.16))
    mouse.step(sample(627, "lost"))
    mouse.step(fingers(660, dy=-.15))
    assert mouse.out.actions == []


def test_native_pixel_scroll():
    api, q = Stub(), Stub()
    PyAutoGUI(api, q, (1440, 900)).emit("scroll", -13, 0)
    api.failSafeCheck.assert_called_once()
    q.CGEventCreateScrollWheelEvent.assert_called_once_with(None, q.kCGScrollEventUnitPixel, 2, 0, -13)
    q.CGEventPost.assert_called_once_with(q.kCGHIDEventTap, q.CGEventCreateScrollWheelEvent.return_value)


def test_folded_index_does_not_click_when_finishing_scroll():
    mouse = active()
    for i in range(14):
        mouse.step(fingers(i * 33, dy=.007 * i))
    for i in range(14, 18):
        frame = fingers(i * 33)
        frame.hands[0].points[16] = [.5, .7, 0]
        mouse.step(frame)
    mouse.step(sample(594))
    assert any(a[0] == "scroll" for a in mouse.out.actions)
    assert all(a[0] in ("move", "scroll") for a in mouse.out.actions)


def test_ring_scroll_ignores_tucked_index_motion():
    mouse = active()
    for i in range(24):
        frame = fingers(i*33)
        frame.hands[0].points[8, 0] += .06 * (i%2)
        mouse.step(frame)
    assert not mouse.out.actions


def test_can_click_after_return_to_point():
    mouse = active()
    for i in range(12):
        mouse.step(fingers(i * 33))
    for i, state in enumerate(["point"] * 4 + ["left"] * 3 + ["point"], 12):
        mouse.step(sample(i * 33, state))
    assert mouse.out.actions[-1] == ("left",)


@pytest.mark.parametrize("pair", ["index-middle", "middle-ring"])
def test_relaxed_scroll_starts_and_continues_in_small_steps(pair):
    mouse = active()
    for i in range(8):
        mouse.step(sample(i * 33))
    mouse.out.actions.clear()
    for i, reach in enumerate([.31, .23, .22, .24, .21]):
        frame = fingers((8+i)*33, pair, dx=0 if not i else .011 + (i-1)*.003)
        p = frame.hands[0].points
        # Change the joint angle without moving the fingertip midpoint.
        p[12] = [p[0, 0], .46, 0]
        p[10] = p[12] + [0, .2*reach, 0]
        if pair == "middle-ring":
            p[16] = p[12] + [.02, 0, 0]
            p[14] = p[10] + [.02, 0, 0]
        mouse.step(frame)
        assert len(mouse.out.actions) == i
    assert all(name == "scroll" and x < 0 and y == 0 for name, x, y in mouse.out.actions)


def test_return_to_relaxed_point_after_scroll():
    mouse = active()
    for i in range(10):
        mouse.step(fingers(i*33, "index-middle"))
    for i in range(10, 14):
        frame = sample(i * 33)
        frame.hands[0].points[12, 1] = .65
        mouse.step(frame)
    assert mouse.out.actions[-1][0] == "move"


def flick(pair="middle-ring", axis=1, step=.03, frames=3):
    mouse = active()
    for i in range(10 + frames):
        travel = [0., 0.]
        travel[axis] = max(0, i-9) * step
        mouse.step(fingers(i*33, pair, *travel))
    mouse.out.actions.clear()
    return mouse, travel


@pytest.mark.parametrize("pair", ["index-middle", "middle-ring"])
@pytest.mark.parametrize("axis", [0, 1])
@pytest.mark.parametrize("sign", [-1, 1])
def test_faster_flick_coasts_farther_and_stops(pair, axis, sign):
    totals = []
    for step in [.006, .015, .035]:
        mouse, travel = flick(pair, axis, step*sign)
        for _ in range(22):
            mouse.step(fingers(mouse.last + 33, pair, *travel))
        amounts = []
        for name, x, y in mouse.out.actions:
            assert name == "scroll" and (x, y)[1-axis] == 0
            amounts.append((-x, y)[axis] * sign)
        assert amounts == sorted(amounts, reverse=True)
        assert all(0 < value <= 90 for value in amounts)
        assert len(amounts) <= 16
        totals.append(sum(amounts))
    assert 0 == totals[0] < totals[1] < totals[2] <= 330


@pytest.mark.parametrize("reason", ["lost", "point", "switch", "pause", "gap", "ambiguous"])
def test_flick_cancellation(reason):
    mouse, travel = flick()
    t = mouse.last + 33
    if reason == "pause":
        mouse.stop()
    elif reason == "gap":
        mouse.step(fingers(t+100, "middle-ring", *travel))
    elif reason == "switch":
        mouse.step(fingers(t, "index-middle"))
    elif reason == "ambiguous":
        frame = fingers(t)
        frame.hands.append(sample(t).hands[0])
        mouse.step(frame)
    else:
        mouse.step(sample(t, reason))
    for _ in range(10):
        mouse.step(fingers(mouse.last + 33, "middle-ring", *travel))
    assert all(action[0] != "scroll" for action in mouse.out.actions)


def test_flick_reversal_is_immediate():
    mouse, travel = flick()
    mouse.step(fingers(mouse.last + 33, dy=travel[1]))
    mouse.step(fingers(mouse.last + 33, dy=travel[1]-.02))
    assert mouse.out.actions[0][2] > 0
    assert mouse.out.actions[1][2] < 0


def test_one_landmark_jump_cannot_start_glide():
    mouse, travel = flick(frames=1)
    for _ in range(5):
        mouse.step(fingers(mouse.last + 33, "middle-ring", *travel))
    assert not mouse.out.actions


def test_glide_distance_tracks_time_across_frame_rates():
    totals = []
    for interval in [17, 33, 50, 66]:
        mouse, travel = flick(frames=2)
        for _ in range(600 // interval):
            mouse.step(fingers(mouse.last + interval, "middle-ring", *travel))
        totals.append(sum(y for _, _, y in mouse.out.actions))
    assert min(totals) > 200
    assert max(totals) - min(totals) < 15


@pytest.mark.parametrize("pair", ["middle-ring", "index-middle"])
@pytest.mark.parametrize("relative", [False, True])
def test_scroll_point_dropout_parks_cursor_and_reanchors(pair, relative):
    mouse, _ = flick(pair)
    mouse.relative = relative
    original = mouse.cursor.copy()
    for _ in range(3):
        frame = sample(mouse.last + 33)
        frame.hands[0].points[:, 1] += .47  # maps to bottom edge
        mouse.step(frame)
    for _ in range(4):
        mouse.step(fingers(mouse.last + 33, pair, dy=-.08))
    assert not mouse.out.actions
    assert (mouse.cursor == original).all()
    mouse.step(fingers(mouse.last + 33, pair, dy=-.06))
    assert mouse.out.actions == [("scroll", 0, 36)]


@pytest.mark.parametrize("pair", ["middle-ring", "index-middle"])
@pytest.mark.parametrize("pinch", ["left", "right"])
def test_interrupted_point_does_not_unlock_or_click(pair, pinch):
    mouse, _ = flick(pair)
    for state in ["point"] * 3 + [pinch] * 4 + ["point"] * 3:
        mouse.step(sample(mouse.last + 33, state))
    assert not mouse.out.actions
    mouse.step(sample(mouse.last + 33))
    assert [event[0] for event in mouse.out.actions] == ["move"]


@pytest.mark.parametrize("pair", ["index-middle", "middle-ring"])
@pytest.mark.parametrize("axis,sign", [(0, 1), (0, -1), (1, 1), (1, -1)])
def test_pause_return_then_repeat_scroll(pair, axis, sign):
    mouse, travel = flick(pair, axis, sign*.03)
    for _ in range(6):
        mouse.step(fingers(mouse.last + 33, pair, *travel))
    mouse.out.actions.clear()
    for i in range(1, 11):
        travel[axis] = sign * (.09 - i*.01)
        mouse.step(fingers(mouse.last + 33, pair, *travel))
    assert not mouse.out.actions
    travel[axis] += sign * .015
    mouse.step(fingers(mouse.last + 33, pair, *travel))
    [(action, x, y)] = mouse.out.actions
    assert action == "scroll" and (-x, y)[axis]*sign > 0


def test_scroll_past_origin_after_pause_reverses():
    mouse, travel = flick()
    for _ in range(6):
        mouse.step(fingers(mouse.last + 33, dy=travel[1]))
    mouse.out.actions.clear()
    for y in [.06, .03, 0, -.01]:
        mouse.step(fingers(mouse.last + 33, dy=y))
    assert not mouse.out.actions
    mouse.step(fingers(mouse.last + 33, dy=-.03))
    assert mouse.out.actions[-1][2] < 0


def test_long_pause_allows_intentional_reversal():
    mouse, travel = flick()
    for _ in range(33):
        mouse.step(fingers(mouse.last + 33, dy=travel[1]))
    mouse.out.actions.clear()
    mouse.step(fingers(mouse.last + 33, dy=travel[1]-.02))
    assert mouse.out.actions == [("scroll", 0, -36)]
