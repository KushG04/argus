from collections import deque
from math import dist, exp, hypot
from typing import Callable, Protocol

import numpy as np

from .commands import SystemGestures
from .motion import AbsoluteRegion, Filter
from .tracking import Frame, Hand


RELEASE_WINDOW_MS = 260
MAX_CLICK_MS = 550
INDEX_CURL_MS = 220  # grace for a fold with weakening contact
INDEX_CURL = "index curl"
RING_SCROLL = "scroll (middle + ring)"
SCROLL_TIPS = {"scroll": (8, 12), RING_SCROLL: (12, 16)}


class Controller(Protocol):
    def emit(self, action: str, *args: int) -> None: ...


class Mock:
    def __init__(self) -> None:
        self.actions: list[tuple] = []

    def emit(self, action: str, *args: int) -> None:
        self.actions.append((action, *args))


def pinch_gap(p: np.ndarray, tip: int, scale: float) -> float:
    """Distance in palm lengths, with less weight on estimated depth."""
    dx, dy, dz = p[4] - p[tip]
    return hypot(dx, dy, .65 * dz) / scale


def pose(hand: Hand, held: str, pinch: float = .27, release: float = .43) -> str:
    if held == INDEX_CURL:
        held = "left"
    p = hand.points
    scale = dist(p[0], p[9])
    if scale < .035:
        return "unknown"
    # Compare fingertip reach beyond the middle joint in palm-length units.
    # A partly curled finger can clear a wrist-distance ratio alone.
    reach = [(dist(p[i], p[0]) - dist(p[i-2], p[0])) / scale
             for i in (8, 12, 16, 20)]
    index, middle, ring, little = reach
    # Thumb and fingertip depth is estimated, especially at contact.
    # Limit its influence without accepting arbitrary overlap in the image.
    index_gap = pinch_gap(p, 8, scale)
    middle_gap = pinch_gap(p, 12, scale)

    def touching(tip: int, name: str) -> bool:
        gap = index_gap if tip == 8 else middle_gap
        threshold = min(release, pinch + .19) if held == name else pinch
        return gap < threshold and abs(p[4, 2] - p[tip, 2]) < .55 * scale

    # Shaka has a splayed thumb and pinky with the three inner fingers
    # curled. Measure spread in the image plane so depth alone cannot arm it.
    if (little >= .22 and max(index, middle, ring) < .14
            and dist(p[4, :2], p[20, :2]) >= 1.15 * scale
            and dist(p[4, :2], p[5, :2]) >= .52 * scale
            and dist(p[4, :2], p[9, :2]) > dist(p[3, :2], p[9, :2]) + .12 * scale
            and min(index_gap, middle_gap) > pinch):
        return "shaka"

    # Rock uses the two outer fingers. The thumb may rest on the curled pair.
    if (index >= .30 and little >= .24 and max(middle, ring) < .12
            and dist(p[8], p[20]) > .45 * scale and not touching(8, "left")
            and dist(p[0, :2], p[9, :2]) > .55 * scale):
        return "rock"

    # A deliberate V widens toward the fingertips. A parallel pair scrolls.
    spread = dist(p[8, :2], p[12, :2])
    if (min(index, middle) >= .30 and max(ring, little) < .15
            and spread >= .68 * scale and spread > dist(p[6, :2], p[10, :2]) + .18 * scale
            and not touching(8, "left") and not touching(12, "right")):
        return "peace"

    # A thumb resting against a tucked index is common for middle + ring
    # scrolling. Give this distinct pose priority over starting a pinch.
    ring_threshold = .19 if held == RING_SCROLL else .27
    if (index < .32 and min(reach) < .25 and min(middle, ring) >= ring_threshold and little < .35
            and held not in ("left", "right") and not touching(12, "right")):
        return RING_SCROLL

    # A bent finger can turn back toward the palm. Its middle joint
    # must still project forward and its tip must clear the folded fingers.
    folded = max(reach) < .15

    def distinct(tip: int) -> bool:
        return (dist(p[tip-2], p[0]) > 1.30 * scale
                and all(dist(p[tip], p[i]) > .30 * scale
                        for i in (8, 12, 16, 20) if i != tip))

    index_reach = dist(p[8], p[0]) / scale
    middle_reach = dist(p[12], p[0]) / scale
    curled_index = (held in ("point", "left") and index_reach > 1.0
                    and (folded or index_reach <= 1.12) and distinct(8))
    # A resting thumb on a tucked middle finger while pointing is common.
    # Only admit a curled middle finger from a folded pose or an existing pinch.
    curled_middle = (held in ("point", "right") and (folded or held == "right")
                     and middle_reach > 1.12 and distinct(12))
    left = touching(8, "left") and (
        (index_reach > 1.12 and not folded)
        or (curled_index and (held == "left" or index_gap < .8 * pinch)))
    right = touching(12, "right") and (
        (not folded and middle_reach > 1.30 and (held == "right" or middle > .05))
        or (curled_middle and (held == "right" or middle_gap < .8 * pinch)))
    if left and right:
        # A nearby second fingertip can be inside the contact radius too.
        # Never guess on a tie or switch buttons during an existing press.
        if (min(index_gap, middle_gap) > .7 * pinch or max(index_gap, middle_gap) < .7 * pinch
                or abs(index_gap - middle_gap) < .10):
            return "unknown"
        nearest = "left" if index_gap < middle_gap else "right"
        if held in ("left", "right") and nearest != held:
            return "unknown"
        return nearest
    if left:
        return "left"
    if right:
        return "right"
    if folded:
        # Allow the thumb to open before the selected finger straightens.
        opened = min(release, pinch + .19)
        # A pinch can fold into the palm after contact. Retain the known
        # finger only when its tip is still distinguishable from the fist.
        if held == "left":
            separated = min(dist(p[8], p[i]) for i in (12, 16, 20)) > .15 * scale
            raised_joint = dist(p[6], p[0]) > 1.15 * scale
            visible = separated and (index_reach > .78 or (raised_joint and index_reach > .65))
            other_gap = min(middle_gap, pinch_gap(p, 16, scale), pinch_gap(p, 20, scale))
            if visible and touching(8, "left") and other_gap > index_gap + .08:
                return INDEX_CURL
            # During release the thumb no longer needs to be closest to
            # the index. It must be clear of all the other fingertips.
            if visible and raised_joint and index_gap >= opened and other_gap >= pinch:
                return "neutral"
        if ((held == "left" and curled_index and index_gap >= opened) or
                (held == "right" and curled_middle and middle_gap >= opened)):
            return "neutral"
        return "fist"
    if min(reach) >= .25:
        return "palm"
    if index < .20 or max(ring, little) >= .38:
        return "neutral"
    # Hysteresis keeps a relaxed middle finger from stealing pointer frames.
    if middle >= (.19 if held == "scroll" else .30) and dist(p[12], p[0]) > 1.30 * scale:
        return "scroll"
    return "point"


