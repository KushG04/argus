import json
import math
from dataclasses import dataclass
from itertools import count, permutations
from typing import Iterator, TextIO

import numpy as np


@dataclass
class Hand:
    id: int
    label: str
    points: np.ndarray
    score: float | None = None

    def __post_init__(self) -> None:
        if (type(self.id) is not int or self.id < 0 or self.label not in ("Left", "Right", "Unknown")
                or self.points.shape != (21, 3) or not np.isfinite(self.points).all()
                or np.abs(self.points).max() > 10
                or self.score is not None and not 0 <= self.score <= 1):
            raise ValueError("Invalid hand")

    @property
    def center(self) -> np.ndarray:
        return self.points[[0, 5, 9, 13, 17], :2].mean(axis=0)

    @property
    def bounds(self) -> tuple:
        xy = self.points[:, :2]
        return (*xy.min(axis=0), *xy.max(axis=0))


@dataclass
class Frame:
    ms: int
    hands: list[Hand]

    def __post_init__(self) -> None:
        if (type(self.ms) is not int or self.ms < 0 or len(self.hands) > 2
                or len({h.id for h in self.hands}) != len(self.hands)):
            raise ValueError("Invalid frame")

    def encode(self) -> str:
        return json.dumps(dict(ms=self.ms, hands=[
            dict(vars(h), points=h.points.tolist()) for h in self.hands])) + "\n"


def replay(source: TextIO) -> Iterator[Frame]:
    last = -1
    for line in source:
        data = json.loads(line)
        hands = [Hand(**dict(h, points=np.asarray(h["points"], dtype=float))) for h in data["hands"]]
        frame = Frame(data["ms"], hands)
        if frame.ms <= last:
            raise ValueError("Non-increasing timestamp")
        last = frame.ms
        yield frame


class Tracker:
    def __init__(self) -> None:
        self.ids = count()
        self.history: dict[int, tuple[int, Hand, np.ndarray]] = {}

    def update(self, ms: int, hands: list[Hand]) -> Frame:
        self.history = {i: v for i, v in self.history.items() if ms - v[0] < 300}

        def cost(hand: Hand, key: int | None) -> float:
            if key is None:
                return .24
            t, old, velocity = self.history[key]
            predicted = old.center + velocity * min(ms - t, 100)
            return math.dist(hand.center, predicted) + .055 * (hand.label != old.label)

        choices = permutations([*self.history, None, None], len(hands))
        match = min(choices, key=lambda keys: sum(map(cost, hands, keys)))
        for hand, key in zip(hands, match):
            velocity = np.zeros(2)
            if key is None:
                key = next(self.ids)
            else:
                t, old, speed = self.history[key]
                delta = (hand.center - old.center) / (ms - t)
                velocity = .4 * speed + .6 * delta if speed.any() else delta
            hand.id = key
            self.history[key] = ms, hand, velocity
        return Frame(ms, hands)
