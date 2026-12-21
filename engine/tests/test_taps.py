"""Synthetic gesture traces only. No OS backend or camera."""
import pytest

from argus_engine.desktop import ClickFeedback
from argus_engine.mouse import Mock, Mouse, pose
from test_mouse import sample


def pointing():
    mouse = Mouse(Mock(), (1512, 982), kind="one-euro", pinch=.23, release=.60)
    mouse.active = True
    notices = []
    mouse.feedback = notices.append
    for i in range(8):
        mouse.step(sample(i * 33))
    mouse.out.actions.clear()
    return mouse, notices


@pytest.mark.parametrize("action", ["left", "right"])
@pytest.mark.parametrize("ms", [16, 33, 50, 66, 100])
def test_strong_tap_fires_once_on_release(action, ms):
    mouse, notices = pointing()
    mouse.step(sample(mouse.last + 33, action))
    assert notices == ["pinch_" + action]
    assert mouse.out.actions == []
    mouse.step(sample(mouse.last + ms))
    assert mouse.out.actions == [(action,)]


def test_curled_index_contact_with_fingers_folded():
    mouse, notices = pointing()
    frame = sample(mouse.last + 33)
    p = frame.hands[0].points
    p[6] = [.55, .58, 0]
    p[4] = p[8] = [.57, .70, 0]
    assert pose(frame.hands[0], "") == "fist"
    mouse.step(frame)
    mouse.step(sample(mouse.last + 33))
    assert notices == ["pinch_left"]
    assert mouse.out.actions == [("left",)]


@pytest.mark.parametrize("reason", ["fist", "overlap", "lost", "other_hand", "stale", "weak"])
def test_cancel_does_not_turn_into_click(reason):
    mouse, notices = pointing()
    contact = sample(mouse.last + 33, "left")
    if reason == "weak":
        contact.hands[0].points[4, 0] += .041
    mouse.step(contact)
    release = sample(mouse.last + 33)
    p = release.hands[0].points
    if reason == "fist":
        p[4] = p[8] = [.5, .76, 0]
    elif reason == "overlap":
        p[4] = p[12] = p[8]
    elif reason == "lost":
        release.hands.clear()
    elif reason == "other_hand":
        release.hands[0].id += 1
    elif reason == "stale":
        release.ms += 200
    mouse.step(release)
    mouse.step(sample(mouse.last + 33))
    expected = {"fist": "cancel_fist", "overlap": "cancel_ambiguous", "weak": "cancel_brief"}
    assert notices == ["pinch_left", expected.get(reason, "cancel_tracking")]
    assert all(a[0] == "move" for a in mouse.out.actions)


def test_quick_contact_without_pointing_is_rejected():
    mouse, notices = pointing()
    neutral = sample(mouse.last + 33)
    neutral.hands[0].points[16, 1] = .3
    mouse.step(neutral)
    mouse.step(sample(mouse.last + 33, "left"))
    mouse.step(sample(mouse.last + 33))
    assert notices == ["pinch_left", "cancel_brief"]
    assert not mouse.out.actions


@pytest.mark.parametrize("action", ["left", "right"])
def test_hover_is_locked_from_approach_through_release(action):
    mouse, _ = pointing()
    target = mouse.cursor.copy()
    approach = sample(mouse.last + 33, x=.46)
    p = approach.hands[0].points
    if action == "right":
        p[12] = [.62, .55, 0]
        p[10] = [.62, .59, 0]
    p[4] = p[8 if action == "left" else 12] + [.07, 0, 0]
    mouse.step(approach)
    mouse.step(sample(mouse.last + 33, action, x=.41))
    mouse.step(sample(mouse.last + 33))
    assert (mouse.cursor == target).all()
    assert mouse.out.actions == [(action,)]


