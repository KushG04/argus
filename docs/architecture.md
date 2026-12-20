# Local runtime

OpenCV capture thread → latest frame slot → MediaPipe VIDEO → identity association → timestamped hands → gesture state machine → controller.

The camera owns its device. Only one pending frame survives backpressure. Replay enters at the hands boundary and uses the recording clock. Normalized image coordinates include depth relative to the wrist. Handedness scores describe labels only. Missing or ambiguous control hands cancel input. No camera or controller starts at import.

## CLI and mouse worker

The CLI runs preview on the main thread. In dry run, Mouse emits console events. With explicit control, a spawned macOS worker receives trusted internal Frame objects over a one-way multiprocessing pipe, plus a monotonic capture stamp. None means pause. Never expose this pickle transport to external clients. The worker owns gesture state and PyAutoGUI, checks Escape independently and exits on stale input or pipe loss. The worker shares the frame age checks and watchdog described below with the desktop app.

The tracker minimizes predicted palm displacement plus a small label-change penalty across assignments. IDs expire after 300 ms. This heuristic cannot resolve all occlusions. The mouse cancels on multiple hands. Pinch distances use wrist-to-middle-base scale. Entry and release default to 0.27 and 0.43. Desktop calibration can override these ratios. The CLI uses EMA with weight 0.4. Desktop profiles default to One Euro and also support raw, EMA and Kalman filtering.

## Desktop implementation

Tauri owns the window, tray, global shortcuts, camera settings and engine lifetime. The React view reads the latest snapshot on a Tauri channel notification, with a 500 ms fallback for idle state changes. Only one notification remains outstanding until a snapshot read. Rust and Python communicate over the child process’s standard input and output. No socket discovery or listener is needed. Rust sends newline-delimited version 1 commands (activate, pause, stop, background, foreground). Python sends versioned JSON lines with state, optional error and throttled JPEG, poses, measured processing FPS and capture-to-detection milliseconds. The dashboard never dispatches cursor events. On EOF Python signals stop. Rust gives the engine two seconds to close before forced termination. The separate mouse worker acknowledges readiness after permission checks and monitors stale frames independently.

At 30 FPS the desktop engine wakes on capture and sends a timestamped frame to the mouse worker before scheduling preview work. Single-slot buffers bound both capture and preview queues. The preview thread owns annotation, JPEG encoding and publication. Hiding the dashboard through the window close button reduces the preview target to 2 FPS while detection continues. Frames over 66 ms old cancel interactions and frames over 150 ms stop dispatch. The worker still checks Escape and the 220 ms watchdog independently.

## Activation and gestures

Start camera opens preview. The global control shortcut from idle requests activation once on the first preview frame of that session. The supervisor checks both shortcut registrations and macOS access before enabling input. Stopping the session invalidates pending activation. Calibration runs without the mouse worker.

The desktop preview simulates gestures with a mock controller. During live control a separate worker receives frames and returns readiness and click feedback over a duplex pipe. A click label confirms event dispatch only. The worker cannot confirm that the target app responded.

Scrolling tracks the midpoint of the selected finger pair. Two rapid steps in the same direction can start a glide that decays with elapsed time for up to 550 ms. A pause of 150–1000 ms after a substantial stroke allows a silent return toward its origin. Losing the scroll pose clears momentum and the scroll anchor. Switching to pointer control requires 95 ms of continuous pointing. See the [gesture instructions](../README.md#scrolling).
