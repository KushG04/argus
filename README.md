# Argus

Local hand tracking and experimental mouse control for Apple Silicon. The Tauri desktop app runs a local Python engine on demand. Custom ML is planned.

## Open Argus

Double-click Argus.app in this checkout after building. Choose Start camera for preview, then Enable mouse control only when ready. Pause control retains the preview. Stop camera releases the device. Closing the window hides it. Quit from the menu bar. Check Settings for macOS permission links, camera index, frame rate, cursor mode and shortcut presets.

The default ⌘ ⇧ G starts preview from idle and toggles mouse control during tracking. ⌘ ⇧ Esc stops the session. Verify emergency stop in preview first. An unavailable shortcut disables mouse activation. Shortcut changes require quitting and reopening.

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
ditto src-tauri/target/release/bundle/macos/Argus.app ../Argus.app
cd src-tauri
cargo test --release --locked
```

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
| Index and middle extended, move along one axis | Horizontal or vertical scroll |
| Fist, second hand or loss | Cancel and release |

For experimental physical control install with `uv sync --locked --extra mouse`. macOS requires Accessibility for input and Input Monitoring for polling Escape. Check System Settings → Privacy & Security for the launching process. Run `.venv/bin/python -m argus_engine --camera 0 --control` only in a safe test workspace. Press Space to arm. Test Escape first before trying clicks. Restart and verify drag release over an empty canvas by removing your hand. Confirm the camera indicator turns off after quitting.

**Unverified on live hardware.** Escape is polled independently of vision in control mode. Focus changes can take Space away from the preview. A forced kill of the input worker itself cannot guarantee release. Primary display only. Timing, double-click interpretation, scroll direction, hand size and gesture thresholds need physical testing. Avoid sensitive applications.

## Verification

```sh
.venv/bin/python -m pytest -q
curl -fsSL https://storage.googleapis.com/mediapipe-assets/right_hands.jpg -o right_hands.jpg
ARGUS_TEST_IMAGE=right_hands.jpg .venv/bin/python -m pytest -q
```

The optional integration test repeats one reference image ten times. It checks model loading, two-hand detection, overlay drawing and replay. It does not measure motion accuracy or webcam FPS. See [architecture](docs/architecture.md) and [phase results](docs/progress.md).
