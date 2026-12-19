"""Experimental macOS mouse worker. Never started by replay."""
import ctypes
from time import monotonic_ns

from .mouse import Mouse


class PyAutoGUI:
    def __init__(self, api) -> None:
        self.api = api
        self.held = False

    def release(self) -> None:
        if self.held:
            # A failsafe corner must not block the compensating button-up.
            saved = self.api.FAILSAFE
            try:
                self.api.FAILSAFE = False
                self.api.mouseUp()
                self.held = False
            finally:
                self.api.FAILSAFE = saved

    def emit(self, action: str, *args: int) -> None:
        if action == "move":
            if self.held:
                self.api.dragTo(*args, mouseDownUp=False)
            else:
                self.api.moveTo(*args)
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


def worker(pipe, stopped, relative: bool, handshake: bool = False) -> None:
    try:
        import Quartz as q
        import pyautogui as api
        ax = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        ax.AXIsProcessTrusted.restype = ctypes.c_bool
        if not ax.AXIsProcessTrusted() or not q.CGPreflightListenEventAccess():
            raise SystemExit("Mouse mode requires Accessibility and Input Monitoring")
        api.PAUSE = 0
        backend = PyAutoGUI(api)
        mouse = Mouse(backend, api.size(), relative)
        mouse.cursor[:] = api.position()
        if handshake:
            pipe.send("ready")
        try:
            supervise(pipe, stopped, mouse,
                      lambda: q.CGEventSourceKeyState(q.kCGEventSourceStateCombinedSessionState, 53),
                      lambda: monotonic_ns() // 1_000_000)
        finally:
            backend.release()
    finally:
        stopped.set()
        pipe.close()
