"""Compare full gesture paths at the center and bottom of a virtual display."""
from unittest.mock import Mock as Stub, call

import pytest

from argus_engine.mouse import Mouse, Mock
from argus_engine.platform_mac import PyAutoGUI
from test_mouse import sample


def pointing(i, y, gap):
    frame = sample(i * 1000 // 30)
    points = frame.hands[0].points
    points[:, :2] += [-.1 + i * .003, y - .3]
    points[4] = points[8] + [.2 * gap, 0, 0]
    return frame


@pytest.mark.parametrize("y", [.5, .745])
@pytest.mark.parametrize("pinch", [.23, .27])
def test_thumb_jitter_does_not_interrupt_pointing(y, pinch):
    mouse = Mouse(Mock(), (1512, 982), kind="one-euro", pinch=pinch)
    mouse.active = True
    for i in range(65):
        mouse.step(pointing(i, y, pinch + (.31 if i % 2 else .39)))
    moves = mouse.out.actions
    assert len(moves) == 60  # five initial frames to acquire the hand
    assert all(action == "move" for action, _, _ in moves)
    assert all(b[1] > a[1] for a, b in zip(moves, moves[1:]))
    assert moves[-1][2] > 900 if y > .7 else moves[-1][2] == 490


def test_near_pinch_cannot_repeatedly_freeze_motion():
    mouse = Mouse(Mock(), (1512, 982))
    mouse.active = True
    for i in range(35):
        mouse.step(pointing(i, .745, .46 if i % 2 else .54))
    assert len(mouse.out.actions) >= 27
    assert all(event[0] == "move" for event in mouse.out.actions)


@pytest.mark.parametrize("y", [.5, .745])
def test_pinch_after_motion_posts_one_click_at_latest_pointer(y, monkeypatch):
    monkeypatch.setattr("argus_engine.platform_mac.sleep", lambda _: None)
    api, q = Stub(), Stub()
    q.CGEventGetTimestamp.return_value = 100
    controller = PyAutoGUI(api, q, (1512, 982))
    controller.feedback = Stub()
    mouse = Mouse(controller, controller.size, kind="one-euro")
    mouse.active = True
    for i in range(20):
        mouse.step(pointing(i, y, .58 if i % 2 else .66))
    point = q.CGEventCreateMouseEvent.call_args.args[2]
    api.position.return_value = point
    q.reset_mock()
    for i in range(20, 25):
        mouse.step(pointing(i, y, .05))
    q.CGEventPost.assert_not_called()
    mouse.step(pointing(25, y, .8))
    assert q.CGEventCreateMouseEvent.call_args_list == [
        call(None, kind, point, q.kCGMouseButtonLeft)
        for kind in (q.kCGEventLeftMouseDown, q.kCGEventLeftMouseUp)]
    assert q.CGEventPost.call_count == 2
    controller.feedback.assert_called_once_with("left")
