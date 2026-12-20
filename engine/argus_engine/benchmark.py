"""Compare identical trajectories. Optional JSONL replay has no ground truth."""
import argparse
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from .motion import FILTERS, Filter
from .tracking import replay


def phase_lag(fps: int) -> float:
    """Milliseconds of phase lag for a noisy one-hertz horizontal sweep."""
    t = np.arange(4 * fps) / fps
    target = .5 + .22 * np.sin(2 * np.pi * t)
    samples = target + np.random.default_rng(42).normal(0, .003, len(t))
    filt = Filter("one-euro", .4, 5)
    x = np.array([filt.update(np.array([p, .5]), round(ts * 1000))[0]
                  for ts, p in zip(t, samples)])
    phase = np.angle(1j * np.sum((x - .5) * np.exp(-2j * np.pi * t)))
    return -phase * 1000 / (2 * np.pi)


def benchmark(path: Path | None = None) -> None:
    if path:
        with path.open() as stream:
            frames = [(f.ms, f.hands[0]) for f in replay(stream) if len(f.hands) == 1]
        times = np.array([t for t, _ in frames])
        points = np.array([h.points[8, :2] for _, h in frames])
        identities = [h.id for _, h in frames]
    else:
        times = np.arange(180) * 1000 // 30
        target = np.full((180, 2), .25)
        target[90:, 0] = .75
        points = target + np.random.default_rng(42).normal(0, .006, target.shape)
        identities = [0] * len(times)
    if len(times) < 3:
        raise ValueError("Need three or more single-hand frames")
    for kind in FILTERS:
        costs = []
        for _ in range(11):
            filt = Filter(kind, .4)
            out = []
            for i, xy in enumerate(points):
                if i and identities[i] != identities[i-1]:
                    filt.ms = None
                start = perf_counter_ns()
                out.append(filt.update(xy, int(times[i])))
                costs.append(perf_counter_ns() - start)
        result = np.array(out)
        change = np.linalg.norm(np.diff(result, n=2, axis=0), axis=1).mean()
        print(f"{kind:9} median={np.median(costs)/1000:.2f}us roughness={change:.5f}", end="")
        if not path:
            x = result[90:, 0]
            delay = times[90 + np.argmax(x >= .70)] - times[90]
            acquired = np.flatnonzero(np.convolve((abs(x - .75) < .02).astype(int),
                                                  np.ones(3), mode="valid") == 3)
            jitter = result[15:90, 0].std()
            rmse = np.sqrt(np.mean((result - target)**2))
            print(f" jitter={jitter:.5f} rmse={rmse:.5f} t90={delay}ms"
                  f" overshoot={max(0, x.max()-.75):.5f} acquired={times[90+acquired[0]]-times[90]}ms", end="")
        print()
    if not path:
        for fps in (15, 30, 60):
            print(f"One Euro {fps} FPS sweep lag: {phase_lag(fps):.1f} ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", type=Path)
    benchmark(parser.parse_args().path)
