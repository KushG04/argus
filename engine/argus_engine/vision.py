from collections import deque
from threading import Event
from time import monotonic_ns

import cv2
import mediapipe as mp
import numpy as np

from .latest import Latest
from .motion import AbsoluteRegion
from .tracking import Frame, Hand, Tracker


def now() -> int:
    return monotonic_ns() // 1_000_000


def detector(path: str):
    vision = mp.tasks.vision
    return vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=path),
        running_mode=vision.RunningMode.VIDEO, num_hands=2))


def detect(model, tracker: Tracker, image: np.ndarray, ms: int) -> Frame:
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    result = model.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ms)
    # Capture mirrors pixels before inference. Restore anatomical labels once,
    # leaving coordinates in preview space for drawing and cursor control.
    anatomical = {"Left": "Right", "Right": "Left"}
    hands = [
        Hand(0, anatomical.get(label[0].category_name, "Unknown"),
             np.array([[p.x, p.y, p.z] for p in points]), label[0].score)
        for points, label in zip(result.hand_landmarks, result.handedness)
    ]
    return tracker.update(ms, hands)


def draw_region(image: np.ndarray, region: AbsoluteRegion) -> None:
    """Mark the usable fingertip area on the mirrored preview only."""
    size = np.array(image.shape[1::-1]) - 1
    low = np.rint(region.low * size).astype(int)
    high = np.rint(region.high * size).astype(int)
    for x, dx in ((low[0], 12), (high[0], -12)):
        for y, dy in ((low[1], 12), (high[1], -12)):
            corner = np.array([(x + dx, y), (x, y), (x, y + dy)], dtype=np.int32)
            cv2.polylines(image, [corner], False, (32, 35, 40), 4, cv2.LINE_AA)
            cv2.polylines(image, [corner], False, (210, 240, 118), 2, cv2.LINE_AA)


def draw(image: np.ndarray, frame: Frame) -> None:
    for hand in frame.hands:
        xy = (hand.points[:, :2] * image.shape[1::-1]).astype(np.int32)
        for start in (1, 5, 9, 13, 17):
            cv2.polylines(image, [xy[[0, *range(start, start+4)]]], False, (220, 195, 50), 2)
        for p in xy:
            cv2.circle(image, p, 4, (80, 245, 230), -1)
        cv2.putText(image, f"{hand.label} #{hand.id}", xy[0], 0, .6, (255, 255, 255), 2)


def capture(slot: deque | Latest, stop: Event, camera: int, fps: int, width: int, height: int) -> None:
    while not stop.is_set():
        cap = cv2.VideoCapture(camera)
        try:
            for prop, value in [(cv2.CAP_PROP_FRAME_WIDTH, width),
                                (cv2.CAP_PROP_FRAME_HEIGHT, height), (cv2.CAP_PROP_FPS, fps)]:
                cap.set(prop, value)
            while cap.isOpened() and not stop.is_set():
                ok, image = cap.read()
                if not ok:
                    break
                slot.append((now(), cv2.flip(image, 1)))
        finally:
            cap.release()
        slot.clear()
        stop.wait(1)