class Scroll:
    """One uninterrupted two-finger gesture. Advance only on fresh hand frames."""

    def __init__(self, xy: np.ndarray, ms: int):
        self.anchor = self.previous = xy.copy()
        self.last = self.moved = ms
        self.axis = None
        self.speed = self.glide = 0.
        self.stroke = 0.
        self.returning = False
        self.origin = 0.

    def reposition(self, axis: int, travel: float, xy: np.ndarray, ms: int) -> bool:
        """After a pause, let the fingers retrace the last stroke silently."""
        if axis != self.axis or ms - self.moved > 1000:
            self.returning = False
            self.stroke = 0.
            return False
        backwards = travel * self.stroke < 0
        if not self.returning:
            if not (backwards and abs(self.stroke) >= .025 and
                    ms - self.moved >= 150 and abs(travel) >= .006):
                return False
            self.returning = True
            self.origin = self.anchor[axis] - self.stroke
            self.speed = self.glide = 0.
        if not backwards:
            if abs(travel) < .006:
                return True
            self.returning = False
            self.stroke = 0.
            return False
        # Consume only the previous stroke plus a small overshoot allowance.
        # Continuing past it deliberately starts scrolling the other way.
        if (xy[axis] - self.origin) * np.sign(self.stroke) < -.02:
            self.returning = False
            self.stroke = 0.
            return False
        self.anchor = xy.copy()
        self.moved = ms
        return True

    def update(self, xy: np.ndarray, ms: int, out: Controller) -> None:
        dt = ms - self.last
        self.last = ms
        step = xy - self.previous
        self.previous = xy.copy()
        delta = xy - self.anchor
        axis = int(np.argmax(abs(delta)))
        if self.axis is not None and axis != self.axis:
            if abs(delta[axis]) < max(.014, 1.6 * abs(delta[self.axis])):
                axis = self.axis
        travel = delta[axis]
        if self.reposition(axis, travel, xy, ms):
            return
        continuing = axis == self.axis and travel * self.speed > 0
        threshold = .0025 if continuing else .009
        if self.glide and np.max(abs(delta)) < .006:
            # Integrate exponential decay over the actual frame interval.
            # Hold the anchor fixed so small deliberate reversals accumulate.
            decay = exp(-dt / 165)
            pixels = round(self.glide * 165 * (1 - decay))
            self.glide *= decay
            self.speed = 0.
            if ms - self.moved > 550 or abs(self.glide) < .045:
                self.glide = 0.
                return
            axis = self.axis
        else:
            self.glide = 0.
            if abs(travel) < threshold:
                return
            # Pixels per millisecond. Two fast steps in the same direction
            # are required so a single noisy landmark cannot launch a glide.
            distance = float(np.clip(travel * 1800, -90, 90))
            speed = float(np.clip(step[axis] * 1800, -90, 90)) / dt
            if speed * distance <= 0:
                speed = 0.
            if continuing and ms - self.moved <= 100 and min(abs(speed), abs(self.speed)) >= .65:
                self.glide = float(np.clip(.5 * (speed + self.speed), -2., 2.))
            if travel * self.stroke < 0:
                self.stroke = 0.
            self.stroke += travel
            self.speed = speed
            self.axis = axis
            self.anchor = xy.copy()
            self.moved = ms
            pixels = round(distance)
        pixels = max(-90, min(90, pixels))
        if pixels:
            out.emit("scroll", 0 if axis else -pixels, pixels if axis else 0)


