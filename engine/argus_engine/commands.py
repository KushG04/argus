"""One-hand system gestures. No platform imports or OS effects."""
from math import atan2, copysign, degrees, dist, hypot

from .tracking import Hand


COMMANDS = {
    "open_launcher": "Open Apps",
    "close_launcher": "Close Apps",
    "desktop_left": "Desktop left",
    "desktop_right": "Desktop right",
    "mission_control": "Mission Control",
    "app_expose": "App windows",
    "app_next": "Next app",
    "app_previous": "Previous app",
    "app_select": "Select app",
    "app_cancel": "Switch cancelled",
    "minimize": "Minimize window",
    "fullscreen": "Toggle fullscreen",
    "play_pause": "Play / pause",
    "next_track": "Next track",
    "previous_track": "Previous track",
    "volume_up": "Volume up",
    "volume_down": "Volume down",
    "brightness_up": "Brightness up",
    "brightness_down": "Brightness down",
}


class RockGesture:
    """One media action per pose, with repeatable level adjustments."""

    def __init__(self, hand, ms):
        self.anchor(hand)
        self.armed = False
        self.since = ms
        self.channel = self.pending = None
        self.next_step = ms

    def anchor(self, hand):
        self.origin = hand.center
        self.wrist = hand.points[0, :2].copy()
        self.angle = self.orientation(hand)

    @staticmethod
    def orientation(hand):
        # Image y increases downward. Clockwise in the mirror is positive.
        x, y = hand.points[9, :2] - hand.points[0, :2]
        return degrees(atan2(x, -y))

    def update(self, hand, ms):
        if self.channel == "done":
            return None
        dx, dy = hand.center - self.origin
        angle = self.orientation(hand)
        turn = (angle - self.angle + 180) % 360 - 180
        travel = hypot(dx, dy)
        if not self.armed:
            # Ignore entry motion. Measure the gesture from the ready pose.
            if travel > .035 or abs(turn) > 9:
                self.anchor(hand)
                self.since = ms
            elif ms - self.since >= 150:
                self.anchor(hand)
                self.armed = True
            return None
        if self.channel is None:
            # A wrist pivot moves the palm sideways too. A track swipe
            # translates the wrist and palm together.
            pivot = dist(hand.points[0, :2], self.wrist) < .055
            if abs(turn) >= 14 and (travel < .08 or (pivot and travel < .14)):
                channel = "brightness"
            elif abs(turn) <= 19 and abs(dx) >= .095 and abs(dx) > 1.45 * abs(dy):
                channel = "track"
            elif abs(turn) <= 13 and abs(dy) >= .075 and abs(dy) > 1.7 * abs(dx):
                channel = "volume"
            else:
                self.pending = None
                return None
        else:
            channel = self.channel

        if channel == "brightness":
            action = "brightness_up" if turn > 0 else "brightness_down"
            enough = 14 <= abs(turn) <= 90
        elif channel == "volume":
            action = "volume_up" if dy < 0 else "volume_down"
            enough = abs(dy) >= .075
        else:
            action = "next_track" if dx > 0 else "previous_track"
            enough = True
        if not enough or ms < self.next_step:
            self.pending = None
            return None
        if self.pending != action:
            self.pending = action
            return None
        self.pending = None
        self.channel = "done" if channel == "track" else channel
        self.anchor(hand)
        self.next_step = ms + 100
        return action


