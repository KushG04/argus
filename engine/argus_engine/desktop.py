"""Private, versioned JSON lines for the Tauri supervisor."""
import base64
import json
import sys
import threading
from collections import deque
from multiprocessing import get_context
from math import ceil
from queue import SimpleQueue

from .calibration import Calibration
from .mouse import Mouse, Mock, pose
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


def run(camera: int, fps: int, relative: bool, motion: dict | None = None, calibrate: bool = False) -> None:
    options = dict(motion or {})
    options.pop("neutral", None)
    log = Mock()
    preview = Mouse(log, (1440, 900), relative, **options)
    preview.active = True
    guide = Calibration(preview.hand) if calibrate else None
    timings = deque(maxlen=90)
    details = {}
    last_event = ""
    ctx = get_context("spawn")
    stop, queue = ctx.Event(), SimpleQueue()
    threading.Thread(target=commands, args=(queue, stop), daemon=True).start()
    from .vision import capture, cv2, detect, detector, draw, draw_region, now, Tracker

    slot = deque(maxlen=1)
    tracker = Tracker()
    stream = threading.Thread(target=capture, args=(slot, stop, camera, fps, 640, 480), daemon=True)
    child = sender = failures = None
    ready = False
    click_until = 0
    click_labels = {"left": "Left click", "right": "Right click", "second_click": "Double click"}
    state = "calibrating" if guide else "preview"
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
                    if guide:
                        continue
                    if cmd == "pause":
                        state = "preview"
                        if sender:
                            sender.send((now(), None))
                    elif not child:
                        reader, sender = ctx.Pipe(duplex=True)
                        failures, report = ctx.Pipe(duplex=False)
                        child = ctx.Process(target=worker, args=(reader, stop, relative, True, options, report))
                        child.start()
                        reader.close()
                        report.close()
                        state = "arming"
                    else:
                        state = "active" if ready else "arming"
                if child and sender.poll():
                    try:
                        response = sender.recv()
                    except EOFError:
                        break
                    if response == "ready":
                        ready = True
                        if state == "arming":
                            state = "active"
                    elif response in click_labels:
                        click_until = now() + 600
                        click_label = click_labels[response]
                    else:
                        break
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
                timings.append(elapsed)
                if state == "active" and not stop.is_set():
                    sender.send((stamp, frame))
                if guide:
                    details = {"guide": guide.observe(frame)}
                elif state == "preview":
                    preview.step(frame)
                    for event in log.actions:
                        if event[0] != "move":
                            last_event = " ".join(map(str, event))
                    log.actions.clear()
                    details = {"event": last_event, "cursor": (preview.cursor / preview.limit).tolist()
                               if preview.previous is not None else None}
                else:
                    preview.reset()
                    last_event = ""
                    details = {}
                count += 1
                if stamp - start >= 1000:
                    rate = round(count * 1000 / (stamp - start), 1)
                    count, start = 0, stamp
                if stamp - shown >= 83:
                    shown = stamp
                    if not guide and not relative:
                        draw_region(image, preview.region)
                    draw(image, frame)
                    if state == "active" and stamp < click_until:
                        cv2.rectangle(image, (10, 48), (185, 84), (24, 32, 44), -1)
                        cv2.putText(image, click_label, (20, 73), 0, .65, (210, 240, 118), 2)
                    if guide and len(guide.values) in (1, 2):
                        height, width = image.shape[:2]
                        low, high = (0, .38) if len(guide.values) == 1 else (.62, 1)
                        cv2.rectangle(image, (int(low*width), int(low*height)),
                                      (int(high*width)-1, int(high*height)-1), (210, 240, 118), 3)
                    ok, jpg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 70])
                    if ok:
                        send(state, **details, image=base64.b64encode(jpg).decode(), fps=rate, latency=elapsed,
                             p95=sorted(timings)[ceil(.95 * len(timings)) - 1],
                             hands=[dict(label=h.label, pose=pose(h, "", preview.pinch, preview.release)) for h in frame.hands])
    finally:
        stop.set()
        if sender:
            sender.close()
        if child and child.pid:
            child.join(2)
            try:
                failure = failures.recv() if failures.poll() else None
            except EOFError:
                failure = None
            finally:
                failures.close()
            if failure:
                send("error", error=f"Mouse control stopped. {failure}")
            elif child.exitcode:
                send("error", error=f"Mouse worker exited with code {child.exitcode}.")
        if stream.is_alive():
            stream.join(1)


if __name__ == "__main__":
    run(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3] == "relative",
        json.loads(sys.argv[4]) if len(sys.argv) > 4 else None,
        len(sys.argv) > 5 and sys.argv[5] == "calibrate")
