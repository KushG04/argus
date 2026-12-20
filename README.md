# Argus

Local hand tracking and experimental mouse control for Apple Silicon. The Tauri desktop app runs a local Python engine on demand. Custom ML is planned.

[Troubleshooting](docs/troubleshooting.md) · [Project status](docs/progress.md) · [Architecture](docs/architecture.md) · [Benchmarks](docs/benchmarks.md)

## Open Argus

Double-click Argus.app in this checkout after building. Choose Start camera for preview, then Enable mouse control only when ready. Pause control retains the preview. Stop camera releases the device. Closing the window hides it. Quit from the menu bar. Check Settings for macOS permission links, camera index, frame rate, cursor mode and shortcut presets.

Press ⌘ ⇧ G once to start the camera and enable mouse control after permission checks. Press again to pause control while keeping the camera open, or again to resume. If macOS prompts for access, grant it and press the shortcut again. Start camera opens preview only. The tracking view fills the panel and may crop the edges of the image. Calibration shows the entire camera frame. ⌘ ⇧ Esc stops the session. Verify emergency stop in preview first. An unavailable shortcut disables mouse activation. The alternate preset uses ⌘ ⌥ G to toggle control and ⌘ ⌥ K to stop. Shortcut changes require quitting and reopening.

This development build depends on the absolute engine path at compile time. Rebuild after moving the checkout. It is not a standalone installer. No microphone or video recording is enabled in the desktop app.

## Setup

Tested with macOS 26.6 arm64, Python 3.12 and uv. From the repository root run

```sh
cd engine
uv sync --locked
curl -fLsS https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task -o hand.task
echo 'fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1  hand.task' | shasum -a 256 -c -
```

Stop if verification fails. [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker/python) runs locally. Downloads are for setup only.

## Build the desktop app

After engine setup, from engine/ run the following with Node 24, npm, stable Rust and Xcode installed. If using the local toolchain in this checkout, first set PATH, CARGO_HOME and RUSTUP_HOME as below. Omit the export for a system toolchain.

```sh
uv sync --locked --extra mouse
cd ..
export PATH="$PWD/.tools/cargo/bin:$PATH" CARGO_HOME="$PWD/.tools/cargo" RUSTUP_HOME="$PWD/.tools/rustup"
cd desktop
npm ci
npm run tauri build -- --bundles app
sh update-app.sh
cd src-tauri
cargo test --release --locked
```

### Updating local builds

Quit Argus from the menu bar before replacing an app bundle. Always launch the project-root copy. The local build uses ad hoc signing, so macOS may reject earlier Camera, Accessibility or Input Monitoring grants when the executable changes. A valid signature on disk does not guarantee that saved grants match this build. Python-only edits take effect after stopping and starting the camera without replacing the app.

## Try the CLI safely

Run these commands individually from engine. Allow Camera access for your launching app when prompted.

```sh
.venv/bin/python -m argus_engine --camera 0
.venv/bin/python -m argus_engine --camera 0 --relative --fps 30 --resolution 640 480 --preview-fps 15
.venv/bin/python -m argus_engine --camera 0 --record session.jsonl
.venv/bin/python -m argus_engine --replay session.jsonl
```

Check the mirrored overlay with one and two hands. Space in the preview toggles mouse simulation. Escape quits. Actions print against a virtual 1440 × 900 display. Recording starts immediately even while simulation is paused. Only use it with consent. Each JSON line contains elapsed milliseconds and up to two hands with ID, label, handedness score and 21 XYZ coordinates. Replay treats the whole file as active and cannot send real input. Keep these sensitive files private. No audio or raw video is saved.

Start with a single pointing hand for at least 150 ms. Verify these actions in the console.

| Gesture | Expected response |
|---|---|
| Index extended | Move with exponential smoothing |
| Thumb to index or middle for 65–500 ms, return to point | Left or right click |
| Two quick index pinches | Two clicks, second marked second_click |
| Hold index pinch 350 ms then move | Drag until released |
| Middle and ring or index and middle extended, move along one axis | Horizontal or vertical scroll |
| Fist, second hand or loss | Cancel and release |

For experimental physical control install with `uv sync --locked --extra mouse`. macOS requires Accessibility for input and Input Monitoring for polling Escape. Check System Settings → Privacy & Security for the launching process. Run `.venv/bin/python -m argus_engine --camera 0 --control` only in a safe test workspace. Press Space to arm. Test Escape first before trying clicks. Restart and verify drag release over an empty canvas by removing your hand. Confirm the camera indicator turns off after quitting.

