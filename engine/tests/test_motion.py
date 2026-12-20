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
