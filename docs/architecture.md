# Local runtime

OpenCV capture thread → latest frame slot → MediaPipe VIDEO → identity association → timestamped hands → gesture state machine → controller.

The camera owns its device. Only one pending frame survives backpressure. Replay enters at the hands boundary and uses the recording clock. Normalized image coordinates include depth relative to the wrist. Handedness scores describe labels only. Missing or ambiguous control hands cancel input. No camera or controller starts at import.

## CLI and mouse worker

The CLI runs preview on the main thread. In dry run, Mouse emits console events. With explicit control, a spawned macOS worker receives trusted internal Frame objects over a one-way multiprocessing pipe, plus a monotonic capture stamp. None means pause. Never expose this pickle transport to external clients. The worker owns gesture state and PyAutoGUI, checks Escape independently and exits on stale input or pipe loss. The worker shares the frame age checks and watchdog described below with the desktop app.

The tracker minimizes predicted palm displacement plus a small label-change penalty across assignments. IDs expire after 300 ms. This heuristic cannot resolve all occlusions. The mouse cancels on multiple hands. Pinch distances use wrist-to-middle-base scale. Entry and release default to 0.27 and 0.43. Desktop calibration uses the same depth-weighted fingertip gap as recognition. It takes the minimum gap from each of three separate index taps, adds 0.10 to their median and clamps the pinch threshold to 0.16–0.35 palm lengths. An open-hand sample determines release. The CLI uses EMA with weight 0.4. Desktop profiles default to One Euro and also support raw, EMA and Kalman filtering.

## Desktop implementation

Tauri owns the window, tray, global shortcuts, camera settings and engine lifetime. The React view reads the latest snapshot on a Tauri channel notification, with a 500 ms fallback for idle state changes. Only one notification remains outstanding until a snapshot read. Rust and Python communicate over the child process’s standard input and output. No socket discovery or listener is needed. Rust sends newline-delimited version 1 commands (activate, pause, stop, background, foreground). Python sends versioned JSON lines with state, optional error and throttled JPEG, poses, measured processing FPS and capture-to-detection milliseconds. The dashboard never dispatches cursor events. On EOF Python signals stop. Rust gives the engine two seconds to close before forced termination. The separate mouse worker acknowledges readiness after permission checks and monitors stale frames independently.

At 30 FPS the desktop engine wakes on capture and sends a timestamped frame to the mouse worker before scheduling preview work. Single-slot buffers bound both capture and preview queues. The preview thread owns annotation, JPEG encoding and publication. Hiding the dashboard through the window close button reduces the preview target to 2 FPS while detection continues. Frames over 66 ms old cancel interactions and frames over 150 ms stop dispatch. The worker still checks Escape and the 220 ms watchdog independently.

## Gesture recognition and dispatch

- [mouse.py](../engine/argus_engine/mouse.py) classifies poses, tracks pointer, pinch and scroll state, and routes eligible frames to the system gesture recognizer. A second hand, a change of tracked hand or a gap over 180 ms resets the interaction.
- [commands.py](../engine/argus_engine/commands.py) recognizes transitions, swipes, switcher movement and media gestures using monotonic frame timestamps. It returns action names without calling macOS.
- [platform_mac.py](../engine/argus_engine/platform_mac.py) dispatches live actions. [desktop.py](../engine/argus_engine/desktop.py) maps ready, contact, cancellation and action events to overlay labels. The pose label describes the current hand shape. A command label indicates that a gesture completed.

## Activation and gestures

Start camera opens preview. The global control shortcut from idle requests activation once on the first preview frame of that session. The supervisor checks both shortcut registrations and macOS access before enabling input. Stopping the session invalidates pending activation. Calibration runs without the mouse worker.

The desktop preview simulates gestures with a mock controller. During live control a separate worker receives frames and returns readiness, click and command feedback over a duplex pipe. A click label confirms event dispatch only. The worker cannot confirm that the target app responded.

