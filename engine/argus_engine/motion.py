"""Timestamped filters in normalized camera coordinates."""
from math import pi
import numpy as np

FILTERS = ("raw", "ema", "kalman", "one-euro")


class Filter:
    def __init__(self, kind: str, alpha: float, beta: float = 5):
        if kind not in FILTERS or not 0 < alpha <= 1 or not 0 <= beta <= 20:
            raise ValueError("Invalid filter")
        self.kind, self.alpha, self.beta = kind, alpha, beta
        self.ms = None

    def update(self, xy: np.ndarray, ms: int) -> np.ndarray:
        if self.ms is None or not 0 < ms - self.ms <= 180:
            self.ms = ms
            self.last = self.position = xy.copy()
            self.speed = np.zeros(2)
            self.cov = np.diag([.006**2, 1.])
            return self.position
        dt = (ms - self.ms) / 1000
        self.ms = ms
        if self.kind == "kalman":
            # Both axes share covariance. Acceleration noise drives velocity.
            transition = np.array([[1., dt], [0., 1.]])
            noise = np.array([dt**2 / 2, dt]) * 7
            prior = transition @ self.cov @ transition.T + np.outer(noise, noise)
            gain = prior[:, 0] / (prior[0, 0] + .006**2)
            self.cov = prior - np.outer(gain, prior[0])
            predicted = self.position + self.speed * dt
            residual = xy - predicted
            self.position = predicted + gain[0] * residual
            self.speed += gain[1] * residual
        else:
            alpha = self.alpha if self.kind == "ema" else 1.
            if self.kind == "one-euro":
                self.speed += ((xy - self.last) / dt - self.speed) / (1 + 1 / (2*pi*dt))
                # Increase bandwidth while trailing a moving target. Ignore
                # sub-jitter residuals and keep the stationary cutoff unchanged.
                excess = max(0., np.linalg.norm(xy - self.position) - .015)
                cutoff = 1.1 + self.beta * (np.linalg.norm(self.speed) + excess / dt)
                alpha = 1 / (1 + 1 / (2*pi*dt*cutoff))
            self.position = self.position + alpha * (xy - self.position)
        self.last = xy.copy()
        return self.position

    def constrain(self, low: np.ndarray, high: np.ndarray) -> np.ndarray:
        """Clear outward momentum independently on each saturated axis."""
        bounded = np.clip(self.position, low, high)
        self.speed[bounded != self.position] = 0
        self.position = bounded
        self.last = np.clip(self.last, low, high)
        return self.position


class AbsoluteRegion:
    """Map a smaller part of the camera frame to the full primary display."""

    def __init__(self, low: np.ndarray, high: np.ndarray, gain: float):
        self.center = (low + high) / 2
        self.radius = (high - low) / 2 * (1.5 / gain)
        # Fractions of each calibrated half-axis. A pointing hand usually
        # extends farther below its fingertip than above it.
        self.negative = np.array([.88, .90])
        self.positive = np.array([.88, .68])
        self.low = self.center - self.radius * self.negative
        self.high = self.center + self.radius * self.positive

    def project(self, xy: np.ndarray) -> np.ndarray:
        offset = (xy - self.center) / self.radius
        edge = np.where(offset < 0, self.negative, self.positive)
        distance = np.abs(offset)
        # Keep the central 25% linear. Ramp up gain continuously over the
        # next 15% and use constant gain for the rest of the approach.
        outer = np.maximum(0., distance - .25)
        ramp = np.minimum(.15, outer)
        extra = (outer - ramp + ramp**2 / .30) * (1 - edge) / (edge - .325)
        return .5 + .5 * np.sign(offset) * (distance + extra)