def test_drag_and_tracking_loss_release_without_click():
    mouse, notices = pointing()
    for i in range(13):
        mouse.step(sample(mouse.last + 33, "left", shift=.005*i))
    mouse.step(sample(mouse.last + 33, "lost"))
    assert notices == ["pinch_left", "drag"]
    assert [a[0] for a in mouse.out.actions] == ["down", "move", "move", "up"]


def test_feedback_expires_and_new_state_replaces_contact():
    feedback = ClickFeedback()
    feedback.update("pinch_left", 120)
    assert feedback.label(120) == "Index contact"
    feedback.update("cancel_release", 153)
    assert feedback.label(155) == "Cancelled - slow release"
    feedback.update("left", 420)
    assert feedback.label(450) == "Left click"
    assert feedback.label(1070) == ""


def test_fist_during_approach_shows_cancellation_without_click():
    mouse, notices = pointing()
    mouse.step(sample(mouse.last + 33, "near"))
    frame = sample(mouse.last + 33)
    p = frame.hands[0].points
    p[4] = p[8] = [.5, .76, 0]
    mouse.step(frame)
    assert notices == ["cancel_fist"]
    assert not mouse.out.actions


def test_curled_contact_cannot_override_folded_fist():
    mouse, notices = pointing()
    mouse.step(sample(mouse.last + 33, "left"))
    frame = sample(mouse.last + 33)
    p = frame.hands[0].points
    p[6] = [.55, .58, 0]
    p[4] = p[8] = [.52, .69, 0]
    mouse.step(frame)
    mouse.step(sample(mouse.last + 33))
    assert notices == ["pinch_left", "cancel_fist"]
    assert not mouse.out.actions


def test_preview_renders_each_gesture_notice(monkeypatch):
    import numpy as np
    from argus_engine import vision
    from argus_engine.preview import Preview

    drawn = []
    put_text = vision.cv2.putText

    def capture(image, text, *args):
        drawn.append(text)
        return put_text(image, text, *args)

    monkeypatch.setattr(vision.cv2, "putText", capture)
    for label in ClickFeedback.labels.values():
        image = np.zeros((480, 640, 3), dtype=np.uint8)
        preview = Preview("preview", image, sample(0, "lost"), None, label, {})
        assert preview.encode()
        assert label in drawn

@pytest.mark.parametrize("interval", [17, 33, 67])
def test_finger_curl_with_still_palm_remains_a_click(interval):
    mouse, notices = pointing()
    for ms in range(0, 400, interval):
        mouse.step(sample(mouse.last + interval, "left", x=.5 - min(.06, ms*.0002)))
    mouse.step(sample(mouse.last + interval))
    assert notices == ["pinch_left"]
    assert mouse.out.actions == [("left",)]


@pytest.mark.parametrize("case", ["one_frame", "opposite", "opening"])
def test_unconfirmed_hand_motion_never_posts_down(case):
    mouse, notices = pointing()
    for _ in range(11):
        mouse.step(sample(mouse.last + 33, "left"))
    mouse.step(sample(mouse.last + 33, "left", shift=.045))
    if case != "one_frame":
        frame = sample(mouse.last + 33, "left", shift=-.045 if case == "opposite" else .05)
        if case == "opening":
            frame.hands[0].points[4, 0] += .07
        mouse.step(frame)
    mouse.step(sample(mouse.last + 33))
    assert "drag" not in notices
    assert ("down",) not in mouse.out.actions


@pytest.mark.parametrize("frames,expected", [(4, True), (6, True), (8, False)])
def test_thumb_opens_before_curled_index_straightens(frames, expected):
    mouse, notices = pointing()
    for i in range(3 + frames):
        frame = sample(mouse.last + 33)
        p = frame.hands[0].points
        p[6] = [.55, .58, 0]
        p[8] = [.57, .70, 0]
        p[4] = p[8] + [0 if i < 3 else .12, 0, 0]
        mouse.step(frame)
    assert not mouse.out.actions
    mouse.step(sample(mouse.last + 33))
    assert [a for a in mouse.out.actions if a[0] != "move"] == ([("left",)] if expected else [])
    assert notices == (["pinch_left"] if expected else ["pinch_left", "cancel_release"])


