# Project Status

**Current status** — Phase 4.5 includes one-hand pointer control, calibration, the 30 FPS preview, launcher and window commands, continuous app switching and media controls. The latest user test reported the controls working after the switch to Shaka playback. See [Pointer And Scrolling](../README.md#pointer-and-scrolling) for the active mappings.

**Next** — Explore two-hand zoom and window management after this checkpoint. Today the tracker can display two hands, and a second hand cancels control. Two-hand commands and Phase 5 model work have not started.

## Roadmap

Unchecked phases include implemented features awaiting validation. The [Verification Log](#verification-log) preserves earlier experiments and test results. Later entries supersede earlier mappings.

- [x] 0 Architecture and Python workspace
- [x] 1 Capture, tracking and replay
- [ ] 2 Mouse rules, mock and live safety verification
- [ ] 3 Tauri supervisor, IPC, permissions, dashboard and shortcuts
- [ ] 4 Calibration and filter benchmarks
- [ ] 4.5 System gestures and live macOS verification
- [ ] 5 Baselines and temporal models
- [ ] 6 Gesture Studio
- [ ] 7 Native actions and profiles
- [ ] 8 HUD, voice and SDK
- [ ] 9 Packaging and release validation

## Current Verification

- Python 3.12.0 and the verified hand landmark model. The default suite passed 369 tests and skipped three image-dependent checks. With the optional reference image all 372 passed. See [Verification](../README.md#verification).
- Synthetic sequences and mocked macOS dispatch cover the gesture rules and input release paths. Live feedback applies to the development Mac. Player, display and app support can vary.
- For targeted follow-up checks, see [Dock Clicks](troubleshooting.md#dock-clicks), [App Switcher](troubleshooting.md#app-switcher) and [Media Controls](troubleshooting.md#media-controls).

## Verification Log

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

Scroll follow-up — Added middle and ring as a second scroll pair. Each pair uses its fingertip midpoint, a short settling period, axis hysteresis and bounded Quartz pixel deltas. Returning from the tucked-index pose requires a fresh point before a click. 97 tests passed with reference input. Confirmed signed scroll deltas on unposted Quartz events. Live direction and feel remain to verify in user applications.

30 FPS optimization — Added newest-frame handoff, asynchronous preview encoding, frame notifications, reduced hidden preview rate, independent-axis smoothing and stale-action cancellation. See docs/benchmarks.md for reference-image and motion measurements. The release bundle passed signature checks and was installed after quitting the previous instance. Stale Argus grants were reset after macOS reported signature mismatches. Manual consent and live webcam, UI smoothness and physical input verification remain. No Phase 5 changes.

Menu bar and Dock follow-up — Reversed horizontal and vertical scrolling for both finger pairs. Retained corner protection while allowing full vertical reach elsewhere. Absolute One Euro tracking now increases responsiveness during sustained motion near the top and bottom. In synthetic 30 FPS horizontal sweeps at those edges, mean filter delay fell from 101 to 18 ms after warm-up. This measures the filter alone. Live pointer and scroll behavior still need verification.

Dock and scroll tuning — Widened the lower One Euro response zone and added a per-axis check for small sustained steps. A 30 FPS simulated horizontal sweep with reversal at the Dock averaged 15 ms of equivalent filter delay, down from 90 ms. Both scroll pairs accept less extension, retain the pose during a relaxed hold and start after 32 ms of confirmation with sufficient travel. Dashboard labels now track scroll holds between refreshes. Reverse scrolling remains enabled on both axes. Model checksum verified and 121 tests passed with reference input. Live recognition, Dock response and scroll feel remain to verify.

Momentum scrolling — Increased direct scroll gain by 50% while retaining the 90-pixel event cap. Two rapid steps can trigger a speed-dependent glide on either axis while the same scroll pose remains visible. Decay uses frame timestamps and ends within 550 ms. Pose changes, tracking loss, long gaps and pause cancel momentum. Model checksum verified and 138 tests passed including synthetic flicks, reversals, frame-rate variation and cancellation. Physical scrolling feel remains to verify.

Desktop tracking view and shortcut — The camera fills the available panel above the metrics while calibration preserves the entire frame. The control shortcut starts the camera from idle and requests activation once on the first preview, tied to that session. The camera button and tray start remain preview-only. Vite and Tauri release builds and six Rust tests passed. Verified the signed project bundle and reopened Argus. Live camera framing, macOS grants and global keyboard dispatch remain to check.

Scroll-to-point transition — Reproduced a bottom-edge cursor jump with one misclassified frame for either pair. A break in the scroll pose now cancels momentum and discards the scroll anchor. Cursor movement and pinches resume after 95 ms of continuous pointing. Verified with synthetic dropouts, interrupted pinches, both cursor modes and both scroll pairs. Model checksum verified and 146 tests passed with reference input. Live gesture feel remains to verify.

Dock clicks and repeated scrolling — Hold the hover target earlier during pinch approach in the bottom 12% of the screen. Separate left down and up by 35 ms there, including event timestamps, with release in a finally block. After a substantial scroll and a 150–1000 ms pause, silently retrace the previous stroke on either axis. Immediate reversals and motion past the starting point still scroll. Model checksum verified and 159 tests passed using synthetic hands, reference input and mocked Quartz dispatch. Live feedback confirmed smoother repeated scrolling. Opening apps in the Dock with a pinch still fails despite the longer hold. Next, check whether the click indicator appears over a Dock icon and whether the pointer stays on that icon through release.

Lower-screen tracking — Reverted the Dock-specific Accessibility press path after reports of missed clicks across the screen. Restored Quartz click dispatch and the previous dependency set. Reproduced intermittent movement in a synthetic 30 FPS pointing sweep with small thumb-gap changes. Over 60 acquired frames the previous hold allowed 60 center updates and 31 near the bottom. A uniform 100 ms pinch hold that requires separation before rearming yielded 60 updates in both locations. The click label is centered horizontally to avoid preview cropping. Model checksum verified and 166 tests passed with the reference image, including mock Quartz dispatch after motion. The cause of the live click failures remains unconfirmed.

Phase 4 tap recognition — Added short taps using approach, contact and release evidence, a curled-index check, pointer stabilization for index and middle pinches and visible feedback for contact, click, drag and cancellation. The drag threshold remains 350 ms plus movement. Verified the model checksum and passed 191 tests with the reference image, including synthetic taps, fist cancellation, tracking loss, target locking, drag release and rendered labels. Live tap reliability and Dock behavior remain to verify. Phase 5 has not started.

Intent-based cursor stabilization — A settled pointer and a closing pinch now hold the last displayed target before contact. Opening the fingers, moving away or stalling releases the approach hold. No button detection or snapping. Synthetic tests cover absolute and relative control at 15, 30 and 60 FPS, ordinary hovering, fast movement, cancellation and drag takeover. The model checksum and 204 tests passed with reference input. Live feel and Dock clicks remain to verify.

Click versus drag — Reproduced a false drag with a stationary palm and a curling fingertip during a 429 ms pinch. The same synthetic sequence now emits one left click. Added whole-hand displacement confirmation for drag initiation and checks for finger curl, momentary motion, reversal and opening contact. Model checksum verified and 210 tests passed with the reference image. Live click and drag feel remain to verify.

Click release follow-up — Reproduced a missed tap after four 33 ms opening frames. Increased the return-to-point window from 130 to 220 ms and allowed a clearly separated curled index to straighten after thumb release. A click still requires pointing. Cancellation feedback now gives a reason for 1.6 seconds or until the next gesture. Model checksum verified and 218 tests passed with reference input. The specific cause on the user's live session remains unconfirmed.

Pinch timing and finger selection — Increased the return-to-point allowance from 220 to 260 ms and the upper click duration from 500 to 550 ms. Drag timing stays at 350 ms with confirmed hand movement. Added curled middle-finger recognition and stricter handling of clustered fingertips. A clearly stronger contact can distinguish an index pinch from a nearby middle fingertip or vice versa. Model checksum verified and 226 tests passed with reference input. Live accuracy remains to verify.

Index pinch continuity — Reproduced an index pinch cancelling as a fist during a deep curl. An established left pinch can now survive up to 220 ms of visible, distinct folded index contact, with no movement or drag initiation during the fold. A release to pointing completes the tap. Sustained closure, conflicting tips and lost tracking cancel it. The model checksum and 235 tests passed with the reference image. Live testing remains.

Click calibration — Replaced the held-pinch calibration sample with three point–tap–release cycles. Calibration uses the same depth weighting as live recognition. A distinct tucked index with continued contact can remain curled through the click window. The drag rules and middle-finger right-click mapping are unchanged. Model checksum verified and 240 tests passed with reference input. Live accuracy awaits a new profile calibration.

Phase 4.5 — Added palm and fist launcher transitions, left and right desktop swipes, Mission Control and Show Desktop. Preview shows ready indicators and simulated actions. Verified the model checksum and passed 273 Python tests including mock macOS dispatch and synthetic 15, 30 and 60 FPS swipes. Real launcher visibility, shortcut delivery and live gesture timing are pending verification. No desktop rebuild needed for the commands.

Phase 4.5 gesture corrections — Live feedback confirmed that Apps opened and the first Escape returned to Spotlight. Added a second targeted Escape if the same process still has a visible panel. Reversed horizontal palm swipes and mapped down to Control–Down for App Exposé, matching the development Mac’s trackpad preference. Model checksum verified and 275 tests passed with the reference image. Live dismissal and swipe behavior still need verification.

Fist window controls — Added next and previous running app, minimize and toggle fullscreen gestures. Horizontal app cycling follows the reversed swipe convention and uses alphabetical order. Model checksum verified and 296 Python tests passed, including synthetic swipes at three frame rates, direction changes, app wraparound, skipped helpers, drag exclusion and mocked key events. Live app activation and window behavior remain to verify.

Native app switching — Replaced alphabetical app activation with a held Command and paired Tab events. Fist right advances, fist left goes back, recentering permits another step and an open palm selects. Palm desktop directions are unchanged. Verified model checksum and 305 tests with the reference image, including cancellation, timeout and mocked modifier cleanup. Native switcher behavior still needs live verification.

Continuous app switching — After the opening swipe, moving a closed fist right or left advances or backs up without recentering. Verified the model checksum and all 309 tests with the reference image, including direction changes at three frame rates, jitter, pose interruptions and stopping after fast movement. Live macOS testing remains pending.

Rock media controls — Added play/pause, next and previous track, system volume and display brightness with preview feedback. One pose selects one function, with repeated steps for volume and brightness. Verified the model checksum, uv lock and 349 tests including the reference image. Checked all seven native key pairs with event delivery mocked. Live camera recognition, player response and display support still need hands-on verification.

Rock tuning — Entry motion now settles before recognition. A sustained empty view rearms playback without requiring a pointer pose. Shorter horizontal swipes and smaller wrist rotations use wrist travel to distinguish intent. Brightness thresholds are unchanged. Verified the model checksum and 355 tests with the reference image, including direct entry at three frame rates, leaving and returning, short swipes and wrist pivots. Live testing remains pending.

Peace sign playback — A stationary wide V toggles playback once after 450 ms. Moving two fingers continues to scroll. Rock waits indefinitely for motion, with vertical volume steps, wrist rotation for brightness and unchanged track swipes. Verified the model checksum and 361 tests including the reference image, direct entry, interrupted holds, scroll pauses and alternating media gestures. Live responsiveness remains to be checked.

Fist to peace sign — Play/pause requires Fist ready followed by a steady wide V for 150 ms. A standalone V scrolls. Verified the model checksum and all 366 tests with the reference image, including repeated toggles, interrupted transitions, launcher dismissal and scroll pauses. Live camera testing remains pending.

Shaka playback — Replaced fist-to-peace with a direct 350 ms Shaka hold. Verified the model checksum and 372 tests including the reference image, moving entry, scroll transitions, release and reentry. Live recognition and player response remain to be checked.

Animated gesture guide — Added seven looping GIFs and a local Pillow renderer for the [Animated Gesture Guide](gestures/README.md). The illustrations use the current mirrored controls and contain no camera footage.

Menu bar mode — Added optional accessory startup and close behavior, a hidden-window shortcut that stops the camera, and four settings sections. Seven Rust tests and the desktop build passed. Verified the signed project bundle launches in accessory mode with an isolated profile and no engine. Manual checks remain for the live shortcut and window transitions.

Launch at login — Added an opt-in macOS Login Items switch, approval guidance and a Finder shortcut for identifying the running bundle during permission recovery. Verified the signed project copy reopened and links ServiceManagement. Eight Rust and 372 Python tests passed. Actual login and fresh system grants require user approval and remain unverified.

Local signing and menu bar visibility — Verified two different builds against the same bundle identifier and local signing certificate. Added a persistent menu item name and a refresh button in General settings. The user confirmed that enabling ChatGPT in macOS Menu Bar settings restored Argus, and Control Center logged the unblock. Permission retention across updates remains unverified. Eight Rust tests, 372 Python tests and the model checksum passed.
