# Architecture

Argus runs locally on macOS. The desktop app controls the session, a Python engine turns camera frames into tracked hands, and a separate worker sends input to macOS only after activation.

## Tech Stack

![React and Tauri supervise a local Python engine. OpenCV, MediaPipe and NumPy feed either a simulated controller or the live macOS input worker.](architecture.svg)

| Component | Tools | Responsibility |
|---|---|---|
| [Dashboard](../desktop/main.tsx) | React, TypeScript, Vite | Show the latest preview, action labels, settings and calibration prompts. |
| [Desktop Supervisor](../desktop/src-tauri/src/main.rs) | Rust, Tauri 2 | Manage the window, tray, shortcuts, permissions and Python process. |
| [Vision](../engine/argus_engine/vision.py) | Python 3.12, OpenCV, MediaPipe | Mirror camera images and detect hand landmarks. |
| [Tracking](../engine/argus_engine/tracking.py) | NumPy, Python | Associate detections across frames and assign hand IDs. |
| [Gesture Recognition](../engine/argus_engine/mouse.py) | Python, NumPy | Interpret poses and motion, then emit named actions. |
| [Live Input](../engine/argus_engine/platform_mac.py) | Quartz, AppKit, PyAutoGUI | Check access and dispatch mouse, keyboard and media events. |

## Session Lifecycle

1. **Launch.** Tauri loads `tracking.json` from the app configuration directory and validates the three [Motion Profiles](../desktop/src-tauri/src/profiles.rs). Opening the dashboard leaves the camera off.
2. **Start Camera.** Rust launches `engine/.venv/bin/python -u -m argus_engine.desktop` from the engine directory with the selected camera, frame rate, cursor mode and profile. The development build resolves this directory from the checkout path at compile time.
3. **Preview Or Calibrate.** Preview runs the gesture rules against a simulated 1440 × 900 display. Calibration collects samples without starting the input worker.
4. **Enable Control.** The supervisor checks shortcut registration and [macOS Permissions](../desktop/src-tauri/src/permissions.rs). The worker checks Accessibility and Input Monitoring before acknowledging readiness. Using the global control shortcut from idle requests activation on the first preview frame.
5. **Pause Or Stop.** Pause releases held input and returns to preview. Stop invalidates pending activation and shuts down the engine. Rust waits up to two seconds before forcing termination. Closing the window hides the dashboard and leaves the session running.

### Menu Bar Lifecycle

The dashboard starts hidden until Tauri installs the tray and registers shortcuts. Existing profiles default to `menuBarOnly: false`. When enabled with both shortcuts registered, the app launches under the macOS accessory activation policy with no engine process. Closing the dashboard returns to accessory mode. Opening it restores the regular activation policy and focuses the window. Neither operation activates tracking.

The global toggle requests a full stop during live control when the dashboard is closed in menu bar mode. In the foreground it pauses control and keeps the preview. The emergency shortcut always requests a stop. The menu bar preference may change during a session, while camera and profile changes still require stopping the camera.

### Login Items

The [Login Module](../desktop/src-tauri/src/login.rs) calls Apple's [SMAppService](https://developer.apple.com/documentation/servicemanagement/smappservice/mainapp) through a small [Objective-C Bridge](../desktop/src-tauri/src/login.m) on macOS 13 and later. The General settings switch registers or unregisters the main app only on an explicit change. Startup and window focus read the system status so external changes appear in Settings. No separate login helper or launch agent is installed.

An enabled or pending login item selects menu bar mode without overwriting the stored preference. A pending item needs approval before macOS can start it. Neither registration nor login requests camera or mouse permissions.

### Process Communication

| Connection | Data And Direction |
|---|---|
| React ↔ Rust | A Tauri channel signals a fresh snapshot. Rust keeps one notification outstanding until React reads it. The dashboard also checks for idle changes every 500 ms. |
| Rust → Python | Standard input carries versioned lines such as `1 activate`, `1 pause`, `1 background`, `1 foreground` and `1 stop`. EOF ends the session. |
| Python → Rust | Standard output carries JSON lines with session state, errors, JPEG previews, poses, processing FPS and capture-to-detection latency. |
| Python ↔ input worker | A private duplex pipe carries timestamped hand frames and pause signals to the worker. Readiness and action feedback travel back. A separate pipe reports failures. |

The multiprocessing pipes carry trusted, serialized Python objects. Keep them private to the local processes. The desktop protocol requires no network listener.

