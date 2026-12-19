"""Private, versioned JSON lines for the Tauri supervisor."""
import base64
import json
import sys
import threading
from collections import deque
from multiprocessing import get_context
from queue import SimpleQueue

from .mouse import pose
from .platform_mac import worker


def send(state: str, **data) -> None:
    print(json.dumps(dict(version=1, state=state, **data)), flush=True)


def commands(queue: SimpleQueue, stop) -> None:
    try:
        for raw in sys.stdin:
            if raw == "1 stop\n":
                break
            if raw not in ("1 pause\n", "1 activate\n"):
                break
            queue.put(raw.strip().split()[1])
    finally:
        stop.set()


def run(camera: int, fps: int, relative: bool) -> None:
    ctx = get_context("spawn")
    stop, queue = ctx.Event(), SimpleQueue()
    threading.Thread(target=commands, args=(queue, stop), daemon=True).start()
    from .vision import capture, cv2, detect, detector, draw, now, Tracker

    slot = deque(maxlen=1)
    tracker = Tracker()
    stream = threading.Thread(target=capture, args=(slot, stop, camera, fps, 640, 480), daemon=True)
    child = sender = None
    ready = False
    state = "preview"
    try:
        with detector("hand.task") as model:
            if stop.is_set():
                return
            stream.start()
            last = start = now()
            shown = count = rate = 0
            while not stop.is_set():
                if child and not child.is_alive():
                    break
                while not queue.empty():
                    cmd = queue.get()
                    if cmd == "pause":
                        state = "preview"
                        if sender:
                            sender.send((now(), None))
                    elif not child:
                        reader, sender = ctx.Pipe(duplex=True)
                        child = ctx.Process(target=worker, args=(reader, stop, relative, True))
                        child.start()
                        reader.close()
                        state = "arming"
                    else:
                        state = "active" if ready else "arming"
                if child and sender.poll():
                    if sender.recv() != "ready":
                        break
                    ready = True
                    if state == "arming":
                        state = "active"
                if now() - last > 8000:
                    send("error", error="No frames. Check Camera access and device number, then retry.")
                    return
                if not slot:
                    stop.wait(.004)
                    continue
                stamp, image = slot.pop()
                if stamp <= last or now() - stamp > 150:
                    continue
                last = stamp
                frame = detect(model, tracker, image, stamp)
                elapsed = now() - stamp
                if state == "active" and not stop.is_set():
                    sender.send((stamp, frame))
                count += 1
                if stamp - start >= 1000:
                    rate = round(count * 1000 / (stamp - start), 1)
                    count, start = 0, stamp
                if stamp - shown >= 83:
                    shown = stamp
                    draw(image, frame)
                    ok, jpg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 70])
                    if ok:
                        send(state, image=base64.b64encode(jpg).decode(), fps=rate, latency=elapsed,
                             hands=[dict(label=h.label, pose=pose(h, "")) for h in frame.hands])
    finally:
        stop.set()
        if sender:
            sender.close()
        if child and child.pid:
            child.join(2)
            if child.exitcode:
                send("error", error="Control unavailable. Check Accessibility and Input Monitoring.")
        if stream.is_alive():
            stream.join(1)


if __name__ == "__main__":
    run(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3] == "relative")