Scrolling tracks the midpoint of the selected finger pair. Two rapid steps in the same direction can start a glide that decays with elapsed time for up to 550 ms. A pause of 150–1000 ms after a substantial stroke allows a silent return toward its origin. Losing the scroll pose clears momentum and the scroll anchor. Switching to pointer control requires 95 ms of continuous pointing. See the [gesture instructions](../README.md#scrolling).

## Tap recognition

Pinch gaps are measured in palm lengths with reduced weight on estimated depth. A short tap (12 to under 65 ms of observed contact) requires a preceding pointing sample within 80 ms, a gap decrease of at least 0.15 palm lengths, contact within 75% of the configured pinch threshold and clear separation on release. The ordinary 65–550 ms path remains available. Both paths require a return to pointing within 260 ms of opening and enforce a 120 ms interval between clicks.

A curled index or middle finger can qualify if its middle joint remains extended and its tip stays separated from the other folded fingertips. When both extended fingertips are near the thumb, a clearly closer, strong contact can resolve the intended button. Close ties and competing strong contacts cancel the gesture. If the thumb separates before the selected finger straightens, the engine waits for a return to pointing. After an established index pinch, a deeper curl with clear contact can last through the 550 ms click window. Weaker contact has up to 220 ms from the last clear contact. The thumb must stay closest to the index and the fingertip must remain distinguishable from the folded group. A curl cannot initiate a click or drag. A sustained fist, ambiguous contact or tracking loss cancels input. During approach, the engine looks for a closing thumb and a recent pointer path within nine screen points of the last position. It examines up to 125 ms of history. It holds that position for up to 220 ms while the gap continues shrinking. Reopening, translating the hand, moving the fingertip too far or stalling for over 85 ms ends the hold. This uses only landmarks and pointer history. After a locked pinch makes contact, a large palm displacement cancels a click on release while still allowing a drag. Contact keeps it stationary until release or a deliberate drag. Contact and cancellation notices come from gesture recognition. Successful live click feedback comes from the macOS controller after posting both events.

Drag initiation uses the average position of the wrist and four finger bases. With the index pinch still closed for at least 350 ms, two consecutive samples at most 100 ms apart must show displacement in a consistent direction from the initial palm position. The threshold is 18% of the initial palm length with a floor of 0.025 in normalized image coordinates. Once dragging, the cursor follows the existing fingertip mapping. Release, ambiguity and tracking loss still end the drag.

## Phase 4.5 system gestures

Palm and fist commands require one tracked hand outside active clicks, drags and scrolls. The recognizer waits for 200 ms of stable open palm or fist before accepting a transition. A shape change must stay near its origin and settle for 100 ms. A swipe must cover 15% of the frame along one axis, dominate the other axis by a factor of 1.7 and persist for two qualifying samples. The recognizer allows 650 ms for completion and enforces a 650 ms cooldown. Tracking loss clears the sequence.

Preview and replay use simulated controllers. The macOS worker opens the Apps or Mission Control bundle, sends Control–Down for App Exposé and uses paired Control–Arrow events for Spaces opposite the swipe direction. Closing Apps targets Escape to a visible Spotlight or Apps process identified by window metadata. After 45 ms it checks for a remaining panel or search field from the same process before sending a second targeted Escape. Launcher dismissal never sends a global Escape. The worker reports dispatch status to the camera overlay.

Fist swipes use the same motion and cooldown checks as palm swipes. The first horizontal fist swipe holds Command and taps Tab for right or Shift–Tab for left. The switcher consumes subsequent hand motion until a 100 ms open palm releases Command. After the opening swipe, each step uses a moving reference point. Two consecutive fist samples at least 5.5% of the frame width to the same side trigger a step, spaced at least 65 ms apart. At most 2% of the frame width carries over to the next step. A pose interruption or a horizontal jump over 20% resets the reference point. Cancellation sends Escape before releasing Command. The three-second inactivity limit runs from the last step, independently of the worker watchdog. Vertical fist swipes send paired Command–M or Control–Command–F events to the active app. Command dispatch is suppressed while the mouse button is held.

### Media gestures

The [media gestures](../README.md#media-controls) use two distinct poses. Shaka toggles playback with the thumb and pinky spread and the three inner fingers curled. The first recognized frame starts a 350 ms hold without a movement threshold. A pose interruption clears partial progress. After dispatch, rearming requires a different visible pose for 150 ms or an empty view for 600 ms. Brief tracking loss cannot retrigger playback. Recognizing Shaka during scrolling stops momentum and starts the hold on that same frame. A wide V follows the index and middle finger scroll path.

Rock requires the index and pinky extended with the middle and ring fingers curled. A visible wrist-to-middle-knuckle axis supplies the rotation angle in mirrored image coordinates. Entry motion resets the settling timer. After 150 ms of stability, the current pose becomes the movement reference. Holding rock still sends no command. The following thresholds apply after **Rock ready**.

| Action | Direction in mirrored preview | Minimum movement |
|---|---|---|
| Next / previous track | Right / left | 9.5% of frame width |
| Raise / lower volume | Up / down | 7.5% of frame height |
| Raise / lower brightness | Clockwise / counterclockwise | 14° |

Wrist displacement helps distinguish a pivot from a lateral swipe. Two matching samples confirm a direction. The first action locks the function for this pose. Volume and brightness re-anchor on each step with at least 100 ms between steps. A fresh action requires a visible release for 150 ms or an empty frame sequence lasting 600 ms after a command.

The macOS worker builds both system-defined key events before posting either and sends the release in a finally block. Preview and replay use the same recognition with simulated output. Feedback indicates dispatch and cannot confirm a change in the player or hardware.
