# Roadmap

- [x] 0 Architecture and Python workspace
- [x] 1 Capture, tracking and replay
- [ ] 2 Mouse rules, mock and live safety verification
- [ ] 3 Tauri supervisor, IPC, permissions, dashboard and shortcuts
- [ ] 4 Calibration and filter benchmarks
- [ ] 5 Baselines and temporal models
- [ ] 6 Gesture Studio
- [ ] 7 Native actions and profiles
- [ ] 8 HUD, voice and SDK
- [ ] 9 Packaging and release validation

## Verification log

0 — Empty main branch, macOS 26.6 arm64, Python 3.12.0, uv 0.13.15, Node 24 and Xcode available. Cargo missing. engine/pyproject.toml and uv.lock synced successfully. OpenCV Contrib supplies cv2. See README for reproduction.

1 — engine/argus_engine/{tracking,vision,__main__}.py and tests/test_tracking.py. Three tests passed with Google's two-hand image. Fixed an ID swap during synthetic crossing by initializing velocity from the first observed displacement. Live capture, device recovery, real crossing and preview window behavior remain unverified.

2 — engine/argus_engine/{mouse,platform_mac}.py, CLI and tests/test_mouse.py. 17 tests total passed with the image enabled. PyAutoGUI and Quartz imported. No physical inputs dispatched. Next run README hardware checks before promoting control mode. Outstanding work includes confidence calibration, palm activation, active-app cancellation, independent recovery from input-worker death and native global shortcuts. No production build or speed claims.

3 — Desktop development build available. desktop/main.tsx, style.css and src-tauri implement dashboard, preview, settings, permission links, menu bar, two shortcut presets and hide/reopen. engine/argus_engine/desktop.py adds supervised streaming and platform_mac.py adds a readiness handshake. 21 Python tests passed including tests/test_desktop.py with a reference image. One Rust validation test passed. TypeScript, Vite and Tauri release bundle succeeded. macOS launched the app and the process stayed running. Window inspection timed out. Verify dashboard rendering, actual camera authorization, shortcut registration, pause, tray reopening, emergency release and quit on hardware using README. Login launch, full permission status, listening mode and standalone engine packaging remain open.

4 — Motion and calibration implementation. engine/argus_engine/{motion,calibration,benchmark}.py, mouse and desktop worker support variable-step Kalman, One Euro, EMA and raw input. desktop/Motion.tsx and src-tauri/src/profiles.rs add three motion profiles, settings migration and guided calibration. Preview simulates actions locally. See README and docs/benchmarks.md. All 28 Python tests including image integration and calibration activation isolation, plus two Rust tests passed. The neutral sample is stored for reference only. Live usability, calibration repeatability, physical input recovery and hardware latency remain to verify before custom ML work.
The TypeScript and Tauri release builds passed. The project-root app executable matches the new bundle.

Desktop permissions — Enable Mouse Control requests missing Accessibility and Input Monitoring access through macOS. The app remains in preview until another explicit activation. Settings checks the app on focus. The worker verifies its own access before dispatch and reports failures separately. Local ad hoc signing enabled after the previous bundle failed verification. The rebuilt project copy passed strict codesign verification. 40 Python tests and 3 Rust tests passed with simulated permissions. Live consent prompts and the user's actual permission state remain unverified.

Permission refresh — Tracking and Settings now share the same native permission snapshot. A negative activation check is confirmed before prompting. Granting permission clears the warning without activating input. Rebuilt and verified the signed project app. 40 Python tests and four Rust tests passed, including simulated changes in authorization. The reported live failure could not be reproduced here. Quit and reopen the updated app to verify.

Live permission diagnosis — macOS TCC logged mismatched code requirements for the previous running bundle and for the current ad hoc build. Camera, Accessibility and ListenEvent were affected. The update helper verifies signatures and refuses to overwrite an active instance. No new app build is necessary for this change.

Live pointer follow-up — Gesture-generated movement could reach a PyAutoGUI fail-safe corner. The macOS adapter now checks the manual fail-safe and posts motion and drag events directly through Quartz, avoiding PyAutoGUI's 10 ms catch-up sleep. It reserves 4 points at top/left and 12 at bottom/right. A corner stop can still release held input. 54 Python tests passed with the reference image, including simulated 60-second sweeps in both movement modes. No physical input was dispatched. Cursor visibility and perceived lag still need live confirmation.

Mouse worker visibility — The spawned macOS controller now sets its own AppKit activation policy to prohibited before loading PyAutoGUI. A separate helper reported policy 2 after imports. 56 Python tests passed, including mock left and right click dispatch on release. Live gestures and Dock appearance during a full camera session still need user verification.

Click and cursor follow-up — Reproduced missed clicks with synthetic depth error, curled index contact and a two-finger release. Updated pinch classification and added a brief target hold during pinch approach. Quartz now posts paired mouse events with explicit click counts. The active camera overlay indicates a dispatched click. Modified One Euro smoothing reduced 30 FPS synthetic sweep lag from 37.8 to 15.5 ms with a small jitter increase. See benchmarks.md. 72 tests passed including the reference image and mocked Quartz calls. Verify real button response and cursor feel on the Mac. No desktop rebuild needed.

Edge response — Absolute mapping keeps central motion linear and adds progressive gain toward the edges. At 1.5× the bottom now takes 68% of the prior downward reach from center. Preview guides show the active region. Filter history is constrained at saturation, and the macOS adapter eases into the existing corner safety margin. 84 tests passed with the reference image, including monotonicity, edge reversal, cross-axis motion, click and drag tests. Camera clipping is a hypothesis pending live verification. Check a downward sweep to the lower guide and back with the wrist in frame.
