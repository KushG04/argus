"""Experimental macOS mouse worker. Never started by replay."""
import ctypes
import subprocess
from time import monotonic_ns, sleep

from .commands import COMMANDS
from .mouse import Mouse


# NX_KEYTYPE_* from IOKit/hidsystem/ev_keymap.h
MEDIA_KEYS = {
    "volume_up": 0, "volume_down": 1,
    "brightness_up": 2, "brightness_down": 3,
    "play_pause": 16, "next_track": 17, "previous_track": 18,
}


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
        self.command_up = None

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
        self._end_switch(cancel=True)
        if self.held:
            # A manual corner stop must still allow the compensating button-up.
            self._post(self.q.kCGEventLeftMouseUp, tuple(self.api.position()))
            self.held = False

    def _key(self, key: int, flags: int, pid: int | None = None) -> None:
        q = self.q
        # Set shortcut flags directly on the key pair.
        down, up = (q.CGEventCreateKeyboardEvent(None, key, pressed) for pressed in (True, False))
        if down is None or up is None:
            raise RuntimeError("macOS could not create a key event")
        for event in (down, up):
            q.CGEventSetFlags(event, flags)
        post = q.CGEventPost if pid is None else q.CGEventPostToPid
        target = q.kCGHIDEventTap if pid is None else pid
        try:
            post(target, down)
        finally:
            post(target, up)

    def _media_key(self, key: int) -> None:
        q = self.q
        events = []
        # NX_SUBTYPE_AUX_CONTROL_BUTTONS carries the key and edge in data1.
        for edge in (0xA00, 0xB00):
            event = q.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
                q.NSSystemDefined, (0, 0), edge, 0, 0, None, 8, (key << 16) | edge, -1)
            cg = event.CGEvent() if event is not None else None
            if cg is None:
                raise RuntimeError("macOS could not create a media key event")
            events.append(cg)
        try:
            q.CGEventPost(q.kCGHIDEventTap, events[0])
        finally:
            q.CGEventPost(q.kCGHIDEventTap, events[1])

    def _end_switch(self, cancel: bool) -> None:
        if self.command_up is None:
            return
        q = self.q
        try:
            if cancel:
                self._key(53, q.kCGEventFlagMaskCommand)  # Escape before releasing Command
        finally:
            q.CGEventPost(q.kCGHIDEventTap, self.command_up)
            self.command_up = None

    def _switch(self, reverse: bool) -> None:
        q = self.q
        flags = q.kCGEventFlagMaskCommand
        try:
            if self.command_up is None:
                # Prepare the release before sending a single Command down.
                down = q.CGEventCreateKeyboardEvent(None, 55, True)
                up = q.CGEventCreateKeyboardEvent(None, 55, False)
                if down is None or up is None:
                    raise RuntimeError("macOS could not create Command events")
                q.CGEventSetFlags(down, flags)
                q.CGEventSetFlags(up, 0)
                self.command_up = up
                q.CGEventPost(q.kCGHIDEventTap, down)
            if reverse:
                flags |= q.kCGEventFlagMaskShift
            self._key(48, flags)  # Tab or Shift-Tab while Command stays down
        except BaseException:
            self._end_switch(cancel=False)
            raise

    def _launcher_pid(self, *, include_search: bool = False) -> int | None:
        # Apps on macOS 26 is a Spotlight panel. Inspect only window metadata.
        q = self.q
        windows = q.CGWindowListCopyWindowInfo(q.kCGWindowListOptionOnScreenOnly, q.kCGNullWindowID)
        for window in windows or ():
            if window.get("kCGWindowOwnerName") not in ("Spotlight", "Apps"):
                continue
            bounds = window.get("kCGWindowBounds", {})
            pid = window.get("kCGWindowOwnerPID")
            # Spotlight shrinks to a single search field when Apps closes.
            if (pid and bounds.get("Width", 0) > 250
                    and bounds.get("Height", 0) > (30 if include_search else 100)):
                return int(pid)
        return None

    def _command(self, action: str) -> str:
        if action == "app_cancel":
            self._end_switch(cancel=True)
            return action
        if self.held:
            return "command_failed"
        self.api.failSafeCheck()
        if action in MEDIA_KEYS:
            if self.command_up is not None:
                return "command_failed"
            self._media_key(MEDIA_KEYS[action])
            return action
        if action == "app_select":
            self._end_switch(cancel=False)
            return action
        if action in ("app_next", "app_previous"):
            self._switch(action == "app_previous")
            return action
        arrows = {"desktop_left": 123, "desktop_right": 124, "app_expose": 125}
        if action in arrows:
            flags = self.q.kCGEventFlagMaskControl | self.q.kCGEventFlagMaskSecondaryFn
            self._key(arrows[action], flags)
        elif action == "minimize":
            self._key(46, self.q.kCGEventFlagMaskCommand)  # Command-M
        elif action == "fullscreen":
            self._key(3, self.q.kCGEventFlagMaskControl | self.q.kCGEventFlagMaskCommand)  # Control-Command-F
        elif action == "close_launcher":
            pid = self._launcher_pid()
            if pid is None:
                return "launcher_hidden"
            # Never send Escape to the frontmost editor, dialog or browser.
            self._key(53, 0, pid)
            # On Tahoe the first Escape can leave Spotlight search behind.
            sleep(.045)
            if self._launcher_pid(include_search=True) == pid:
                self.api.failSafeCheck()
                self._key(53, 0, pid)
        else:
            if action == "open_launcher":
                if self._launcher_pid() is not None:
                    return "launcher_visible"
                args = ["/System/Applications/Apps.app"]
            elif action == "mission_control":
                args = ["/System/Applications/Mission Control.app"]
            else:
                return "command_failed"
            try:
                subprocess.run(["/usr/bin/open", *args], check=True, timeout=.15,
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
            except (OSError, subprocess.SubprocessError):
                return "command_failed"
        return action

    def emit(self, action: str, *args: int) -> None:
        if action in COMMANDS:
            result = self._command(action)
            if self.feedback:
                self.feedback(result)
        elif action == "move":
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
                mouse.reset("cancel_stale")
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
            backend.feedback = mouse.feedback = pipe.send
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