class AimLock:
    """Hold the last displayed position while a settled hand closes a pinch."""

    def __init__(self):
        self.history = deque()
        self.tip = None
        self.until = 0
        self.gaps = None
        self.older_gaps = None

    def observe(self, t: int, cursor: np.ndarray, p: np.ndarray, pinch: float) -> bool:
        scale = dist(p[0], p[9])
        gaps = {tip: pinch_gap(p, tip, scale) for tip in (8, 12)}
        previous, older = self.gaps, self.older_gaps
        self.older_gaps, self.gaps = previous, gaps
        palm = p[9, :2]
        if self.tip is not None:
            gap = gaps[self.tip]
            if gap < self.minimum - .035:
                self.minimum = gap
                self.progress_at = t
            if gap > self.minimum + .10:
                self.tip = None
                self.until = 0
            elif (t - self.progress_at > 85 or dist(palm, self.palm) > .15 * scale or
                  dist(p[8, :2], self.finger) > .32 * scale):
                self.until = 0
            # Do not rearm mid-approach after moving away or timing out.
            if t < self.until:
                return True

        # Evaluate the pointer's recent path before this frame's pinch arc
        # can move it. Hovering alone never stops the cursor.
        while self.history and t - self.history[0][0] > 125:
            self.history.popleft()
        if self.tip is None and self.history and previous is not None:
            last, _, palm0, finger0 = self.history[-1]
            settled = (t - last <= 80 and t - self.history[0][0] >= 60
                       and all(dist(cursor, point) <= 9 for _, point, _, _ in self.history)
                       and dist(palm, palm0) <= .15 * scale
                       and dist(p[8, :2], finger0) <= .32 * scale)
            if settled:
                for tip, gap in gaps.items():
                    if tip == 12 and (dist(p[12], p[0]) <= 1.30 * scale or
                                      dist(p[12], p[0]) - dist(p[10], p[0]) <= .05 * scale):
                        continue
                    closing = previous[tip] - gap
                    sustained = older is not None and closing > .045 and older[tip] - gap > .14
                    if gap < pinch + .80 and (closing > .12 or sustained):
                        self.tip, self.minimum = tip, gap
                        self.palm, self.finger = palm0, finger0
                        self.progress_at = t
                        self.until = t + 220
                        self.history.clear()
                        return True
        return False

    def record(self, t: int, cursor: np.ndarray, p: np.ndarray) -> None:
        self.history.append((t, cursor.copy(), p[9, :2].copy(), p[8, :2].copy()))


