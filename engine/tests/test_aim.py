"""Pointer stabilization tests with synthetic landmarks and a mock controller."""
import pytest

from argus_engine.mouse import Mock, Mouse
from test_mouse import sample


def point(mouse, gap, drift=0., shift=0., interval=33):
    frame = sample(mouse.last + interval, x=.5 + drift)
    p = frame.hands[0].points
    p[4] = p[8] + [.2 * gap, 0, 0]
    p[:, 0] += shift
    mouse.step(frame)


def settled(relative=False, interval=33, gap=1.15):
    mouse = Mouse(Mock(), (1512, 982), kind="one-euro", relative=relative)
    mouse.active = True
    mouse.last = 0
    for _ in range(20):
        point(mouse, gap, interval=interval)
    mouse.out.actions.clear()
    return mouse


@pytest.mark.parametrize("relative", [False, True])
@pytest.mark.parametrize("interval", [17, 33, 67])
def test_settled_approach_keeps_original_position_until_click(relative, interval):
    mouse = settled(relative, interval)
    target = mouse.cursor.copy()
    for i, gap in enumerate([.94, .74, .48, .08, 1.1]):
        point(mouse, gap, drift=-.01 * (i + 1), interval=interval)
    assert (mouse.cursor == target).all()
    assert mouse.out.actions == [("left",)]


def test_hover_without_closing_never_locks():
    mouse = settled(gap=.8)
    for i in range(15):
        point(mouse, .8 + .03 * (-1)**i, drift=i * .001)
    assert len(mouse.out.actions) == 15
    assert mouse.out.actions[-1][1] > mouse.out.actions[0][1]


def test_closing_during_fast_sweep_does_not_lock():
    mouse = settled()
    for i in range(1, 7):
        point(mouse, 1.15, shift=i * .02)
    point(mouse, .75, shift=.14)
    assert len(mouse.out.actions) == 7


@pytest.mark.parametrize("gap,shift,interval", [(1.2, 0., 33), (.78, .05, 33), (.78, 0., 120)])
def test_reopen_move_or_timeout_unlocks(gap, shift, interval):
    mouse = settled()
    point(mouse, .85, drift=.01)
    assert not mouse.out.actions
    if interval == 120:
        point(mouse, .8, drift=.01, interval=120)
    point(mouse, gap, drift=.02, shift=shift, interval=interval)
    assert [a[0] for a in mouse.out.actions] == ["move"]


def test_moving_away_after_lock_cancels_click():
    mouse = settled()
    point(mouse, .85)
    point(mouse, .08)
    point(mouse, .08, shift=.08)
    point(mouse, 1.1, shift=.08)
    assert not mouse.out.actions


def test_drag_can_take_over_from_lock():
    mouse = settled()
    point(mouse, .8)
    for i in range(13):
        point(mouse, .05, shift=i * .006)
    point(mouse, 1.1, shift=.08)
    assert [a[0] for a in mouse.out.actions] == ["down", "move", "move", "up"]
