from math import dist, hypot
from typing import Protocol

import numpy as np

from .motion import AbsoluteRegion, Filter
from .tracking import Frame, Hand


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
    if middle >= (.30 if held == "scroll" else .40):
        return "scroll"
    return "point"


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
        self.previous = None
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
        if not self.relative:
            # Allow a small run-out so smoothing can reach the boundary.
            # The filter itself must never accumulate off-screen travel.
            xy = np.clip(xy, self.region.low - .012, self.region.high + .012)
        xy = self.filter.update(xy, self.last)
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
        xy = h.points[8, :2]
        if state in ("unknown", "fist"):
            self.reset()
            return
        if not self.ready:
            self.ready = t - self.acquired >= 150 and state in ("point", "neutral", "palm")
            if not self.ready:
                return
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
        if state != self.mode:
            self.mode, self.start, self.anchor = state, t, xy.copy()
            self.previous = None
        if state == "point":
            # Hold the target briefly as the thumb closes. This keeps the
            # index fingertip's inward arc from moving off a small button.
            p = h.points
            gap = dist(p[4], p[8]) / dist(p[0], p[9])
            if (self.last_gap is not None and self.last_gap - gap > .055
                    and gap < self.pinch + .22 and t >= self.freeze_until):
                self.freeze_until = t + 100
            self.last_gap = gap
            if t >= self.freeze_until or gap >= self.pinch + .22:
                self.move(xy)
        elif state == "scroll" and t - self.start >= 80:
            delta = xy - self.anchor
            axis = int(np.argmax(abs(delta)))
            if abs(delta[axis]) >= .025:
                direction = int(np.sign(delta[axis]))
                self.out.emit("scroll", 0 if axis else direction, -direction if axis else 0)
                self.anchor, self.start = xy.copy(), t
