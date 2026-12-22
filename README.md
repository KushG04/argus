# Argus

Argus lets you control the pointer, switch apps and desktops, and manage media with one hand on an Apple Silicon Mac. Hand tracking runs locally. The desktop app does not record audio or video.

**Get Started** · [Setup](#setup) · [Build The Desktop App](#build-the-desktop-app) · [Try The CLI Safely](#try-the-cli-safely) · [Verification](#verification)

**Use Argus** · [Open Argus](#open-argus) · [Calibrate Motion](#calibrate-motion) · [Pointer And Scrolling](#pointer-and-scrolling) · [System Gestures](#system-gestures) · [Media Controls](#media-controls)

**Reference** · [Project Documentation](#project-documentation)

## Setup

Tested with macOS 26.6 arm64, Python 3.12 and uv. Run the following from the repository root.

```sh
cd engine
uv sync --locked
curl -fLsS https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task -o hand.task
echo 'fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1  hand.task' | shasum -a 256 -c -
```

Stop if verification fails. [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker/python) runs locally. Downloads are for setup only.

## Build The Desktop App

Install Node 24, npm, stable Rust and Xcode. Quit Argus before replacing its bundle. Start in `engine/` after setup. Skip the `export` line if you use a system Rust toolchain.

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

### Updating Local Builds

For stable local signing on a new Mac, optionally run `sh create-local-identity.sh` once from `desktop/` before running `sh update-app.sh`. The signing key stays in your login Keychain. The ignored file `.tools/argus-signing.sha1` stores the public certificate fingerprint. This setup is for local development only.

After desktop changes or moving the checkout, quit Argus and run `npm run tauri build -- --bundles app` followed by `sh update-app.sh` from `desktop/`. The update script reuses the configured identity and verifies the project-root copy. Launch that copy. For Python changes, stop and restart the camera to load the updated engine.

## Try The CLI Safely

The CLI is optional. To use the desktop app, skip to [Open Argus](#open-argus).

Run these commands individually from `engine/`. Allow Camera access for your launching app when prompted.

```sh
.venv/bin/python -m argus_engine --camera 0
.venv/bin/python -m argus_engine --camera 0 --relative --fps 30 --resolution 640 480 --preview-fps 15
.venv/bin/python -m argus_engine --camera 0 --record session.jsonl
.venv/bin/python -m argus_engine --replay session.jsonl
```

Check the mirrored overlay with one and two hands. Space in the preview toggles mouse simulation. Escape quits. Actions print against a virtual 1440 × 900 display. Recording starts immediately even while simulation is paused. Only use it with consent. Each JSON line contains elapsed milliseconds and up to two hands with ID, label, handedness score and 21 XYZ coordinates. Replay treats the whole file as active and cannot send real input. Keep these sensitive files private. No audio or raw video is saved.

In simulation, try [Pointer And Scrolling](#pointer-and-scrolling), [System Gestures](#system-gestures) and [Media Controls](#media-controls). Look for console events such as `left`, `second_click`, `app_next`, `app_select` and `play_pause`. Stop a simulated drag by removing your hand and check for `up`.

### Live CLI Control

Install the optional mouse dependencies with `uv sync --locked --extra mouse`. macOS requires Accessibility for input and Input Monitoring for polling Escape. Check System Settings → Privacy & Security for the launching process. Run `.venv/bin/python -m argus_engine --camera 0 --control` only in a safe test workspace. Press Space to arm. Test Escape first before trying clicks. Restart and verify drag release over an empty canvas by removing your hand. Confirm the camera indicator turns off after quitting.

Escape is polled independently of vision in control mode. Focus changes can take Space away from the preview. A forced kill of the input worker itself cannot guarantee release. Primary display only. Avoid sensitive applications.

## Verification

Run from `engine/` after verifying the model checksum in Setup. The tests use simulated input and optional reference images.

```sh
.venv/bin/python -m pytest -q
curl -fsSL https://storage.googleapis.com/mediapipe-assets/right_hands.jpg -o right_hands.jpg
ARGUS_TEST_IMAGE=right_hands.jpg .venv/bin/python -m pytest -q
```

The reference image enables three additional checks covering tracking, replay and desktop preview. These tests use no webcam and send no real input. To run only the system and media gesture tests, use `.venv/bin/python -m pytest -q tests/test_commands.py tests/test_media.py`.

## Open Argus

Double-click `Argus.app` in the project root.

### Launch At Login

Turn on **Settings → General → Launch at login** on macOS 13 or later. Argus registers the current app with macOS and starts in the menu bar with the camera off. If approval is pending, choose **Open Login Items** and allow Argus. Use **⌘ ⇧ G** to start control when ready.

Launch at login keeps menu bar mode on. Turning it off restores your previous menu bar preference. Quitting Argus ends the current session and leaves the login setting intact.

### Menu Bar Mode

Turn on **Settings → General → Menu bar mode** to launch Argus in the menu bar with the camera off. This option is off by default. Closing the window hides the Dock icon and preserves the current session. Choose **Open Argus** from the menu bar to bring back the dashboard and Dock icon.

With the window closed in this mode, **⌘ ⇧ G** starts mouse control from idle or fully stops the camera during live control. The alternate preset uses **⌘ ⌥ G**. If a permission needs attention, Argus can reopen the dashboard. **Quit Argus** ends the app and unregisters the shortcuts until the next launch.

### Check Gestures In Preview

1. Choose **Start camera**. Use the hand selected in your profile and follow the mirrored preview. The ring shows the simulated cursor.
2. Try a gesture below. The pose label shows the hand shape Argus sees. The action label shows what Argus would do. Preview sends no input to macOS.
3. Test the emergency stop, restart the camera, then choose **Enable mouse control** when ready. In live mode, an action label confirms Argus sent the command. Check the target app for the result.

Argus can display two hands, but a second hand cancels active input. Return to one pointing hand to resume.

### Shortcuts And Session Controls

| Action | Standard | Alternate |
|---|---|---|
| Start with control enabled, pause or resume | ⌘ ⇧ G | ⌘ ⌥ G |
| Emergency stop | ⌘ ⇧ Esc | ⌘ ⌥ K |

If macOS prompts for access, grant it and press the control shortcut again. Both shortcuts must be available for live control. To change presets, stop the camera, choose a shortcut set in **Settings → General**, then quit and reopen Argus.

**Pause control** keeps the preview running. **Stop camera** releases the camera. Closing the window hides it. Use the menu bar icon to reopen or quit Argus.

## Calibrate Motion

With the camera stopped, open **Settings → Motion & calibration** and choose one of three motion profiles. Each stores its own control hand, region, pinch distances, sensitivity and filter. Use **Camera & cursor** to set the shared camera, FPS and cursor mode. Shortcuts are shared across profiles.

Choose **Calibrate profile**. Calibration shows the full frame even when the dashboard crops the preview. Live control stays disabled throughout.

1. Rest one hand near the center for 0.75 seconds.
2. Point inside the top-left guide at a comfortable reach for 0.75 seconds.
3. Repeat at the bottom-right guide.
4. Tap thumb to index three times, returning to pointing between taps. Skip the hold for this step.
5. Keep your fingers separated for 0.75 seconds, then save the profile. Cancel to discard the samples.

### Tune Pointer Movement

- **Absolute mode** maps the four mint corner guides to the primary display. Moving beyond them holds the pointer at the edge. Sensitivity at 1.5× preserves the center and reaches the edges sooner.
- **Relative mode** moves the cursor by the distance your finger travels. The simulated cursor starts at the center.
- **Smoothing** responds faster with larger EMA weights or higher One Euro speed response. See [Benchmarks.md](docs/benchmarks.md).

The corner fail-safe stays enabled. If it triggers, use the trackpad to move away from the corner before restarting control.

### Check Performance

Choose 30 FPS and the One Euro filter. Compare slow movement, quick direction changes, dragging and both scroll pairs. The dashboard reports processed FPS, capture-to-detection time and the rolling 95th percentile over up to 90 frames. Preview targets 30 FPS while visible and 2 FPS when hidden. Tracking continues independently.

## Pointer And Scrolling

### Pointing, Clicking And Dragging

Let the pointer settle over the target. Argus holds the pointer in place as you pinch. **Index contact** or **Middle contact** means the fingertips met. Look for the click label on release.

| Action | Gesture |
|---|---|
| Move the pointer | Extend your index finger and move its tip. |
| Left click | Tap thumb to index, then return to pointing. |
| Right click | Extend your middle fingertip to meet your thumb, then return to pointing. |
| Double-click | Tap thumb to index twice at the same spot within 0.35 seconds. |
| Drag and drop | Hold an index pinch for at least 0.35 seconds, move your whole hand, then release. |

### Scrolling

Point at a scrollable window. Extend your **middle and ring fingers** or your **index and middle fingers**. Both pairs use reverse scrolling on both axes, including when the preview labels a wide V as **peace**.

| Action | Gesture |
|---|---|
| Scroll | Move the pair vertically or horizontally. The pointer stays in place. |
| Add momentum | Flick, then hold the pair still. Faster flicks coast farther, up to 0.55 seconds. |
| Repeat a stroke | Pause about a quarter second, return to the starting position, then repeat. |
| Reverse direction | Reverse immediately or pause for more than a second before moving back. |
| Stop and resume pointing | Extend only your index finger for about a tenth of a second. |

## System Gestures

Hold a spread palm or closed fist steady for about 0.2 seconds until **Palm ready** or **Fist ready** appears. Change shape in place or swipe about a fifth of the camera frame along one axis. Wait for the next ready indicator before starting a new command.

### Launcher, Desktops And Windows

| Gesture | macOS action |
|---|---|
| Open palm → closed fist | Open Apps |
| Closed fist → open palm | Dismiss Apps and Spotlight search |
| Open palm → swipe left | Switch one desktop right |
| Open palm → swipe right | Switch one desktop left |
| Open palm → swipe up | Mission Control |
| Open palm → swipe down | App Exposé for the current app |
| Closed fist → swipe up | Toggle fullscreen (⌃ ⌘ F) |
| Closed fist → swipe down | Minimize the active window (⌘ M) |

Desktop switching requires an adjacent Space and the standard Control–Arrow shortcuts. Window commands depend on the active app supporting the shortcuts.

### Switching Apps

| Action | Gesture |
|---|---|
| Open the ⌘Tab switcher | Swipe a closed fist right for the next app or left for the previous app. |
| Browse | Move your fist left or right without recentering. Hold still to pause. |
| Select | Open your palm briefly. This takes priority over dismissing Apps. |
| Cancel | Pause control, move out of view or wait three seconds without another step. |

Argus holds Command while the switcher is open. Wait for it to close before typing.

## Media Controls

**Shaka 🤙** toggles play/pause. Spread your thumb and pinky and curl the three middle fingers. You can enter the frame in this pose. Hold it for 0.35 seconds to toggle once.

**Rock 🤘** controls tracks, volume and brightness. Extend your index finger and pinky, curl your middle and ring fingers, and wait for **Rock ready**.

| Action | Rock gesture |
|---|---|
| Next / previous track | Slide your whole hand right / left about an eighth of the preview width. |
| Raise / lower volume | Move up / down with your wrist straight. |
| Raise / lower brightness | Keep your wrist in place and tilt your fingertips clockwise / counterclockwise. |

Continue moving for additional volume or brightness steps. Release the pose before moving back to keep the new level. To start a new action, briefly relax your hand or take it out of view for about a second.

Playback follows the active macOS media player, including supported background apps. Available actions depend on the player, audio output and display.

## Project Documentation

- [Animated Gesture Guide](docs/gestures/README.md) — Watch each gesture in the mirrored preview.
- [Troubleshooting](docs/troubleshooting.md) — Check permissions, tracking and gesture recognition.
- [Architecture](docs/architecture.md) — Follow a frame from camera capture to macOS input.
- [Benchmarks](docs/benchmarks.md) — Compare motion filters and preview performance.
- [Project Status](docs/progress.md) — Review the roadmap and verification history.
