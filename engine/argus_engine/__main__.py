import argparse
from collections import deque
from contextlib import ExitStack
from threading import Thread
from multiprocessing import get_context
from pathlib import Path

from .mouse import Mouse
from .tracking import replay


class Console:
    def emit(self, action: str, *args: int) -> None:
        print(action, *args)


def main() -> None:
    parser = argparse.ArgumentParser(description="Argus local dry run")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--camera", type=int)
    source.add_argument("--replay", type=Path)
    parser.add_argument("--record", type=Path)
    parser.add_argument("--control", action="store_true", help="Experimental real input, Escape stops")
    parser.add_argument("--relative", action="store_true")
    parser.add_argument("--fps", type=int, choices=[15, 30, 60], default=30)
    parser.add_argument("--preview-fps", type=int, choices=range(1, 61), metavar="1-60", default=15)
    parser.add_argument("--resolution", type=int, nargs=2, default=(640, 480))
    args = parser.parse_args()
    mouse = Mouse(Console(), (1440, 900), args.relative)
    if args.replay:
        if args.record or args.control:
            parser.error("Recording and control require a camera")
        mouse.active = True
        with args.replay.open() as stream:
            try:
                for frame in replay(stream):
                    mouse.step(frame)
            finally:
                mouse.stop()
        return

    from .vision import Tracker, capture, cv2, detect, detector, draw, now
    ctx = get_context("spawn")
    tracker, stop, slot = Tracker(), ctx.Event(), deque(maxlen=1)
    worker = Thread(target=capture, args=(slot, stop, args.camera, args.fps, *args.resolution), daemon=True)
    with ExitStack() as stack:
        model = stack.enter_context(detector("hand.task"))
        output = stack.enter_context(args.record.open("x")) if args.record else None
        if args.control:
            from .platform_mac import worker as dispatch
            reader, sender = ctx.Pipe(duplex=False)
            child = ctx.Process(target=dispatch, args=(reader, stop, args.relative))
            child.start()
            reader.close()
            stack.callback(child.join, 3)
            stack.callback(sender.close)
            stack.callback(stop.set)
        worker.start()
        origin = last = now()
        shown = 0
        try:
            while not stop.is_set() and (not args.control or child.is_alive()):
                key = cv2.waitKey(1)
                if key in (27, ord("q")):
                    break
                if key == 32:
                    if mouse.active:
                        mouse.stop()
                        if args.control:
                            sender.send((now(), None))
                    else:
                        mouse.active = True
                if now() - last > 180:
                    mouse.reset()
                if now() - last > 5000:
                    raise SystemExit("Camera unavailable. Check device index and Camera permission.")
                if not slot:
                    stop.wait(.004)
                    continue
                stamp, image = slot.pop()
                if stamp <= last or now() - stamp > 180:
                    continue
                last = stamp
                frame = detect(model, tracker, image, stamp - origin)
                if output:
                    output.write(frame.encode())
                if now() - stamp <= 180:
                    if args.control:
                        if mouse.active:
                            sender.send((stamp, frame))
                    else:
                        mouse.step(frame)
                else:
                    mouse.reset()
                if stamp - shown >= 1000 / args.preview_fps:
                    shown = stamp
                    draw(image, frame)
                    status = ("LIVE" if args.control else "DRY RUN") if mouse.active else "PAUSED"
                    cv2.putText(image, f"{status}  Space toggle  Esc quit", (10, 25), 0, .6, (255,255,255), 2)
                    cv2.imshow("Argus", image)
                    if cv2.getWindowProperty("Argus", cv2.WND_PROP_VISIBLE) < 1:
                        break
        finally:
            stop.set()
            mouse.stop()
            worker.join(timeout=2)
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
