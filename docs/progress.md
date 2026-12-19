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