## From Camera To Action

1. **Capture.** OpenCV mirrors each image. A [Single-Frame Buffer](../engine/argus_engine/latest.py) replaces any pending image with the newest one. Capture timestamps use monotonic milliseconds.
2. **Detect.** MediaPipe Hand Landmarker runs in VIDEO mode for up to two hands. Each detection contains 21 normalized XYZ landmarks with depth relative to the wrist. Argus corrects the handedness label once and keeps the coordinates aligned with the mirrored preview. The label score measures handedness only.
3. **Track.** The tracker matches hands by predicted palm displacement with a small penalty for changes in handedness. IDs expire after 300 ms. Occlusion can interrupt identity tracking.
4. **Recognize.** The mouse controller handles pointing, pinches and scrolling. The [System Gesture Recognizer](../engine/argus_engine/commands.py) handles deliberate poses, transitions and swipes. Both use frame timestamps. Preview and live control use the same rules with separate state.
5. **Dispatch And Display.** During live control, the engine sends hand data to the worker before scheduling preview work. The [Preview Publisher](../engine/argus_engine/preview.py) draws overlays, encodes JPEGs and publishes the latest pending preview at up to 30 FPS when visible or 2 FPS when hidden. Tracking continues independently.

The [Desktop Engine](../engine/argus_engine/desktop.py) distinguishes a detected pose, a ready gesture and a completed action. A live click label confirms that the worker posted both events. Only the receiving app can confirm the effect.

### Input Safety

| Condition | Response |
|---|---|
| Missing hand, second hand, wrong control hand, changed ID or tracking gap over 180 ms | Reset the interaction and release held input. |
| Frame age above 66 ms through 150 ms | Cancel the current interaction and discard the stale frame. |
| Frame age over 150 ms or a missed 220 ms watchdog deadline during control | Stop the worker. |
| Escape, pipe closure or worker exception | Run cleanup, including release of a held mouse button or Command key. |

The worker polls Escape independently of camera inference. The corner fail-safe stays enabled. Forced termination can bypass cleanup.

## Motion And Calibration

[Calibration](../engine/argus_engine/calibration.py) records a neutral hand position and two comfortable corners. [Motion Filters](../engine/argus_engine/motion.py) map the fingertip to an absolute region or use relative displacement. Desktop profiles default to One Euro and also support raw, EMA and Kalman filtering. The CLI uses EMA with a weight of 0.4. See [Benchmarks](benchmarks.md) for measurements.

Pinch gaps use the distance from the wrist to the middle finger base as one palm length. Entry and release default to 0.27 and 0.43 palm lengths. Calibration uses the same depth weighting as recognition. It takes the minimum gap from each of three taps, adds 0.10 to their median and clamps the entry threshold to 0.16–0.35. An open-hand sample determines release.

## Pointer Gestures

### Taps And Target Lock

Pinch gaps are measured in palm lengths with reduced weight on estimated depth. A short tap (12 to under 65 ms of observed contact) requires a preceding pointing sample within 80 ms, a gap decrease of at least 0.15 palm lengths, contact within 75% of the configured pinch threshold and clear separation on release. The ordinary 65–550 ms path remains available. Both paths require a return to pointing within 260 ms of opening and enforce a 120 ms interval between clicks.

A curled index or middle finger can qualify if its middle joint remains extended and its tip stays separated from the other folded fingertips. When both extended fingertips are near the thumb, a clearly closer, strong contact can resolve the intended button. Close ties and competing strong contacts cancel the gesture. If the thumb separates before the selected finger straightens, the engine waits for a return to pointing. After an established index pinch, a deeper curl with clear contact can last through the 550 ms click window. Weaker contact has up to 220 ms from the last clear contact. The thumb must stay closest to the index and the fingertip must remain distinguishable from the folded group. A curl cannot initiate a click or drag. A sustained fist, ambiguous contact or tracking loss cancels input.

During approach, the engine looks for a closing thumb and a recent pointer path within nine screen points of the last position. It examines up to 125 ms of history. It holds that position for up to 220 ms while the gap continues shrinking. Reopening, translating the hand, moving the fingertip too far or stalling for over 85 ms ends the hold. This uses only landmarks and pointer history. After a locked pinch makes contact, a large palm displacement cancels a click on release while still allowing a drag. Contact keeps it stationary until release or a deliberate drag. Contact and cancellation notices come from gesture recognition. Successful live click feedback comes from the macOS controller after posting both events.