**Experimental physical control.** Escape is polled independently of vision in control mode. Focus changes can take Space away from the preview. A forced kill of the input worker itself cannot guarantee release. Primary display only. Timing, double-click interpretation, scroll direction, hand size and gesture thresholds need physical testing. Avoid sensitive applications.

## Verification

Run from `engine/` after verifying the model checksum in Setup. The tests use simulated input and optional reference images.

```sh
.venv/bin/python -m pytest -q
curl -fsSL https://storage.googleapis.com/mediapipe-assets/right_hands.jpg -o right_hands.jpg
ARGUS_TEST_IMAGE=right_hands.jpg .venv/bin/python -m pytest -q
```

The optional integration test repeats one reference image ten times. It checks model loading, two-hand detection, overlay drawing and replay. It does not measure motion accuracy or webcam FPS. See [architecture](docs/architecture.md) and [phase results](docs/progress.md).

## Calibrate motion

1. With the camera stopped, open Settings. Choose a camera, cursor mode and one of three local motion profiles. Camera, FPS, mode and shortcut set are shared. Each profile keeps its own control hand, region, pinch distances, sensitivity and filter.
2. Choose Calibrate profile. Use one hand, first resting near the center, then pointing inside each highlighted corner at a comfortable reach. Touch thumb to index, then separate them. Hold each step steady for 750 ms. Save to replace the selected profile's calibration. Cancel discards samples. The mouse worker is disabled throughout.
3. Start camera in preview. The ring represents a simulated cursor across the panel. Test pinch, drag and scroll and watch the last simulated action. Check the emergency shortcut before enabling control. Preview uses a virtual display and relative mode starts at its center.
4. To tune motion, stop the camera and return to Settings. Larger EMA weights follow new measurements more closely. Higher One Euro speed response reduces smoothing during fast motion. Absolute mode at 1.5× keeps the center of the calibrated region and reaches the edges earlier, especially at the bottom. Aim your index fingertip within the four mint corner guides on the mirrored camera view. Moving beyond the guides holds the cursor at the edge until your finger returns. Lower values restrict reach. Relative mode uses displacement instead of region bounds.

The dashboard shows capture-to-detection time and its rolling 95th percentile over up to 90 frames. See [filter measurements](docs/benchmarks.md) for offline comparisons.

### Cursor edges and emergency stop

Argus reaches the menu bar and Dock at the top and bottom of the primary display. The vertical safety margin tapers off within 48 points of each side. Left and right margins remain in place to avoid corner stops. Absolute One Euro mode follows sustained movements more closely near the top and bottom. The manual corner fail-safe remains enabled. If triggered, move the pointer away from the corner with the trackpad before restarting. Escape and the configured emergency shortcut remain available.

### Testing a click

Stop and restart the camera after Python updates. In preview, point at a target, touch thumb to index for about 0.2 seconds, then return to pointing. Look for the simulated left click. With mouse control enabled, try a harmless button. The camera view briefly shows “Left click” when the worker posts both mouse events. This confirms dispatch only. Check that the intended button responds. A long moving pinch starts a drag. For a right click, bring the middle fingertip out from the palm to meet the thumb.

### Scrolling

Point at a scrollable window first. Extend your middle and ring fingers together with your index and pinky curled, or extend your index and middle fingers. Hold briefly and move the pair up, down or sideways. Both pairs use reverse scrolling on both axes. For momentum, flick quickly and hold the same two fingers still in view. Faster flicks coast farther, for up to 550 ms. To repeat a stroke, pause for about a quarter second, retrace the motion with the same fingers, then swipe again. After a stroke of at least 2.5% of the camera frame along one axis and a pause of 150 ms to one second, Argus ignores the return toward the starting point. To scroll the opposite way, reverse immediately, travel past the starting point, or hold still for over a second before reversing. Returning to pointing stops the glide. Slow movements stop without coasting. The cursor stays in place during scrolling. Hold a clear pointing pose for about a tenth of a second to resume cursor movement before clicking. The camera label for the new pose is “scroll (middle + ring)”.

### 30 FPS performance check

Use the 30 FPS target and One Euro filter. Compare slow movement, a fast direction change, pinching on a small target, dragging and both scroll pairs. The FPS number measures processed frames. The preview targets up to 30 FPS while open and 2 FPS when closed to the menu bar. Motion processing continues independently. See [benchmarks](docs/benchmarks.md) for the camera-free performance check.
