"""Paced desktop preview benchmark. Never accesses a camera or OS input."""
import argparse
import json
import resource
import time
from pathlib import Path
from threading import Event
from unittest.mock import patch

import numpy as np

from . import desktop, vision


def measure(path: Path, seconds: int = 6) -> dict:
    image = vision.cv2.imread(str(path))
    if image is None or seconds < 1:
        raise ValueError("Provide an image and positive duration")
    source = vision.cv2.resize(image, (640, 480))
    timings, preview = [], []
    start, cpu = 0., 0.
    done = Event()
    infer = vision.detect

    def capture(slot, stop, *_):
        nonlocal start, cpu
        start, cpu = time.monotonic(), time.process_time()
        for i in range(30 * (seconds + 1)):
            if stop.wait(max(0, start + i / 30 - time.monotonic())):
                return
            slot.append((vision.now(), vision.cv2.flip(source, 1)))
        stop.wait(.05)
        done.set()

    def detect(model, tracker, frame, stamp):
        entry = vision.now()
        result = infer(model, tracker, frame, stamp)
        if stamp >= start * 1000 + 1000:
            timings.append((entry - stamp, vision.now() - stamp))
        return result

    def send(state, **payload):
        if state != "preview":
            raise RuntimeError(state)
        json.dumps(payload)
        if time.monotonic() - start >= 1:
            preview.append(time.monotonic())

    def commands(queue, stop):
        done.wait(seconds + 15)
        stop.set()

    with (patch.object(vision, "capture", capture), patch.object(vision, "detect", detect),
          patch.object(desktop, "commands", commands), patch.object(desktop, "send", send),
          patch.object(desktop, "worker", None)):
        desktop.run(0, 30, False, {"kind": "one-euro"})
    duration = time.monotonic() - start
    return dict(processed=len(timings), preview_frames=len(preview),
                wait_ms=np.percentile(timings, [50, 95], axis=0)[:, 0].tolist(),
                detection_ms=np.percentile(timings, [50, 95], axis=0)[:, 1].tolist(),
                preview_interval_ms=np.percentile(np.diff(preview)*1000, [50, 95]).round(2).tolist(),
                cpu_percent=round(100*(time.process_time()-cpu)/duration, 1),
                peak_mib_mac=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024**2, 1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("reference", type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.reference)))
