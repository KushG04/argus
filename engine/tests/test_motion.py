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
    for step, args in enumerate([(), ("point", .2, .2), ("point", .8, .8)]):
        for i in range(9):
            info = guide.observe(sample(step * 900 + i * 100, *args))
        assert info["step"] == step + 1
    for i, state in enumerate(["point"] + ["left", "point"]*3):
        info = guide.observe(sample(2700 + i*100, state))
    assert info["step"] == 4
    for i in range(9):
        info = guide.observe(sample(3400 + i*100))
    assert info["step"] == 5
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


def test_quiet_axis_is_independent_of_horizontal_motion():
    from argus_engine.benchmark import phase_lag
    still, sweep = Filter("one-euro", .4), Filter("one-euro", .4)
    for i, y in enumerate(np.random.default_rng(42).normal(.5, .003, 120)):
        stamp = i * 1000 // 30
        a = still.update(np.array([.5, y]), stamp)
        b = sweep.update(np.array([.5 + .25*np.sin(i / 5), y]), stamp)
        assert a[1] == pytest.approx(b[1])
    assert phase_lag(30) < 12


@pytest.mark.parametrize("y", [.36, .72])
def test_slow_menu_bar_and_dock_sweeps(y):
    mouse = Mouse(Mock(), (1512, 982), kind="one-euro", bounds=(.34, .33, .75, .80))
    for i in range(60):
        mouse.last = i * 1000 // 30
        x = .44 + i * .003
        mouse.move(np.array([x, y]))
        if i >= 15:
            # Trailing by less than one frame at 30 FPS.
            assert 0 <= x - mouse.previous[0] < .003


def test_edge_filter_preserves_stationary_jitter_control():
    f = Filter("one-euro", .4)
    samples = .25 + np.random.default_rng(42).normal(0, .006, (90, 2))
    result = np.array([f.update(x, i * 1000 // 30, edge=1.) for i, x in enumerate(samples)])
    assert result[15:, 0].std() < .0022


@pytest.mark.parametrize("direction", [-1, 1])
def test_vertical_approach_to_menu_bar_and_dock(direction):
    mouse = Mouse(Mock(), (1512, 982), kind="one-euro", bounds=(.34, .33, .75, .80))
    edge = mouse.region.low[1] if direction < 0 else mouse.region.high[1]
    for i in range(31):
        mouse.last = i * 1000 // 30
        y = edge - direction * (30 - i) * .003
        mouse.move(np.array([.55, y]))
    assert abs(mouse.previous[1] - edge) < .003


@pytest.mark.parametrize("y", [.69, .72])
def test_dock_slow_sweep_and_reversal(y):
    mouse = Mouse(Mock(), (1512, 982), kind="one-euro", bounds=(.34, .33, .75, .80))
    errors = []
    for i in range(40):
        x = .5 + .0015 * min(i, 40-i)
        mouse.last = i * 1000 // 30
        mouse.move(np.array([x, y]))
        errors.append(abs(x - mouse.previous[0]))
    assert np.mean(errors[5:]) < .0015  # one frame of travel


def test_dock_at_rest():
    f = Filter("one-euro", .4)
    samples = .25 + np.random.default_rng(42).normal(0, .006, (900, 2))
    result = np.array([f.update(x, i*1000//30, edge=1., dock=1.) for i, x in enumerate(samples)])
    assert result[15:].std(axis=0).max() < .0025


def test_calibration_uses_three_tap_cycles_with_runtime_depth_weight():
    guide = Calibration("Right")
    guide.values = [[.5, .5], [.2, .2], [.8, .8]]
    guide.observe(sample(0))
    for i, depth in enumerate([.04, .05, .08]):
        for j in range(3):
            contact = sample(400*i + 100*j + 100, "left")
            contact.hands[0].points[4, 2] = depth
            info = guide.observe(contact)
            assert info["progress"] == pytest.approx(i/3)
        info = guide.observe(sample(400*i+400))
    assert info["step"] == 4
    for i in range(9):
        info = guide.observe(sample(1300+i*100))
    assert info["result"]["pinch"] == pytest.approx(.65*.05/.2 + .10)


def test_calibration_rejects_fist_lost_hand_long_hold_and_right_pinch():
    guide = Calibration("Either")
    guide.values = [[.5, .5], [.2, .2], [.8, .8]]
    guide.observe(sample(0))
    fist = sample(100)
    fist.hands[0].points[4] = fist.hands[0].points[8] = [.5, .76, 0]
    guide.observe(fist)
    for i, state in enumerate(["point", "right", "point", "left", "lost", "point"] +
                              ["left"]*8 + ["point"], 2):
        guide.observe(sample(i*100, state))
    assert guide.status()["step"] == 3
    assert guide.status()["progress"] == 0
