import numpy as np
import pytest

from argus_engine.motion import Filter, FILTERS
from argus_engine.calibration import Calibration
from argus_engine.mouse import Mock, Mouse
from test_mouse import sample


@pytest.mark.parametrize("kind", FILTERS)
def test_variable_rate_and_loss(kind):
    f = Filter(kind, .4)
    for ms in (0, 17, 50, 115):
        np.testing.assert_allclose(f.update(np.ones(2), ms), 1)
    assert np.isfinite(f.update(np.zeros(2), 148)).all()
    np.testing.assert_allclose(f.update(np.ones(2), 500), 1)


def test_wizard():
    guide = Calibration("Right")
    guide.observe(sample(0))
    guide.observe(sample(100, "lost"))
    assert not guide.samples
    for step, args in enumerate([(), ("point", .2, .2), ("point", .8, .8), ("left",), ()]):
        for i in range(9):
            info = guide.observe(sample(step * 900 + i * 100, *args))
        assert info["step"] == step + 1
    config = info["result"]
    assert config.pop("neutral") and config["pinch"] < config["release"]
    mouse = Mouse(Mock(), (101, 101), **config)
    mouse.move(np.array([.8, .2]))
    assert mouse.out.actions == [("move", 100, 0)]


def test_wrong_hand_and_bad_bounds():
    mouse = Mouse(Mock(), (101, 101), hand="Left")
    mouse.active = True
    for t in range(0, 600, 50):
        mouse.step(sample(t))
    assert not mouse.out.actions
    with pytest.raises(ValueError):
        Mouse(Mock(), (101, 101), bounds=[.9, 0, .8, .9])


@pytest.mark.parametrize("fps", [15, 30, 60])
def test_one_euro_sweep_lag(fps):
    from argus_engine.benchmark import phase_lag
    assert 0 < phase_lag(fps) < 20


def test_stationary_jitter():
    f = Filter("one-euro", .4)
    samples = .25 + np.random.default_rng(42).normal(0, .006, (90, 2))
    result = np.array([f.update(x, i * 1000 // 30) for i, x in enumerate(samples)])
    assert result[15:, 0].std() < .0022


@pytest.mark.parametrize("axis,sign,reach", [
    (0, -1, .88), (0, 1, .88), (1, -1, .90), (1, 1, .68),
])
def test_absolute_edges_need_less_reach_without_changing_center(axis, sign, reach):
    mouse = Mouse(Mock(), (1512, 982), kind="raw", bounds=(.34, .33, .75, .80))
    mid = (mouse.high + mouse.low) / 2
    span = (mouse.high - mouse.low) / 2
    positions = []
    for offset in np.linspace(0, reach, 101):
        point = mid.copy()
        point[axis] += sign * span[axis] * offset
        mouse.move(point)
        if offset <= .25:
            assert mouse.cursor[axis] / mouse.limit[axis] == pytest.approx(.5 + sign * offset / 2)
        positions.append(mouse.cursor[axis])
    assert positions[-1] == pytest.approx(mouse.limit[axis] if sign > 0 else 0, abs=1e-7)
    assert np.all(sign * np.diff(positions) > 0)


@pytest.mark.parametrize("kind", FILTERS)
def test_reverse_after_overshooting_bottom(kind):
    mouse = Mouse(Mock(), (1512, 982), kind=kind, bounds=(.34, .33, .75, .80))
    for i in range(10):
        mouse.last = i * 33
        mouse.move(np.array([.55, .96]))
    assert mouse.out.actions[-1][2] == 981
    mouse.last += 33
    mouse.move(np.array([.55, .715]))
    assert mouse.out.actions[-1][2] < 981


def test_relative_mode_ignores_absolute_region():
    a = Mouse(Mock(), (1512, 982), relative=True, kind="one-euro")
    b = Mouse(Mock(), (1512, 982), relative=True, kind="one-euro", bounds=(.34, .33, .75, .80))
    for i in range(30):
        for mouse in (a, b):
            mouse.last = i * 33
            mouse.move(np.array([.45, .68 + i * .008]))
    assert a.out.actions == b.out.actions


def test_edge_reversal_does_not_delay_other_axis():
    a = Mouse(Mock(), (1512, 982), kind="kalman")
    b = Mouse(Mock(), (1512, 982), kind="kalman")
    for i in range(30):
        a.last = b.last = i * 33
        x = .5 + .05 * np.sin(i * .2)
        a.move(np.array([x, .96]))
        b.move(np.array([x, .5]))
        assert a.cursor[0] == pytest.approx(b.cursor[0])
        assert a.filter.position[1] <= a.region.high[1]
