from math import dist

import numpy as np

from .tracking import Frame


class Calibration:
    prompts = (
        "Rest your hand comfortably near the center.",
        "Point to your comfortable upper left.",
        "Point to your comfortable lower right.",
        "Touch your thumb and index finger together.",
        "Separate your thumb and index finger to release.",
        "Ready to save. Mouse control is still off.",
    )

    def __init__(self, hand: str):
        self.hand = hand
        self.owner = None
        self.last = -1000
        self.samples = []
        self.values = []
        self.result = None

    def observe(self, frame: Frame) -> dict:
        if self.result is not None:
            return self.status()
        step = len(self.values)
        h = frame.hands[0] if len(frame.hands) == 1 else None
        if h is None or self.hand not in ("Either", h.label):
            self.samples.clear()
            return self.status()
        if self.owner != h.id or not 0 < frame.ms - self.last <= 180:
            self.samples.clear()
        self.owner, self.last = h.id, frame.ms
        p = h.points
        scale = dist(p[0], p[9])
        if scale < .035:
            self.samples.clear()
            return self.status()
        x, y = p[8, :2]
        gap = dist(p[4], p[8]) / scale
        valid = (
            .25 < h.center[0] < .75 and .25 < h.center[1] < .85,
            0 <= x < .38 and 0 <= y < .38,
            .62 < x <= 1 and .62 < y <= 1,
            gap < .30,
            gap > .55,
        )[step]
        if not valid:
            self.samples.clear()
            return self.status()
        sample = h.center if step == 0 else (p[8, :2] if step < 3 else np.array([gap]))
        tolerance = .055 if step < 3 else .18
        if self.samples and dist(sample, self.samples[0][1]) > tolerance:
            self.samples.clear()
        self.samples.append((frame.ms, sample))
        if frame.ms - self.samples[0][0] >= 750:
            self.values.append(np.median([s for _, s in self.samples], axis=0).tolist())
            self.samples.clear()
            if len(self.values) == 5:
                neutral, low, high, closed, opened = self.values
                pinch = min(.35, max(.16, closed[0] + .075))
                release = min(.6, max(pinch + .1, opened[0] * .75))
                self.result = dict(neutral=neutral, bounds=low + high, pinch=pinch, release=release)
        return self.status()

    def status(self) -> dict:
        elapsed = self.last - self.samples[0][0] if self.samples else 0
        return dict(prompt=self.prompts[len(self.values)], step=len(self.values),
                    progress=elapsed / 750, result=self.result)