class SystemGestures:
    """Recognize a steady starting pose followed by one deliberate action."""

    def __init__(self):
        self.cooldown = 0
        self.rock_locked = False
        self.shaka_locked = False
        self.clear()

    def clear(self):
        self.released = None
        self.rock = None
        self.switching = False
        self.source = None
        self.armed = False
        self.transition = None
        self.target = None
        self.swipe = None

    def begin(self, shape, center, ms):
        self.clear()
        self.source = shape
        self.origin = center
        self.since = ms

    def finish(self, command, ms):
        if command in ("app_next", "app_previous"):
            self.switching = True
            self.deadline = ms + 3000
            self.next_step = ms + 65
            self.swipe = self.transition = self.target = None
            return command
        self.clear()
        self.cooldown = ms + 650
        return command

    def switch_app(self, shape, center, ms):
        # The picker owns the hand until confirmation or cancellation.
        # Opening the fist here must never also close the Apps launcher.
        if ms >= self.deadline:
            return self.finish("app_cancel", ms)
        if shape != "fist":
            self.picker_x = None
        if shape == "palm":
            if self.target is None:
                self.target = ms
            if ms - self.target >= 100:
                return self.finish("app_select", ms)
            return None
        self.target = None
        if shape != "fist":
            self.swipe = None
            if self.transition is None:
                self.transition = ms
            if ms - self.transition >= 200:
                return self.finish("app_cancel", ms)
            return None
        self.transition = None
        x = center[0]
        if self.picker_x is None or abs(x - self.last_x) > .20:
            self.picker_x = self.last_x = x
            return None

        # Require two samples past the same boundary to ignore isolated spikes.
        dx = x - self.picker_x
        previous = self.last_x - self.picker_x
        self.last_x = x
        step = .055
        if ms < self.next_step or abs(dx) < step or abs(previous) < step or dx * previous <= 0:
            return None
        # Preserve small overshoots without queuing steps after a fast movement.
        overshoot = min(.02, abs(dx) - step)
        self.picker_x = x - copysign(overshoot, dx)
        return self.finish("app_next" if dx > 0 else "app_previous", ms)

    def update(self, hand: Hand, state: str, ms: int) -> str | None:
        """Return an action once. A nonempty source owns the current frame."""
        p = hand.points
        scale = dist(p[0], p[9])
        shape = None
        if state == "palm" and dist(p[8], p[20]) >= .45 * scale:
            shape = "palm"
        elif state == "fist" and max(dist(p[i], p[0]) for i in (8, 12, 16, 20)) < 1.45 * scale:
            shape = "fist"
        if self.switching:
            if state == "unknown":
                return self.finish("app_cancel", ms)
            return self.switch_app(shape, hand.center, ms)
        # Count from the first visible frame, including entry motion.
        if state == "shaka":
            if self.source != "shaka":
                self.begin("shaka", hand.center, ms)
            if not self.shaka_locked and ms - self.since >= 350:
                self.shaka_locked = True
                self.rock_locked = False
                return "play_pause"
            return None
        if self.source == "shaka":
            self.clear()
        if state == "unknown" or ms < self.cooldown:
            self.clear()
            return None

        if state == "rock":
            self.released = None
            if self.source != "rock":
                self.begin("rock", hand.center, ms)
                if not self.rock_locked:
                    self.rock = RockGesture(hand, ms)
            if self.rock is None:
                return None
            action = self.rock.update(hand, ms)
            self.armed = self.rock.armed
            if action:
                self.rock_locked = True
            return action
        if self.source == "rock":
            self.clear()

        # A visible change of pose can rearm rock without leaving the frame.
        if self.rock_locked:
            if self.released is None:
                self.released = ms
            elif ms - self.released >= 150:
                self.rock_locked = False

        center = hand.center
        if self.source is None:
            if shape:
                self.begin(shape, center, ms)
            return None

        dx, dy = center - self.origin
        travel = hypot(dx, dy)
        if not self.armed:
            if shape != self.source or travel > .045:
                self.begin(shape, center, ms)
            elif ms - self.since >= 200:
                self.armed = True
                self.origin = center
            return None

        if self.transition is None and (shape != self.source or travel > .045):
            self.transition = ms
        if self.transition is None:
            return None
        elapsed = ms - self.transition
        if elapsed > 650:
            self.begin(shape, center, ms)
            return None
        if shape is None:
            # Ignore brief intermediate finger positions without forwarding
            # them as pinches or scrolling. Never accept an unclear endpoint.
            self.target = self.swipe = None
            if elapsed > 180:
                self.clear()
            return None
        if shape != self.source:
            self.swipe = None
            if travel > .12:
                self.begin(shape, center, ms)
            elif self.target is None:
                self.target = ms
            elif ms - self.target >= 100:
                return self.finish("open_launcher" if shape == "fist" else "close_launcher", ms)
            return None

        self.target = None
        if travel < .035:
            self.origin = center
            self.transition = self.swipe = None
        else:
            direction = None
            if abs(dx) >= .15 and abs(dx) > 1.7 * abs(dy):
                if self.source == "fist":
                    direction = "app_next" if dx > 0 else "app_previous"
                else:
                    direction = "desktop_left" if dx > 0 else "desktop_right"
            elif abs(dy) >= .15 and abs(dy) > 1.7 * abs(dx):
                if self.source == "fist":
                    direction = "minimize" if dy > 0 else "fullscreen"
                else:
                    direction = "app_expose" if dy > 0 else "mission_control"
            if direction and direction == self.swipe and elapsed >= 65:
                if direction in ("app_next", "app_previous"):
                    self.picker_x = self.last_x = center[0]
                return self.finish(direction, ms)
            self.swipe = direction
        return None
