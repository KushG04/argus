"""Experimental macOS mouse worker. Never started by replay."""
import ctypes
from time import monotonic_ns, sleep

from .mouse import Mouse


def safe_coordinate(value: int, extent: int) -> int:
    """Ease into the safe margin instead of discarding the outer few pixels."""
    span = min(64, (extent - 1) // 2)
    if value < span:
        return round(4 + max(0, value) * (span - 4) / span)
    remaining = extent - 1 - value
    if remaining < span:
        return extent - 12 - round(max(0, remaining) * (span - 11) / span)
    return value


class PyAutoGUI:
    def __init__(self, api, quartz, size: tuple[int, int]) -> None:
        self.api = api
        self.q = quartz
        self.size = size
        self.held = False
        self.feedback = None

    def _post(self, kind: int, point: tuple[int, int]) -> None:
        event = self.q.CGEventCreateMouseEvent(None, kind, point, self.q.kCGMouseButtonLeft)
        if event is None:
            raise RuntimeError("macOS could not create a mouse event")
        self.q.CGEventPost(self.q.kCGHIDEventTap, event)

    def _click(self, action: str) -> None:
        # Prepare both events before sending down. A click never moves the
        # pointer, and a second click carries the macOS double-click count.
        self.api.failSafeCheck()
        point = tuple(self.api.position())
        q = self.q
        if action == "right":
            button = q.kCGMouseButtonRight
            kinds = q.kCGEventRightMouseDown, q.kCGEventRightMouseUp
        else:
            button = q.kCGMouseButtonLeft
            kinds = q.kCGEventLeftMouseDown, q.kCGEventLeftMouseUp
        events = [q.CGEventCreateMouseEvent(None, kind, point, button) for kind in kinds]
        for event in events:
            if event is None:
                raise RuntimeError("macOS could not create a click event")
            q.CGEventSetIntegerValueField(event, q.kCGMouseEventClickState,
                                         2 if action == "second_click" else 1)
        try:
            q.CGEventPost(q.kCGHIDEventTap, events[0])
            if action != "right" and point[1] >= .88 * self.size[1]:
                # Give the Dock time to process the press before release.
                started = monotonic_ns()
                sleep(.035)
                # The release was prepared before the press for safety.
                # Reflect the actual hold in its Quartz timestamp as well.
                elapsed = monotonic_ns() - started
                q.CGEventSetTimestamp(events[1], q.CGEventGetTimestamp(events[0]) + elapsed)
        finally:
            q.CGEventPost(q.kCGHIDEventTap, events[1])
        if self.feedback:
            self.feedback(action)

    def release(self) -> None:
        if self.held:
            # A manual corner stop must still allow the compensating button-up.
            self._post(self.q.kCGEventLeftMouseUp, tuple(self.api.position()))
            self.held = False

    def emit(self, action: str, *args: int) -> None:
        if action == "move":
            # Check the physical pointer before posting, including during a drag.
            # Direct Quartz movement avoids PyAutoGUI's per-event catch-up sleep.
            self.api.failSafeCheck()
            x, y = args
            width, height = self.size
            # Reach the menu bar and Dock. Taper the vertical guard away
            # from the corners so lateral movement has no abrupt step.
            y = min(height - 1, max(0, y))
            guard = 1 - min(1., max(0., min(x, width - 1 - x) / 48))
            point = (safe_coordinate(x, width), round(y + guard * (safe_coordinate(y, height) - y)))
            kind = self.q.kCGEventLeftMouseDragged if self.held else self.q.kCGEventMouseMoved
            self._post(kind, point)
        elif action == "down":
            self.held = True
            self.api.mouseDown()
        elif action == "up":
            self.release()
        elif action in ("left", "right", "second_click"):
            self._click(action)
        elif action == "scroll":
            dx, dy = args
            self.api.failSafeCheck()
            event = self.q.CGEventCreateScrollWheelEvent(
                None, self.q.kCGScrollEventUnitPixel, 2, dy, dx)
            if event is None:
                raise RuntimeError("macOS could not create a scroll event")
            self.q.CGEventPost(self.q.kCGHIDEventTap, event)
        else:
            raise ValueError(action)


def supervise(pipe, stopped, mouse: Mouse, escape, clock) -> None:
    deadline = None
    try:
        while not stopped.is_set() and not escape():
            if deadline is not None and clock() > deadline:
                break
            if not pipe.poll(.015):
                continue
            stamp, frame = pipe.recv()
            if stopped.is_set():
                break
            age = clock() - stamp
            if frame is None:
                mouse.stop()
                deadline = None
            elif age > 150:
                break
            elif age > 66:
                # Never replay a delayed click or jump through a backlog.
                # Cancel any drag and require stable tracking again.
                mouse.stop()
                deadline = stamp + 220
            else:
                deadline = stamp + 220
                mouse.active = True
                mouse.step(frame)
    except EOFError:
        return
    finally:
        stopped.set()
        mouse.stop()


def check_access(accessibility: bool, monitoring: bool) -> None:
    missing = [name for name, allowed in (("Accessibility", accessibility),
                                         ("Input Monitoring", monitoring)) if not allowed]
    if missing:
        raise PermissionError("The mouse worker lacks " + " and ".join(missing)
                              + ". Quit Argus and reopen the current app after updating access.")


def background_worker() -> None:
    """Keep the spawned controller out of the Dock and app switcher."""
    from AppKit import NSApplication, NSApplicationActivationPolicyProhibited

    NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyProhibited)


def worker(pipe, stopped, relative: bool, handshake: bool = False,
           motion: dict | None = None, errors=None) -> None:
    try:
        background_worker()
        import Quartz as q
        import pyautogui as api
        ax = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        ax.AXIsProcessTrusted.restype = ctypes.c_bool
        check_access(ax.AXIsProcessTrusted(), q.CGPreflightListenEventAccess())
        api.PAUSE = 0
        size = api.size()
        if min(size) < 32:
            raise RuntimeError("No usable primary display")
        backend = PyAutoGUI(api, q, size)
        mouse = Mouse(backend, size, relative, **(motion or {}))
        mouse.cursor[:] = api.position()
        if handshake:
            pipe.send("ready")
            backend.feedback = pipe.send
        try:
            supervise(pipe, stopped, mouse,
                      lambda: q.CGEventSourceKeyState(q.kCGEventSourceStateCombinedSessionState, 53),
                      lambda: monotonic_ns() // 1_000_000)
        except api.FailSafeException:
            raise RuntimeError(
                "Corner safety stop. Move the pointer away from the corner before restarting."
            ) from None
        finally:
            backend.release()
    except Exception as exc:
        if errors is None:
            raise
        errors.send(f"{type(exc).__name__}: {str(exc)[:300]}")
    finally:
        stopped.set()
        if errors is not None:
            errors.close()
        pipe.close()
