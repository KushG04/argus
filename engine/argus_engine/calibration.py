from math import dist

import numpy as np

from .mouse import INDEX_CURL, MAX_CLICK_MS, SCROLL_TIPS, pinch_gap, pose
from .tracking import Frame, Hand


class Calibration:
    prompts = (
        "Rest your hand comfortably near the center.",
        "Point to your comfortable upper left.",
        "Point to your comfortable lower right.",
        "Point, then tap thumb to index and release three times.",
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
        self.taps = []
        self.armed = False
        self.contact = None

    def interrupt(self) -> None:
        self.samples.clear()
        self.armed = False
        self.contact = None

    def tap(self, hand: Hand, ms: int, gap: float) -> None:
        # Count one minimum per complete point -> contact -> point cycle.
        # A single long hold must never count as three samples.
        held = "left" if self.contact is not None else "point"
        state = pose(hand, held, .35, .55)
        if self.contact is not None and ms - self.contact[0] > MAX_CLICK_MS:
            self.interrupt()
        if gap > .55 and state == "point":
            if self.contact is not None:
                self.taps.append(self.contact[1])
                if len(self.taps) == 3:
                    self.values.append([float(np.median(self.taps))])
            self.contact = None
            self.armed = True
        elif state in SCROLL_TIPS or state in ("fist", "unknown", "right", "palm"):
            self.interrupt()
        elif self.armed and state in ("left", INDEX_CURL):
            start, best = self.contact or (ms, gap)
            self.contact = (start, min(best, gap))

    def observe(self, frame: Frame) -> dict:
        if self.result is not None:
            return self.status()
        step = len(self.values)
        h = frame.hands[0] if len(frame.hands) == 1 else None
        if h is None or self.hand not in ("Either", h.label):
            self.interrupt()
            return self.status()
        if self.owner != h.id or not 0 < frame.ms - self.last <= 180:
            self.interrupt()
            self.taps.clear()
        self.owner, self.last = h.id, frame.ms
        p = h.points
        scale = dist(p[0], p[9])
        if scale < .035:
            self.interrupt()
            return self.status()
        x, y = p[8, :2]
        gap = pinch_gap(p, 8, scale)
        if step == 3:
            self.tap(h, frame.ms, gap)
            return self.status()
        valid = (
            .25 < h.center[0] < .75 and .25 < h.center[1] < .85,
            0 <= x < .38 and 0 <= y < .38,
            .62 < x <= 1 and .62 < y <= 1,
            False,  # tap step handled above
            gap > .55,
        )[step]
        if not valid:
            self.interrupt()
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
                pinch = min(.35, max(.16, closed[0] + .10))
                release = min(.6, max(pinch + .1, opened[0] * .75))
                self.result = dict(neutral=neutral, bounds=low + high, pinch=pinch, release=release)
        return self.status()

    def status(self) -> dict:
        if len(self.values) == 3:
            cue = "Release to pointing" if self.contact else "Point, then tap thumb to index"
            return dict(step=3, progress=len(self.taps) / 3, result=None,
                        prompt=f"{cue} ({len(self.taps)}/3). Skip the hold for this step.")
        elapsed = self.last - self.samples[0][0] if self.samples else 0
        return dict(prompt=self.prompts[len(self.values)], step=len(self.values),
                    progress=elapsed / 750, result=self.result)
