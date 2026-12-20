"""Experimental macOS mouse worker. Never started by replay."""
import ctypes
from time import monotonic_ns

from .mouse import Mouse


class PyAutoGUI:
    def __init__(self, api, quartz, size: tuple[int, int]) -> None:
        self.api = api
        self.q = quartz
        self.size = size
        self.held = False

    def _post(self, kind: int, point: tuple[int, int]) -> None:
        event = self.q.CGEventCreateMouseEvent(None, kind, point, self.q.kCGMouseButtonLeft)
        if event is None:
            raise RuntimeError("macOS could not create a mouse event")
        self.q.CGEventPost(self.q.kCGHIDEventTap, event)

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
            # Leave room for the arrow at the bottom/right and avoid hot corners.
            point = (max(4, min(width - 12, x)), max(4, min(height - 12, y)))
            kind = self.q.kCGEventLeftMouseDragged if self.held else self.q.kCGEventMouseMoved
            self._post(kind, point)
        elif action == "down":
            self.held = True
            self.api.mouseDown()
        elif action == "up":
            self.release()
        elif action in ("left", "right", "second_click"):
            self.api.click(button="right" if action == "right" else "left")
        elif action == "scroll":
            dx, dy = args
            if dx:
                self.api.hscroll(dx)
            if dy:
                self.api.scroll(dy)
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
            if frame is None:
                mouse.stop()
                deadline = None
            elif clock() - stamp <= 150:
                deadline = stamp + 220
                mouse.active = True
                mouse.step(frame)
            else:
                break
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
