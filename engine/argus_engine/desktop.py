"""Private, versioned JSON lines for the Tauri supervisor."""
import json
import sys
import threading
from collections import deque
from multiprocessing import get_context
from math import ceil
from queue import SimpleQueue

from .calibration import Calibration
from .latest import Latest
from .preview import Preview, Publisher
from .mouse import Mouse, Mock, SCROLL_TIPS, pose
from .platform_mac import worker


def send(state: str, **data) -> None:
    print(json.dumps(dict(version=1, state=state, **data)), flush=True)


def commands(queue: SimpleQueue, stop) -> None:
    try:
        for raw in sys.stdin:
            if raw == "1 stop\n":
                break
            if raw not in ("1 pause\n", "1 activate\n", "1 background\n", "1 foreground\n"):
                break
            queue.put(raw.strip().split()[1])
    finally:
        stop.set()


def run(camera: int, fps: int, relative: bool, motion: dict | None = None, calibrate: bool = False, preview_fps: int = 30) -> None:
    options = dict(motion or {})
    options.pop("neutral", None)
    log = Mock()
    preview = Mouse(log, (1440, 900), relative, **options)
    preview.active = True
    guide = Calibration(preview.hand) if calibrate else None
    timings = deque(maxlen=90)
    scroll_labels = {}
    details = {}
    last_event = ""
    ctx = get_context("spawn")
    stop, queue = ctx.Event(), SimpleQueue()
    threading.Thread(target=commands, args=(queue, stop), daemon=True).start()
    from .vision import capture, detect, detector, now, Tracker

    slot = Latest()
    tracker = Tracker()
    stream = threading.Thread(target=capture, args=(slot, stop, camera, fps, 640, 480), daemon=True)
    child = sender = failures = None
    ready = False
    click_until = 0
    click_labels = {"left": "Left click", "right": "Right click", "second_click": "Double click"}
    publisher = Publisher(send, stop)
    error = None
    click_label = ""
    state = "calibrating" if guide else "preview"
    try:
        with detector("hand.task") as model:
            if stop.is_set():
                return
            stream.start()
            last = start = now()
            next_preview = count = rate = 0
            published_state = None
            interval = 1000 / min(30, max(1, preview_fps))
            while not stop.is_set():
                if child and not child.is_alive():
                    break
                while not queue.empty():
                    cmd = queue.get()
                    if cmd in ("background", "foreground"):
                        interval = 500 if cmd == "background" else 1000 / 30
                        next_preview = 0
                        continue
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
                    error = "No frames. Check Camera access and device number, then retry."
                    break
                latest = slot.take(.010)
                if latest is None or stop.is_set():
                    continue
                stamp, image = latest
                if stamp <= last or now() - stamp > 150:
                    continue
                if stamp - last > 180:
                    scroll_labels.clear()
                last = stamp
                frame = detect(model, tracker, image, stamp)
                elapsed = now() - stamp
                timings.append(elapsed)
                if state == "active" and not stop.is_set():
                    # A command arriving during inference may be a pause.
                    # Cancel the frame, including any held input, in that case.
                    sender.send((stamp, frame if queue.empty() else None))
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
                # Track the same relaxed hold thresholds between dashboard
                # refreshes, including when control runs in another process.
                hands = [dict(label=h.label, pose=pose(h, scroll_labels.get(h.id, ""),
                                                      preview.pinch, preview.release))
                         for h in frame.hands]
                scroll_labels = {h.id: info["pose"] for h, info in zip(frame.hands, hands)
                                 if len(hands) == 1 and info["pose"] in SCROLL_TIPS}
                count += 1
                if stamp - start >= 1000:
                    rate = round(count * 1000 / (stamp - start), 1)
                    count, start = 0, stamp
                # Accumulate deadlines, not rounded frame intervals. A late
                # frame must not force every other 30 Hz frame to be skipped.
                if state != published_state or stamp >= next_preview - 4:
                    if state != published_state or stamp > next_preview + interval:
                        next_preview = stamp
                    next_preview += interval
                    published_state = state
                    data = dict(details, fps=rate, latency=elapsed, stamp=stamp,
                                p95=sorted(timings)[ceil(.95 * len(timings)) - 1],
                                hands=hands)
                    region = None if guide or relative else preview.region
                    click = click_label if state == "active" and stamp < click_until else ""
                    publisher.slot.append(Preview(state, image, frame, region, click, data))
    finally:
        stop.set()
        slot.close()
        publisher.close()
        if error:
            send("error", error=error)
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
        if publisher.error:
            raise publisher.error


if __name__ == "__main__":
    run(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3] == "relative",
        json.loads(sys.argv[4]) if len(sys.argv) > 4 else None,
        len(sys.argv) > 5 and sys.argv[5] == "calibrate",
        int(sys.argv[6]) if len(sys.argv) > 6 else 12)
