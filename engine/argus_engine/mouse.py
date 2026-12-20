from math import dist, exp, hypot
from typing import Protocol

import numpy as np

from .motion import AbsoluteRegion, Filter
from .tracking import Frame, Hand


RING_SCROLL = "scroll (middle + ring)"
SCROLL_TIPS = {"scroll": (8, 12), RING_SCROLL: (12, 16)}


class Controller(Protocol):
    def emit(self, action: str, *args: int) -> None: ...


class Mock:
    def __init__(self) -> None:
        self.actions: list[tuple] = []

    def emit(self, action: str, *args: int) -> None:
        self.actions.append((action, *args))


def pose(hand: Hand, held: str, pinch: float = .27, release: float = .43) -> str:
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
    def touching(tip: int, name: str) -> bool:
        dx, dy, dz = p[4] - p[tip]
        gap = hypot(dx, dy, .65 * dz) / scale
        threshold = min(release, pinch + .19) if held == name else pinch
        return gap < threshold and abs(dz) < .55 * scale

    # A thumb resting against a tucked index is common for middle + ring
    # scrolling. Give this distinct pose priority over starting a pinch.
    ring_threshold = .19 if held == RING_SCROLL else .27
    if (index < .32 and min(reach) < .25 and min(middle, ring) >= ring_threshold and little < .35
            and held not in ("left", "right") and not touching(12, "right")):
        return RING_SCROLL

    # A bent index can touch the thumb while the other fingers are folded.
    # Require contact outside the palm so a tucked fist still suspends input.
    left = touching(8, "left") and dist(p[8], p[0]) > 1.12 * scale
    right = (touching(12, "right") and dist(p[12], p[0]) > 1.30 * scale
             and (held == "right" or middle > .05))
    if left and right:
        return "unknown"
    if left:
        return "left"
    if max(reach) < .15:
        return "fist"
    if right:
        return "right"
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
        self.active = False
        self.last = self.clicked = -1000
        self.drag = False
        self.reset()

    def reset(self) -> None:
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
        self.last_gap = None
        self.freeze_until = 0
        self.opening = None

    def stop(self) -> None:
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

    def step(self, frame: Frame) -> None:
        t = frame.ms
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
        self.last = t
        state = pose(h, self.mode, self.pinch, self.release)
        if state in SCROLL_TIPS:
            first, second = SCROLL_TIPS[state]
            xy = (h.points[first, :2] + h.points[second, :2]) / 2
        else:
            xy = h.points[8, :2]
        if state in ("unknown", "fist"):
            self.reset()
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
            if state == self.mode:
                self.opening = None
                if state == "left" and t - self.start >= 350 and dist(xy, self.anchor) > .025 and not self.drag:
                    self.drag = True
                    self.out.emit("down")
                if self.drag:
                    self.move(xy)
                return
            if self.drag:
                self.reset()
                return
            # The fingers may pass through neutral (or two extended fingers
            # after a middle pinch) before returning to a pointing pose.
            if self.opening is None:
                self.opening = t
            settling = t - self.opening <= 130
            if settling and (state == "neutral" or (self.mode == "right" and state == "scroll")):
                return
            duration = self.opening - self.start
            if state == "point" and settling and 65 <= duration <= 500 and t - self.clicked >= 120:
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
        if state != "point":
            self.last_gap = None
            self.freeze_until = 0
        # Re-anchor after a dropout so motion during the gap is discarded.
        if state != self.mode or (state in SCROLL_TIPS and self.scroll is None):
            self.scroll = Scroll(xy, t) if state in SCROLL_TIPS else None
            self.mode, self.start, self.anchor = state, t, xy.copy()
            self.previous = None
        if state == "point":
            # Hold the target briefly as the thumb closes. This keeps the
            # index fingertip's inward arc from moving off a small button.
            p = h.points
            gap = dist(p[4], p[8]) / dist(p[0], p[9])
            # Near the Dock the higher vertical gain amplifies the pinch arc.
            # Hold the hovered icon earlier, without moving the click target.
            bottom = self.cursor[1] >= self.limit[1] * .88
            approach = self.pinch + (.36 if bottom else .22)
            if (self.last_gap is not None and self.last_gap - gap > .055
                    and gap < approach and t >= self.freeze_until):
                self.freeze_until = t + (160 if bottom else 100)
            self.last_gap = gap
            if t >= self.freeze_until or gap >= approach:
                self.move(xy)
        elif state in SCROLL_TIPS and t - self.start >= 32:
            if t - self.scroll.last > 100:
                self.scroll = Scroll(xy, t)
            else:
                self.scroll.update(xy, t, self.out)
