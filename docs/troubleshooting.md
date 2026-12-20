# Argus troubleshooting

If control behaves unexpectedly, press **⌘ ⇧ Esc** to stop the session. The alternate shortcut is **⌘ ⌥ K**. You can also choose **Stop camera** from the Argus menu bar icon. Test with a harmless window before enabling control again.

## Opening the right build

Open `Argus.app` in the project root. Closing its window hides it. Choose **Open Argus** from the menu bar to bring it back. A separate copy in Applications will not receive local rebuilds automatically.

- After a Python edit, stop and restart the camera. Pausing control keeps the old engine running.
- After a desktop edit, follow the [build instructions](../README.md#build-the-desktop-app). Quit Argus before replacing the bundle.
- If you moved the checkout, rebuild so the app can find the engine at its new path.

## Permissions after a rebuild

1. Quit other copies of Argus and open the project copy. Start camera to check Camera access.
2. Choose **Enable mouse control**. In **System Settings → Privacy & Security**, check Accessibility and Input Monitoring for Argus.
3. If both switches are on but activation still fails after a rebuild, quit Argus. The old entry may refer to a previous signature. Remove the stale Argus entry where macOS offers that option, then add the current project copy or approve the prompt when enabling again.
4. Quit and reopen Argus, then explicitly enable control again. If the dashboard reports a shortcut conflict, select the alternate shortcut set in Settings with the camera stopped and restart Argus.

## Dock clicks

**Open issue.** A pinch can click ordinary buttons while Dock icons still fail to open. Use the trackpad or mouse for Dock apps for now.

To narrow down the failure, compare a harmless button with a Dock icon while control is enabled. Hover until the icon name appears, pinch thumb and index for about 0.2 seconds, then return to pointing. Check the following observations.

- Did the pointer stay on the icon through release?
- Did the camera view show **Left click**? That label confirms Argus posted both events.
- Did the app open or come to the foreground? Record whether Dock magnification or auto-hide was enabled.

## Scrolling and cursor jumps

Keep the same two fingers extended during a swipe and the return stroke. Pause about a quarter second before moving back. Reversing immediately scrolls the other way. A quick flick followed by a steady hold adds momentum. Return to a clear pointing pose for about a tenth of a second to move the cursor again.

If the cursor jumps, watch the pose label for a change from scrolling to pointing. Keep the hand in view and try recalibrating at a comfortable reach. See [calibration](../README.md#calibrate-motion) and [scrolling](../README.md#scrolling).
