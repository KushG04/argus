import io
import numpy as np
import pytest
from argus_engine.tracking import Frame, Hand, Tracker, replay


def hand(x):
    return Hand(0, "Right", np.full((21, 3), x))


def test_crossing():
    t = Tracker()
    t.update(0, [hand(.3), hand(.7)])
    assert t.update(40, [hand(.58), hand(.42)]).hands[1].id == 0
    assert t.update(80, [hand(.46), hand(.54)]).hands[1].id == 0
    t.update(100, [])
    assert t.update(130, [hand(.65)]).hands[0].id == 0
    assert t.update(500, [hand(.65)]).hands[0].id == 2


def test_replay():
    line = Frame(0, [hand(.3)]).encode()
    assert next(replay(io.StringIO(line))).encode() == line
    with pytest.raises(ValueError):
        list(replay(io.StringIO(line * 2)))
    with pytest.raises(ValueError):
        hand(np.nan)


def test_model(tmp_path):
    import os
    if not os.getenv("ARGUS_TEST_IMAGE"):
        pytest.skip("Set ARGUS_TEST_IMAGE to MediaPipe right_hands.jpg")
    from argus_engine.vision import cv2, detector, detect, draw
    # Simulate capture of the two right hands in the reference photo.
    image = cv2.flip(cv2.imread(os.environ["ARGUS_TEST_IMAGE"]), 1)
    tracker = Tracker()
    with detector("hand.task") as model, (tmp_path / "sample").open("w+") as stream:
        for ms in range(0, 330, 33):
            frame = detect(model, tracker, image, ms)
            assert [h.label for h in frame.hands] == ["Right", "Right"]
            stream.write(frame.encode())
        draw(image, frame)
        # The opposite orientation simulates mirrored left hands.
        with detector("hand.task") as other:
            left = detect(other, Tracker(), cv2.imread(os.environ["ARGUS_TEST_IMAGE"]), 0)
            assert [h.label for h in left.hands] == ["Left", "Left"]
        stream.seek(0)
        assert len(list(replay(stream))) == 10