### Dragging

Drag initiation uses the average position of the wrist and four finger bases. With the index pinch still closed for at least 350 ms, two consecutive samples at most 100 ms apart must show displacement in a consistent direction from the initial palm position. The threshold is 18% of the initial palm length with a floor of 0.025 in normalized image coordinates. Once dragging, the cursor follows the existing fingertip mapping. Release, ambiguity and tracking loss still end the drag.

### Scrolling

Scrolling tracks the midpoint of the selected finger pair. Two rapid steps in the same direction can start a glide that decays with elapsed time for up to 550 ms. A pause of 150–1000 ms after a substantial stroke allows a silent return toward its origin. Losing the scroll pose clears momentum and the scroll anchor. Switching to pointer control requires 95 ms of continuous pointing. See the [Scrolling](../README.md#scrolling).

## System Gestures

Palm and fist commands require one tracked hand outside active clicks, drags and scrolls. The recognizer waits for 200 ms of stable open palm or fist before accepting a transition. A shape change must stay near its origin and settle for 100 ms. A swipe must cover 15% of the frame along one axis, dominate the other axis by a factor of 1.7 and persist for two qualifying samples. The recognizer allows 650 ms for completion and enforces a 650 ms cooldown. Tracking loss clears the sequence.

### Launcher And Window Commands

The macOS worker opens the Apps or Mission Control bundle, sends Control–Down for App Exposé and uses paired Control–Arrow events for Spaces opposite the swipe direction. Closing Apps targets Escape to a visible Spotlight or Apps process identified by window metadata. After 45 ms it checks for a remaining panel or search field from the same process before sending a second targeted Escape. Launcher dismissal never sends a global Escape. The worker reports dispatch status to the camera overlay.

Vertical fist swipes send paired Command–M or Control–Command–F events to the active app. Command dispatch is suppressed while the mouse button is held.

### App Switcher

The first horizontal fist swipe holds Command and taps Tab for right or Shift–Tab for left. The switcher consumes subsequent hand motion until a 100 ms open palm releases Command.

After the opening swipe, each step uses a moving reference point. Two consecutive fist samples at least 5.5% of the frame width to the same side trigger a step, spaced at least 65 ms apart. At most 2% of the frame width carries over to the next step. A pose interruption or a horizontal jump over 20% resets the reference point.

Cancellation sends Escape before releasing Command. The three-second inactivity limit runs from the last step, independently of the worker watchdog.

## Media Controls

**Shaka** toggles playback with the thumb and pinky spread and the three inner fingers curled. The first recognized frame starts a 350 ms hold without a movement threshold. A pose interruption clears partial progress. After dispatch, rearming requires a different visible pose for 150 ms or an empty view for 600 ms. Brief tracking loss cannot retrigger playback. Recognizing Shaka during scrolling stops momentum and starts the hold on that same frame. A wide V follows the index and middle finger scroll path.

**Rock** requires the index and pinky extended with the middle and ring fingers curled. A visible wrist-to-middle-knuckle axis supplies the rotation angle in mirrored image coordinates. Entry motion resets the settling timer. After 150 ms of stability, the current pose becomes the movement reference. Holding rock still sends no command. The following thresholds apply after **Rock ready**.

| Action | Direction in mirrored preview | Minimum movement |
|---|---|---|
| Next / previous track | Right / left | 9.5% of frame width |
| Raise / lower volume | Up / down | 7.5% of frame height |
| Raise / lower brightness | Clockwise / counterclockwise | 14° |

Wrist displacement helps distinguish a pivot from a lateral swipe. Two matching samples confirm a direction. The first action locks the function for this pose. Volume and brightness re-anchor on each step with at least 100 ms between steps. A fresh action requires a visible release for 150 ms or an empty frame sequence lasting 600 ms after a command.

The macOS worker builds both system-defined key events before posting either and sends the release in a finally block.

## CLI And Replay

The [CLI](../engine/argus_engine/__main__.py) runs its preview on the main thread. Dry runs print action names. Explicit live control starts the same macOS worker as the desktop app using a one-way pipe. A pause sends `None` to release input. The same frame age limits and watchdog apply.

Replay starts at the tracked-hand stage. It reads timestamps and landmarks from JSONL and sends actions to the console. It never opens the camera or posts real input. Tests use synthetic frames, mocked dispatch and an optional reference image. See [Verification](../README.md#verification) for the commands.
