# Local runtime

OpenCV capture thread → latest frame slot → MediaPipe VIDEO → identity association → timestamped hands → gesture state machine → controller.

The camera owns its device. Only one pending frame survives backpressure. Replay enters at the hands boundary and uses the recording clock. Normalized image coordinates include depth relative to the wrist. Handedness scores describe labels only. Missing or ambiguous control hands cancel input. No camera or controller starts at import.

The planned Rust supervisor owns tray, shortcuts, child lifetime and emergency release. React will send validated state changes through Rust over a private local Unix socket and receive throttled telemetry. Cursor updates stay inside Python. Training will run separately on consented samples. Native input requires explicit activation and a watchdog.

## Prototype boundary

The CLI runs preview on the main thread. In dry run, Mouse emits console events. With explicit control, a spawned macOS worker receives trusted internal Frame objects over a one-way multiprocessing pipe, plus a monotonic capture stamp. None means pause. Never expose this pickle transport to external clients. The worker owns gesture state and PyAutoGUI, checks Escape independently and exits on stale input or pipe loss. The 150 ms age gate and 220 ms watchdog favor cancellation over delayed dispatch. Future desktop IPC must use a validated schema.

The tracker minimizes predicted palm displacement plus a small label-change penalty across assignments. IDs expire after 300 ms. This heuristic cannot resolve all occlusions. The mouse cancels on multiple hands. Pinch distances use wrist-to-middle-base scale and separate entry/release ratios of 0.27 and 0.43. Handedness is not a gesture confidence measurement. EMA uses 0.4 provisionally pending measured calibration.

## Desktop implementation

Tauri owns the window, tray, global shortcuts, camera settings and engine lifetime. The React view reads the latest snapshot on a Tauri channel notification, with a 500 ms fallback for idle state changes. Only one notification remains outstanding until a snapshot read. An anonymous pipe pair replaces a named Unix socket for this single parent and child. No socket discovery or listener is needed. Rust sends newline-delimited version 1 commands (activate, pause, stop, background, foreground). Python sends versioned JSON lines with state, optional error and throttled JPEG, poses, measured processing FPS and capture-to-detection milliseconds. The dashboard never dispatches cursor events. On EOF Python signals stop. Rust gives the engine two seconds to close before forced termination. The separate mouse worker acknowledges readiness after permission checks and monitors stale frames independently.

At 30 FPS the desktop engine wakes on capture and sends a timestamped frame to the mouse worker before scheduling preview work. Single-slot buffers bound both capture and preview queues. The preview thread owns annotation, JPEG encoding and publication. Hiding the dashboard through the window close button reduces the preview target to 2 FPS while detection continues. Frames over 66 ms old cancel interactions and frames over 150 ms stop dispatch. The worker still checks Escape and the 220 ms watchdog independently.
