# Argus

Control the pointer, switch apps and desktops, and adjust media playback on Apple Silicon Macs using one hand. The Tauri app runs the Python tracking engine locally.

**[Animated gesture guide](docs/gestures/README.md)** · [Pointer](#pointer-and-scrolling) · [System gestures](#system-gestures) · [App switcher](#switching-apps) · [Media](#media-controls) · [Calibration](#calibrate-motion) · [Troubleshooting](docs/troubleshooting.md) · [Project status](docs/progress.md) · [Architecture](docs/architecture.md) · [Benchmarks](docs/benchmarks.md)

## Open Argus

Double-click `Argus.app` in the project root after building. Choose **Start camera** to practice in preview. Choose **Enable mouse control** when ready to send input to macOS. **Pause control** keeps the preview running. **Stop camera** releases the camera. Closing the window hides it. Use the menu bar icon to reopen or quit Argus.

| Action | Standard shortcut | Alternate shortcut |
|---|---|---|
| Start camera with control, pause or resume | ⌘ ⇧ G | ⌘ ⌥ G |
| Emergency stop | ⌘ ⇧ Esc | ⌘ ⌥ K |

Check the emergency stop in preview first. If macOS prompts for access, grant it and press the control shortcut again. Both shortcuts must be available for live control. To change presets, stop the camera, select a shortcut set in Settings, then quit and reopen Argus.

This development build depends on the absolute engine path at compile time. Rebuild after moving the checkout. It is not a standalone installer. No microphone or video recording is enabled in the desktop app.

## Pointer and scrolling

Use the hand selected in your profile and follow the mirrored preview. The ring shows your simulated cursor. The preview may crop the frame edges to fill the panel. Calibration shows the entire frame. Argus can display two hands, but a second hand cancels active input. Return to one pointing hand to resume.

| Action | Gesture |
|---|---|
| Move the pointer | Extend your index finger and move its tip. |
| Left click | Touch thumb to index, then return to pointing. |
| Right click | Touch thumb to middle finger, then return to pointing. |
| Double-click | Tap thumb to index twice at the same spot, within 0.35 seconds. |
| Drag and drop | Hold an index pinch for at least 0.35 seconds, move your hand, then release. |
| Scroll vertically or horizontally | Extend middle and ring fingers, or index and middle. Move the pair along one axis. |
| Scroll with momentum | Flick the pair, then hold it still. Return to pointing to stop. |
| Repeat a scroll | Pause about a quarter second, move back to your starting position, then repeat the stroke. |

Let the pointer settle before tapping. Argus holds the target as the pinch closes. Both scroll pairs use reverse scrolling on both axes. See [testing a click](#testing-a-click) and [scrolling](#scrolling) for details.

## System gestures

Hold one hand steady for about 0.2 seconds until **Palm ready** or **Fist ready** appears. Spread your fingers for an open palm. Return to pointing after scrolling before starting a new gesture.

| Gesture | macOS action |
|---|---|
| Open palm → closed fist | Open Apps |
| Closed fist → open palm | Dismiss Apps and the remaining Spotlight search field |
| Closed fist → swipe left | Previous app in the ⌘Tab switcher |
| Closed fist → swipe right | Next app in the ⌘Tab switcher |
| Closed fist → swipe down | Minimize the active window (⌘ M) |
| Closed fist → swipe up | Enter or exit fullscreen (⌃ ⌘ F) |
| Open palm → swipe left | Switch one desktop right |
| Open palm → swipe right | Switch one desktop left |
| Open palm → swipe up | Mission Control |
| Open palm → swipe down | App Exposé (windows of the current app) |

For Apps, change shape in place and hold the final shape briefly. To reverse the gesture, wait for the next ready indicator. For swipes, keep the starting hand shape and move about a fifth of the camera frame along one axis. Window commands depend on the active app supporting the standard macOS shortcuts. Leave about a second between commands. Desktop switching needs an adjacent Space and the standard Control–Arrow shortcuts. The command label shows recognition in preview and dispatch during live control.

### Media controls

![Shaka for play/pause and rock for media adjustments](docs/gestures/playback.gif)

[Watch the track, volume and brightness gestures](docs/gestures/README.md#media-controls)

**Play or pause** with 🤙 Shaka. Spread your thumb and pinky and curl the three middle fingers. You can enter the frame already holding Shaka. Playback toggles once after 0.35 seconds, even if your hand is moving. Relax your hand briefly or take it out of view for about a second before repeating. A peace sign still works for scrolling.

**Rock 🤘** uses the index finger and pinky, with the middle and ring fingers curled. Pause briefly for **Rock ready**. You can hold rock as long as you like before moving.

| Rock gesture | Action |
|---|---|
| Slide your whole hand right / left about ⅛ of the preview width | Next / previous track |
| Move up / down with your wrist straight | Raise / lower system volume |
| Keep your wrist in place and tilt your fingertips clockwise / counterclockwise like a clock hand | Raise / lower display brightness |

Keep rotating or moving vertically for additional steps. Hold still to stop adjusting. To choose another action, briefly relax into a different pose or take your hand fully out of view for about a second before returning. To keep the new level, release the pose before moving back.

Argus sends macOS media keys. Playback follows the system's active player, including supported background apps. Track navigation, volume and brightness depend on the player, audio output and display. Preview shows what Argus recognizes without sending keys.

### Switching apps

Wait for **Fist ready**. Swipe right to open the macOS ⌘Tab switcher and advance, or left to go back. Keep your fist closed and move it smoothly right or left to browse apps. You can change direction anywhere. Hold still to pause. Open your palm briefly to select the highlighted app. While the switcher is open, this gesture takes priority over closing Apps. Losing tracking, pausing control or waiting three seconds without another step cancels the switch. Argus holds Command during selection, so avoid typing until the switcher closes.

### Check gestures in preview

1. Point, tap and release. Look for **Index contact** followed by **Left click**.
2. Hold a fist for **Fist ready**, swipe right, then open your palm. Look for **Next app** followed by **Select app**.
3. Make Shaka and check for **Play / pause**. Switch to rock, wait for **Rock ready** and move up for **Volume up**.

Preview simulates these actions. Enable control separately to check how macOS and the active app respond.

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

Start with one pointing hand for at least 150 ms, then try the [pointer](#pointer-and-scrolling), [system](#system-gestures) and [media](#media-controls) gestures. Look for console events such as `left`, `second_click`, `app_next`, `app_select` and `play_pause`. Stop a simulated drag by removing your hand and check for `up`.

For experimental physical control install with `uv sync --locked --extra mouse`. macOS requires Accessibility for input and Input Monitoring for polling Escape. Check System Settings → Privacy & Security for the launching process. Run `.venv/bin/python -m argus_engine --camera 0 --control` only in a safe test workspace. Press Space to arm. Test Escape first before trying clicks. Restart and verify drag release over an empty canvas by removing your hand. Confirm the camera indicator turns off after quitting.

**Experimental physical control.** Escape is polled independently of vision in control mode. Focus changes can take Space away from the preview. A forced kill of the input worker itself cannot guarantee release. Primary display only. Avoid sensitive applications.

## Verification

Run from `engine/` after verifying the model checksum in Setup. The tests use simulated input and optional reference images.

```sh
.venv/bin/python -m pytest -q
curl -fsSL https://storage.googleapis.com/mediapipe-assets/right_hands.jpg -o right_hands.jpg
ARGUS_TEST_IMAGE=right_hands.jpg .venv/bin/python -m pytest -q
```

The reference image enables three additional checks covering tracking, replay and desktop preview. These tests use no webcam and send no real input. To run only the system and media gesture tests, use `.venv/bin/python -m pytest -q tests/test_commands.py tests/test_media.py`. See [architecture](docs/architecture.md) and [phase results](docs/progress.md).

## Calibrate motion

1. With the camera stopped, open Settings. Choose a camera, cursor mode and one of three local motion profiles. Camera, FPS, mode and shortcut set are shared. Each profile keeps its own control hand, region, pinch distances, sensitivity and filter.
2. Choose Calibrate profile. Use one hand, first resting near the center, then pointing inside each highlighted corner at a comfortable reach. Hold each position steady for 750 ms except step 4. There, start by pointing, tap thumb to index three times and return to pointing between taps. At step 5, keep the fingers separated for 750 ms. Save to replace the selected profile's calibration. Cancel discards samples. The mouse worker is disabled throughout.
3. Start camera in preview. The ring represents a simulated cursor across the panel. Test pinch, drag and scroll and watch the last simulated action. Check the emergency shortcut before enabling control. Preview uses a virtual display and relative mode starts at its center.
4. To tune motion, stop the camera and return to Settings. Larger EMA weights follow new measurements more closely. Higher One Euro speed response reduces smoothing during fast motion. Absolute mode at 1.5× keeps the center of the calibrated region and reaches the edges earlier, especially at the bottom. Aim your index fingertip within the four mint corner guides on the mirrored camera view. Moving beyond the guides holds the cursor at the edge until your finger returns. Lower values restrict reach. Relative mode uses displacement instead of region bounds.

The dashboard shows capture-to-detection time and its rolling 95th percentile over up to 90 frames. See [filter measurements](docs/benchmarks.md) for offline comparisons.

### Cursor edges and emergency stop

Argus reaches the menu bar and Dock at the top and bottom of the primary display. The vertical safety margin tapers off within 48 points of each side. Left and right margins remain in place to avoid corner stops. Absolute One Euro mode follows sustained movements more closely near the top and bottom. The manual corner fail-safe remains enabled. If triggered, move the pointer away from the corner with the trackpad before restarting. Escape and the configured emergency shortcut remain available.

### Testing a click

Stop and restart the camera after Python updates. In preview, point at a target, tap your thumb and index fingertip together, then return to pointing. A quick tap can register without a deliberate hold. For a right click, bring the middle fingertip out from the palm to meet the thumb. Keep the tapping fingertip visible and distinct from the folded fingers.

Let the pointer settle over your target, then pinch. Argus holds the last cursor position while your fingers close. Hovering alone leaves movement free. Reopen your fingers or move your hand away to abandon the approach. **Index contact** or **Middle contact** indicates a recognized pinch. On release, look for **Left click**, **Right click**, or **Double click**. **Cancelled** shows why the gesture ended without a click. To drag, keep the index pinch closed for at least 350 ms and move your whole hand while keeping the fingertips together. Release to drop.

Preview simulates clicks. With control enabled, try a harmless button. The click label confirms event dispatch. Check that the intended button responds.

### Scrolling

Point at a scrollable window first. Extend your middle and ring fingers together with your index and pinky curled, or extend your index and middle fingers. Hold briefly and move the pair up, down or sideways. Both pairs use reverse scrolling on both axes. For momentum, flick quickly and hold the same two fingers still in view. Faster flicks coast farther, for up to 550 ms. To repeat a stroke, pause for about a quarter second, retrace the motion with the same fingers, then swipe again. After a stroke of at least 2.5% of the camera frame along one axis and a pause of 150 ms to one second, Argus ignores the return toward the starting point. To scroll the opposite way, reverse immediately, travel past the starting point, or hold still for over a second before reversing. Returning to pointing stops the glide. Slow movements stop without coasting. The cursor stays in place during scrolling. Hold a clear pointing pose for about a tenth of a second to resume cursor movement before clicking. The camera labels the middle and ring pair **scroll (middle + ring)**. A wide V may appear as **peace** and uses the same scrolling behavior as index and middle together.

### 30 FPS performance check

Use the 30 FPS target and One Euro filter. Compare slow movement, a fast direction change, pinching on a small target, dragging and both scroll pairs. The FPS number measures processed frames. The preview targets up to 30 FPS while open and 2 FPS when closed to the menu bar. Motion processing continues independently. See [benchmarks](docs/benchmarks.md) for the camera-free performance check.
