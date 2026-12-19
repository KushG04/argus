from math import dist
from typing import Protocol

import numpy as np

from .tracking import Frame, Hand


class Controller(Protocol):
    def emit(self, action: str, *args: int) -> None: ...


class Mock:
    def __init__(self) -> None:
        self.actions: list[tuple] = []

    def emit(self, action: str, *args: int) -> None:
        self.actions.append((action, *args))


def pose(hand: Hand, held: str) -> str:
    p = hand.points
    scale = dist(p[0], p[9])
    if scale < .035:
        return "unknown"
    extended = [dist(p[i], p[0]) > 1.15 * dist(p[i-2], p[0]) for i in (8, 12, 16, 20)]
    if not any(extended):
        return "fist"
    for name, tip in (("left", 8), ("right", 12)):
        if dist(p[4], p[tip]) / scale < (.43 if name == held else .27):
            return name
    if all(extended):
        return "palm"
    if extended == [True, True, False, False]:
        return "scroll"
    return "point" if extended == [True, False, False, False] else "neutral"


class Mouse:
    def __init__(self, controller: Controller, size: tuple[int, int], relative: bool = False,
                 alpha: float = .4, sensitivity: float = 1.5) -> None:
        if not 0 < alpha <= 1 or not 0 < sensitivity <= 10 or min(size) < 2:
            raise ValueError("Invalid motion settings")
        self.out = controller
        self.limit = np.array(size) - 1
        self.cursor = self.limit / 2
        self.relative, self.alpha, self.gain = relative, alpha, sensitivity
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

    def stop(self) -> None:
        self.active = False
        self.reset()

    def move(self, xy: np.ndarray) -> None:
        if self.relative:
            if self.previous is not None:
                self.cursor += self.gain * (xy - self.previous) * self.limit
        else:
            target = np.clip((xy - .12) / .76, 0, 1) * self.limit
            self.cursor = target if self.previous is None else self.cursor + self.alpha * (target - self.cursor)
        self.previous = xy.copy()
        self.cursor = np.clip(self.cursor, 0, self.limit)
        self.out.emit("move", *map(round, self.cursor))

    def step(self, frame: Frame) -> None:
        t = frame.ms
        if not self.active or len(frame.hands) != 1:
            self.reset()
            return
        h = frame.hands[0]
        if self.owner != h.id or not 0 < t - self.last <= 180:
            self.reset()
            self.owner, self.acquired = h.id, t
        self.last = t
        state = pose(h, self.mode)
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
                if state == "left" and t - self.start >= 350 and dist(xy, self.anchor) > .025 and not self.drag:
                    self.drag = True
                    self.out.emit("down")
                if self.drag:
                    self.move(xy)
                return
            if self.drag:
                self.reset()
                return
            if state == "point" and 65 <= t - self.start <= 500 and t - self.clicked >= 120:
                double = self.mode == "left" and t - self.left_at <= 350
                self.out.emit("second_click" if double else self.mode)
                self.left_at = t if self.mode == "left" and not double else -1000
                self.clicked = t
            self.mode = ""
            self.previous = None
            return
        if state != self.mode:
            self.mode, self.start, self.anchor = state, t, xy.copy()
            self.previous = None
        if state == "point":
            if self.relative and self.previous is not None:
                xy = self.previous + self.alpha * (xy - self.previous)
            self.move(xy)
        elif state == "scroll" and t - self.start >= 80:
            delta = xy - self.anchor
            axis = int(np.argmax(abs(delta)))
            if abs(delta[axis]) >= .025:
                direction = int(np.sign(delta[axis]))
                self.out.emit("scroll", 0 if axis else direction, -direction if axis else 0)
                self.anchor, self.start = xy.copy(), t
