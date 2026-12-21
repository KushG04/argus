"""Private, versioned JSON lines for the Tauri supervisor."""
import json
import sys
import threading
from collections import deque
from multiprocessing import get_context
from math import ceil
from queue import SimpleQueue

from .calibration import Calibration
from .commands import COMMANDS
from .latest import Latest
from .preview import Preview, Publisher
from .mouse import Mouse, Mock, pose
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


class ClickFeedback:
    labels = {**COMMANDS, "rock_ready": "Rock ready", "palm_ready": "Palm ready", "fist_ready": "Fist ready",
              "launcher_hidden": "Apps not visible",
              "launcher_visible": "Apps already visible", "command_failed": "Command unavailable",
              "left": "Left click", "right": "Right click", "second_click": "Double click",
              "pinch_left": "Index contact", "pinch_right": "Middle contact",
              "drag": "Dragging",
              "cancel_tracking": "Cancelled - tracking lost",
              "cancel_fist": "Cancelled - fist detected",
              "cancel_ambiguous": "Cancelled - unclear hand",
              "cancel_moved": "Cancelled - hand moved",
              "cancel_release": "Cancelled - slow release",
              "cancel_pose": "Cancelled - pose changed",
              "cancel_long": "Cancelled - held too long",
              "cancel_brief": "Cancelled - unclear tap",
              "cancel_repeat": "Cancelled - taps too close",
              "cancel_stale": "Cancelled - delayed frame"}

    def __init__(self):
        self.event = ""
        self.until = 0

    def update(self, event: str, ms: int) -> None:
        self.event = event
        self.until = ms + (1600 if event.startswith("cancel_") or event in COMMANDS else 650)

    def label(self, ms: int) -> str:
        return self.labels[self.event] if self.event and ms < self.until else ""


def run(camera: int, fps: int, relative: bool, motion: dict | None = None, calibrate: bool = False, preview_fps: int = 30) -> None:
    options = dict(motion or {})
    options.pop("neutral", None)
    log = Mock()
    preview = Mouse(log, (1440, 900), relative, **options)
    preview.active = True
    guide = Calibration(preview.hand) if calibrate else None
    timings = deque(maxlen=90)
    held_poses = {}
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
    simulated, live = ClickFeedback(), ClickFeedback()
    preview.feedback = lambda event: simulated.update(event, preview.last)
    publisher = Publisher(send, stop)
    error = None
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
                    simulated.event = live.event = ""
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
                    elif response in live.labels:
                        if state == "active":
                            live.update(response, now())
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
                    held_poses.clear()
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
                        if event[0] in simulated.labels:
                            simulated.update(event[0], stamp)
                        if event[0] != "move":
                            last_event = COMMANDS.get(event[0], " ".join(map(str, event)))
                    log.actions.clear()
                    details = {"event": last_event, "cursor": (preview.cursor / preview.limit).tolist()
                               if preview.previous is not None or preview.mode in ("left", "right") else None}
                else:
                    preview.reset()
                    last_event = ""
                    details = {}
                # A curled pinch needs the preceding point or contact, just
                # as scrolling needs the preceding finger pair.
                hands = [dict(label=h.label, pose=pose(h, held_poses.get(h.id, ""),
                                                      preview.pinch, preview.release))
                         for h in frame.hands]
                held_poses = {frame.hands[0].id: hands[0]["pose"]} if len(hands) == 1 else {}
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
                    click = (live if state == "active" else simulated).label(stamp)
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
