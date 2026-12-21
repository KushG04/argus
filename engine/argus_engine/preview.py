"""Encode only the newest desktop preview, outside the recognition loop."""
import base64
from dataclasses import dataclass
from threading import Thread
from typing import Callable

import numpy as np

from .latest import Latest
from .motion import AbsoluteRegion
from .tracking import Frame


@dataclass
class Preview:
    state: str
    image: np.ndarray
    frame: Frame
    region: AbsoluteRegion | None
    click: str
    data: dict

    def encode(self) -> str:
        from .vision import cv2, draw, draw_region

        image = self.image
        if self.region is not None:
            draw_region(image, self.region)
        draw(image, self.frame)
        if self.click:
            # The dashboard crops the camera edges to fill the panel.
            width = cv2.getTextSize(self.click, 0, .65, 2)[0][0]
            x = (image.shape[1] - width) // 2
            y = image.shape[0] // 4
            cv2.rectangle(image, (x - 10, y - 25), (x + width + 10, y + 11), (24, 32, 44), -1)
            color = (110, 155, 255) if self.click.startswith("Cancelled") else (210, 240, 118)
            cv2.putText(image, self.click, (x, y), 0, .65, color, 2)
        step = self.data.get("guide", {}).get("step")
        if step in (1, 2):
            height, width = image.shape[:2]
            low, high = (0, .38) if step == 1 else (.62, 1)
            cv2.rectangle(image, (int(low*width), int(low*height)),
                          (int(high*width)-1, int(high*height)-1), (210, 240, 118), 3)
        ok, jpg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if not ok:
            raise RuntimeError("Preview encoding failed")
        return base64.b64encode(jpg).decode()


class Publisher:
    def __init__(self, send: Callable, stop) -> None:
        self.slot = Latest[Preview]()
        self.send = send
        self.stop = stop
        self.error = None
        self.thread = Thread(target=self.publish, daemon=True)
        self.thread.start()

    def publish(self) -> None:
        try:
            while not self.stop.is_set():
                item = self.slot.take(.1)
                if item is None:
                    if self.slot.closed:
                        return
                    continue
                encoded = item.encode()
                if not self.stop.is_set():
                    self.send(item.state, image=encoded, **item.data)
        except Exception as exc:
            self.error = exc
            self.stop.set()

    def close(self) -> None:
        self.slot.close()
        self.thread.join(timeout=1)