@pytest.mark.parametrize("reason", ["cancel_long", "cancel_pose", "cancel_repeat"])
def test_release_explains_cancelled_click(reason):
    mouse, notices = pointing()
    if reason == "cancel_repeat":
        mouse.step(sample(mouse.last + 33, "left"))
        mouse.step(sample(mouse.last + 33))
        mouse.out.actions.clear()
    for _ in range(17 if reason == "cancel_long" else 2):
        mouse.step(sample(mouse.last + 33, "left"))
    mouse.step(sample(mouse.last + 33, "scroll" if reason == "cancel_pose" else "point"))
    assert notices[-1] == reason
    assert reason in ClickFeedback.labels
    assert not mouse.out.actions


def test_cancel_label_persists_until_next_gesture_or_expiry():
    feedback = ClickFeedback()
    feedback.update("cancel_fist", 1000)
    assert feedback.label(2500) == "Cancelled - fist detected"
    assert feedback.label(2600) == ""


@pytest.mark.parametrize("action,tip", [("left", 8), ("right", 12)])
def test_curled_finger_clear_of_folded_group_can_open_slowly(action, tip):
    mouse, notices = pointing()
    for i in range(10):
        frame = sample(mouse.last + 33)
        p = frame.hands[0].points
        p[8] = [.5, .7, 0]
        p[tip-2] = [.56, .57, 0]
        p[tip] = [.58, .68, 0]
        p[4] = p[tip] + [0 if i < 3 else .13, 0, 0]
        mouse.step(frame)
    assert not mouse.out.actions
    mouse.step(sample(mouse.last + 33))
    assert notices == ["pinch_" + action]
    assert mouse.out.actions == [(action,)]


@pytest.mark.parametrize("tip,expected", [(8, "left"), (12, "right")])
def test_clear_contact_with_other_fingertip_nearby(tip, expected):
    mouse, notices = pointing()
    for _ in range(3):
        frame = sample(mouse.last + 33, "scroll")
        p = frame.hands[0].points
        p[12, 0] = .54
        p[4] = p[tip]
        mouse.step(frame)
    mouse.step(sample(mouse.last + 33))
    assert notices == ["pinch_" + expected]
    assert mouse.out.actions == [(expected,)]


def test_contact_does_not_change_buttons_or_guess_between_fingers():
    frame = sample(0, "scroll")
    p = frame.hands[0].points
    p[12, 0] = .54
    p[4, :2] = [.52, .3]
    assert pose(frame.hands[0], "point") == "unknown"
    p[4] = p[12]
    assert pose(frame.hands[0], "left") == "unknown"


@pytest.mark.parametrize("ms,expected", [(550, True), (551, False)])
def test_stationary_click_hold_limit(ms, expected):
    mouse, notices = pointing()
    start = mouse.last + 33
    for elapsed in range(0, ms, 33):
        mouse.step(sample(start + elapsed, "left"))
    mouse.step(sample(start + ms))
    assert mouse.out.actions == ([("left",)] if expected else [])
    if not expected:
        assert notices[-1] == "cancel_long"


def test_closed_fist_with_clustered_tips_still_cancels():
    mouse, notices = pointing()
    mouse.step(sample(mouse.last + 33, "left"))
    frame = sample(mouse.last + 33)
    p = frame.hands[0].points
    p[[6, 10, 14, 18], 1] = .57
    p[[4, 8, 12, 16, 20], 1] = .66
    p[4, 0] = .5
    mouse.step(frame)
    mouse.step(sample(mouse.last + 33))
    assert notices == ["pinch_left", "cancel_fist"]
    assert not mouse.out.actions