class Mouse:
    def __init__(self, controller: Controller, size: tuple[int, int], relative: bool = False,
                 alpha: float = .4, sensitivity: float = 1.5, kind: str = "ema",
                 beta: float = 5, bounds=(.12, .12, .88, .88), pinch: float = .27,
                 release: float = .43, hand: str = "Either") -> None:
        if not 0 < alpha <= 1 or not 0 < sensitivity <= 10 or min(size) < 2:
            raise ValueError("Invalid motion settings")
        self.filter = Filter(kind, alpha, beta)
        self.low, self.high = np.asarray(bounds, dtype=float).reshape(2, 2)
        if not (np.all(self.low >= 0) and np.all(self.high <= 1)
                and np.all(self.high - self.low >= .2) and .05 <= pinch < release <= .7
                and hand in ("Either", "Left", "Right")):
            raise ValueError("Invalid calibration")
        self.region = AbsoluteRegion(self.low, self.high, sensitivity)
        self.hand, self.pinch, self.release = hand, pinch, release
        self.out = controller
        self.limit = np.array(size) - 1
        self.cursor = self.limit / 2
        self.relative, self.gain = relative, sensitivity
        self.commands = SystemGestures()
        self.empty_since = None
        self.active = False
        self.feedback: Callable[[str], None] | None = None
        self.mode = ""
        self.last = self.clicked = -1000
        self.drag = False
        self.reset()

    def notify(self, event: str) -> None:
        if self.feedback:
            self.feedback(event)

    def reset(self, reason: str = "cancel_tracking") -> None:
        if self.commands.switching:
            self.out.emit("app_cancel")
        self.commands.clear()
        self.shaka_release = None
        cancelled = self.mode in ("left", "right") and not self.drag
        if self.drag:
            self.out.emit("up")
        self.drag = False
        self.owner = None
        self.mode = ""
        self.scroll = None
        self.previous = None
        self.point_since = None
        self.ready = False
        self.left_at = -1000
        self.left_position = None
        self.aim = AimLock()
        self.opening = None
        if cancelled and self.active:
            self.notify(reason)

    def stop(self) -> None:
        self.empty_since = None
        self.commands.rock_locked = self.commands.shaka_locked = False
        self.active = False
        self.reset()

    def move(self, xy: np.ndarray) -> None:
        if self.previous is None:
            self.filter.ms = None
        edge = 0.
        if not self.relative:
            # Allow a small run-out so smoothing can reach the boundary.
            # The filter itself must never accumulate off-screen travel.
            xy = np.clip(xy, self.region.low - .012, self.region.high + .012)
            # Fade in over the outer 15% of the calibrated vertical range.
            top = xy[1] - self.region.low[1]
            bottom = self.region.high[1] - xy[1]
            span = self.region.high[1] - self.region.low[1]
            edge = min(1., max(0., (.15 - top / span) / .10))
            # The lower mapping has higher gain. Start helping earlier there.
            dock = min(1., max(0., (.22 - bottom / span) / .10))
        else:
            dock = 0.
        xy = self.filter.update(xy, self.last, edge=max(edge, dock), dock=dock)
        if self.relative:
            if self.previous is not None:
                self.cursor += self.gain * (xy - self.previous) * self.limit
        else:
            xy = self.filter.constrain(self.region.low, self.region.high)
            self.cursor = self.region.project(xy) * self.limit
        self.previous = xy.copy()
        self.cursor = np.clip(self.cursor, 0, self.limit)
        self.out.emit("move", *map(round, self.cursor))

    def drag_ready(self, hand: Hand, t: int, gap: float) -> bool:
        # The fingertip curls naturally during a click. Measure the wrist
        # and knuckle centroid instead, and reject motion during release.
        delta = hand.center - self.drag_origin
        if gap >= self.pinch or hypot(*delta) < self.drag_distance:
            self.drag_candidate = None
            return False
        previous = self.drag_candidate
        self.drag_candidate = (t, delta)
        if previous is None or t - self.start < 350:
            return False
        stamp, prior = previous
        # Two consecutive displaced samples must agree on direction.
        return t - stamp <= 100 and delta @ prior >= .7 * hypot(*delta) * hypot(*prior)

    def step(self, frame: Frame) -> None:
        t = frame.ms
        if not self.active or frame.hands:
            self.empty_since = None
        elif self.empty_since is None:
            self.empty_since = t
        elif t - self.empty_since >= 600:
            # Sustained absence releases media gestures. A single dropped frame,
            # an ambiguous pose or a second hand must not rearm it.
            self.commands.rock_locked = self.commands.shaka_locked = False
        if not self.active or len(frame.hands) != 1:
            self.reset()
            return
        h = frame.hands[0]
        if self.hand not in ("Either", h.label):
            self.reset()
            return
        if self.owner != h.id or not 0 < t - self.last <= 180:
            self.reset()
            self.owner, self.acquired = h.id, t
        elapsed = t - self.last
        self.last = t
        state = pose(h, self.mode, self.pinch, self.release)
        if state == "shaka" and self.mode in SCROLL_TIPS:
            # The scrolling pair is folded. Drop momentum and count this frame.
            self.scroll = self.point_since = None
            self.mode = ""
        if self.commands.shaka_locked:
            if state in ("shaka", "unknown"):
                self.shaka_release = None
            elif self.shaka_release is None:
                self.shaka_release = t
            elif t - self.shaka_release >= 150:
                self.commands.shaka_locked = False
                self.shaka_release = None
        # A command cannot take over a click, drag or scroll. While a
        # sequence owns the hand, suppress all ordinary pointer effects.
        if (self.mode in ("", "neutral", "point", "palm") and state != "unknown"
                and t >= self.aim.until):
            was_armed = self.commands.armed
            command = self.commands.update(h, state, t)
            if self.commands.armed and not was_armed:
                self.notify(self.commands.source + "_ready")
            if command or self.commands.source:
                self.previous = None
                self.aim = AimLock()
                self.mode = ""
                self.ready = False
                self.acquired = t
                self.left_at = -1000
                if command:
                    self.out.emit(command)
                return
        # A wide V uses the same scrolling path as parallel fingers.
        if state == "peace":
            state = "scroll"
        if state in SCROLL_TIPS:
            first, second = SCROLL_TIPS[state]
            xy = (h.points[first, :2] + h.points[second, :2]) / 2
        else:
            xy = h.points[8, :2]
        if state in ("unknown", "fist", "rock", "shaka"):
            reason = "cancel_fist" if state == "fist" else "cancel_ambiguous"
            if self.mode == "point" and t < self.aim.until:
                self.notify(reason)
            self.reset(reason)
            return
        if not self.ready:
            self.ready = t - self.acquired >= 150 and (
                state in ("point", "neutral", "palm") or state in SCROLL_TIPS)
            if not self.ready:
                return
        if self.mode in SCROLL_TIPS:
            # A briefly hidden finger can look like pointing or pinching.
            # Drop momentum now, but keep the cursor parked until the index
            # has been pointing continuously for about three 30 Hz intervals.
            if state != "point":
                self.point_since = None
            if state not in SCROLL_TIPS:
                self.scroll = None
                if state != "point":
                    return
                if self.point_since is None:
                    self.point_since = t
                if t - self.point_since < 95:
                    return
                self.point_since = None
        if self.mode in ("left", "right"):
            tip = 8 if self.mode == "left" else 12
            scale = dist(h.points[0], h.points[9])
            gap = pinch_gap(h.points, tip, scale)
            # A deliberate hand translation can still become a drag. If
            # released early, do not click the target we have moved away from.
            if self.lock_palm is not None and dist(h.points[9, :2], self.lock_palm) > .25 * scale:
                self.abandoned = True
            if state == INDEX_CURL:
                # Never infer a new click or start dragging from a fold.
                # Stop a live drag immediately if the hand closes.
                # A visible, tight contact is evidence throughout a click.
                # Only uncertain contact needs the shorter grace period.
                if (self.drag or self.opening is not None
                        or t - self.start > MAX_CLICK_MS
                        or (gap >= self.pinch and t - self.last_clear_contact > INDEX_CURL_MS)
                        or dist(h.center, self.drag_origin) > .25 * scale):
                    self.reset("cancel_fist")
                    return
                if gap < self.pinch:
                    self.last_clear_contact = t
                    self.contact_gap = min(self.contact_gap, gap)
                self.drag_candidate = None
                return
            if state == self.mode:
                self.last_clear_contact = t
                self.contact_gap = min(self.contact_gap, gap)
                self.opening = None
                if state == "left" and not self.drag and self.drag_ready(h, t, gap):
                    self.drag = True
                    self.out.emit("down")
                    self.notify("drag")
                if self.drag:
                    self.move(xy)
                return
            if self.drag:
                self.reset()
                return
            self.drag_candidate = None
            # The fingers may pass through neutral (or two extended fingers
            # after a middle pinch) before returning to a pointing pose.
            if self.opening is None:
                self.opening = t
            settling = t - self.opening <= RELEASE_WINDOW_MS
            if settling and (state == "neutral" or (self.mode == "right" and state == "scroll")):
                return
            duration = self.opening - self.start
            # A short tap may occupy only one frame. Require a recent
            # pointing sample, strong contact and clear separation on release.
            quick = (12 <= duration < 65 and self.approached and elapsed <= 80
                     and self.contact_gap <= .75 * self.pinch
                     and gap >= self.pinch + .15)
            if self.abandoned:
                self.notify("cancel_moved")
            elif not settling:
                self.notify("cancel_release")
            elif state != "point":
                self.notify("cancel_pose")
            elif duration > MAX_CLICK_MS:
                self.notify("cancel_long")
            elif duration < 65 and not quick:
                self.notify("cancel_brief")
            elif t - self.clicked < 120:
                self.notify("cancel_repeat")
            else:
                double = (self.mode == "left" and t - self.left_at <= 350
                          and self.left_position is not None
                          and dist(self.cursor, self.left_position) <= 10)
                self.out.emit("second_click" if double else self.mode)
                self.left_at = t if self.mode == "left" and not double else -1000
                self.left_position = self.cursor.copy()
                self.clicked = t
            self.mode = ""
            self.opening = None
            self.previous = None
            return
        if state in ("left", "right"):
            tip = 8 if state == "left" else 12
            scale = dist(h.points[0], h.points[9])
            self.contact_gap = pinch_gap(h.points, tip, scale)
            self.last_clear_contact = t
            if state == "left":
                self.drag_origin = h.center
                self.drag_distance = max(.025, .18 * scale)
                self.drag_candidate = None
            self.approached = (self.mode == "point" and elapsed <= 80
                               and self.aim.gaps is not None
                               and self.aim.gaps[tip] - self.contact_gap >= .15)
            locked = self.aim.tip == tip and t < self.aim.until
            self.lock_palm = self.aim.palm if locked else None
            self.abandoned = False
            self.notify("pinch_" + state)
        if state != "point" and self.mode == "point":
            self.aim = AimLock()
        # Re-anchor after a dropout so motion during the gap is discarded.
        if state != self.mode or (state in SCROLL_TIPS and self.scroll is None):
            self.scroll = Scroll(xy, t) if state in SCROLL_TIPS else None
            self.mode, self.start = state, t
            self.previous = None
        if state == "point":
            if not self.aim.observe(t, self.cursor, h.points, self.pinch):
                self.move(xy)
                self.aim.record(t, self.cursor, h.points)
        elif state in SCROLL_TIPS and t - self.start >= 32:
            if t - self.scroll.last > 100:
                self.scroll = Scroll(xy, t)
            else:
                self.scroll.update(xy, t, self.out)