def folded_pinch(t, opening=False, shift=0.):
    frame = sample(t)
    p = frame.hands[0].points
    p[6] = [.55, .62, 0]
    p[8] = [.55, .73, 0]
    p[4] = p[8] + [.12 if opening else 0., 0., 0.]
    p[:, 0] += shift
    return frame


@pytest.mark.parametrize("interval,frames", [(17, 10), (33, 6), (67, 3)])
def test_index_contact_survives_brief_fold_until_release(interval, frames):
    mouse, notices = pointing()
    mouse.step(sample(mouse.last + interval, "left"))
    for _ in range(frames):
        mouse.step(folded_pinch(mouse.last + interval))
    assert not mouse.out.actions
    mouse.step(folded_pinch(mouse.last + interval, opening=True))
    assert not mouse.out.actions
    mouse.step(sample(mouse.last + interval))
    assert notices == ["pinch_left"]
    assert mouse.out.actions == [("left",)]


def test_fold_alone_cannot_arm_click():
    mouse, notices = pointing()
    for _ in range(4):
        mouse.step(folded_pinch(mouse.last + 33))
    mouse.step(sample(mouse.last + 33))
    assert not notices
    assert not mouse.out.actions


@pytest.mark.parametrize("reason", ["held", "conflicting", "lost", "moved"])
def test_unconfirmed_fold_cancels_pending_tap(reason):
    mouse, notices = pointing()
    mouse.step(sample(mouse.last + 33, "left"))
    for _ in range(6 if reason == "held" else 2):
        partial = folded_pinch(mouse.last + 33)
        if reason == "held":
            partial.hands[0].points[4, 0] += .06
        mouse.step(partial)
    frame = folded_pinch(mouse.last + 33, shift=.08 if reason == "moved" else 0.)
    if reason == "held":
        # The index is no longer in tight contact, but still within release range.
        frame.hands[0].points[4, 0] += .06
    if reason == "conflicting":
        frame.hands[0].points[12] = frame.hands[0].points[8]
    if reason == "lost":
        frame.hands.clear()
    mouse.step(frame)
    mouse.step(sample(mouse.last + 33))
    assert notices[-1].startswith("cancel_")
    assert not mouse.out.actions


def test_fold_releases_active_drag_immediately():
    mouse, notices = pointing()
    for i in range(13):
        mouse.step(sample(mouse.last + 33, "left", shift=.005*i))
    assert notices[-1] == "drag"
    mouse.step(folded_pinch(mouse.last + 33, shift=.06))
    assert mouse.out.actions[-1] == ("up",)
    assert not mouse.drag


def test_tight_fold_can_last_through_click_and_open_gradually():
    mouse, notices = pointing()
    mouse.step(sample(mouse.last + 33, "left"))
    for _ in range(11):
        mouse.step(folded_pinch(mouse.last + 33))
    partial = folded_pinch(mouse.last + 33)
    partial.hands[0].points[4, 0] += .06
    mouse.step(partial)
    assert not mouse.out.actions
    mouse.step(folded_pinch(mouse.last + 33, opening=True))
    mouse.step(sample(mouse.last + 33))
    assert notices == ["pinch_left"]
    assert mouse.out.actions == [("left",)]


def test_long_fold_cannot_turn_into_drag_or_click():
    mouse, notices = pointing()
    mouse.step(sample(mouse.last + 33, "left"))
    for _ in range(18):
        mouse.step(folded_pinch(mouse.last + 33))
    mouse.step(sample(mouse.last + 33))
    assert notices[-1].startswith("cancel_")
    assert not mouse.out.actions


def test_deep_index_curl_with_raised_joint_retains_tap():
    mouse, notices = pointing()
    mouse.step(sample(mouse.last + 33, "left"))
    folded = folded_pinch(mouse.last + 33)
    p = folded.hands[0].points
    p[4] = p[8] = [.55, .77, 0]
    mouse.step(folded)
    mouse.step(sample(mouse.last + 33))
    assert mouse.out.actions == [("left",)]
