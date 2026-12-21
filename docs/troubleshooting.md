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

## Missed taps

Start in preview. Point steadily, tap thumb to index, then separate and return to pointing. Try a slightly slower tap if a quick tap falls between camera frames.

- **Index contact** followed by **Left click** means the tap completed. Check the simulated target in preview before enabling control.
- **Cancelled - slow release** means the index did not return to pointing within 260 ms after opening. Straighten it as you separate your fingers.
- **Cancelled - unclear tap** means a very short contact lacked a clear approach or release. Try a slightly slower tap. For **held too long**, release within 550 ms.
- **Cancelled - hand moved** means the palm moved away from the locked target. Keep the palm steady and move the thumb.
- **Cancelled - pose changed** means Argus saw another gesture before pointing resumed. Keep the other fingers relaxed. For a middle-finger click, keep the middle fingertip clear of the curled fingers and move the index away from the thumb.
- After **Index contact**, a brief **index curl** is accepted. Separate the fingers and return to pointing to finish the click. If the pose switches straight to **fist**, bring the thumb toward the index while keeping the fingertip outside the palm. If ordinary taps consistently miss, repeat the pinch and release steps in calibration.

## Dock clicks

Stop and restart the camera after the tracking update. In preview, compare a slow sideways sweep through the middle with one along the bottom guide. Watch for pauses in the simulated cursor while the thumb stays relaxed. Check for a simulated left click in both positions before enabling mouse control.

To narrow down the failure, compare a harmless button with a Dock icon while control is enabled. Hover until the icon name appears, tap thumb and index together, then return to pointing. Check the following observations.

- Did the pointer stay on the icon through release?
- Did the camera view show **Left click**? That label confirms Argus posted both events.
- Did the app open or come to the foreground? Record whether Dock magnification or auto-hide was enabled.

## Scrolling and cursor jumps

Keep the same two fingers extended during a swipe and the return stroke. Pause about a quarter second before moving back. Reversing immediately scrolls the other way. A quick flick followed by a steady hold adds momentum. Return to a clear pointing pose for about a tenth of a second to move the cursor again.

If the cursor jumps, watch the pose label for a change from scrolling to pointing. Keep the hand in view and try recalibrating at a comfortable reach. See [calibration](../README.md#calibrate-motion) and [scrolling](../README.md#scrolling).

## System gestures

Wait for **Palm ready** or **Fist ready** before moving. Return to pointing after scrolling or dragging, then start with a fresh pose. If the camera is in preview, the command is only simulated. For desktop switching, create a second Space in Mission Control and check Control–Left and Control–Right on the keyboard. If **Apps not visible** appears, Argus could not identify the launcher panel. Close it manually with Escape. The close gesture does not send Escape to the foreground app.

## App switcher

Start with a closed fist and wait for **Fist ready**. Swipe right for **Next app** or left for **Previous app**. Once the switcher opens, keep the fist closed and move sideways in smaller increments. Moving back changes the selection, so there is no need to return to center. Open your palm for about a tenth of a second to select.

If you see **Switch cancelled**, try again with one hand fully in view. Tracking loss, a second hand, pausing control or three seconds without a step cancels the switch. Avoid typing while Argus holds Command. Use the emergency stop if you need to end control.

## Media controls

Practice in preview first. Check the pose label, then look for the action label. In live mode the action label means Argus sent a key event. Check the player or system setting for the result.

| Symptom | What to try |
|---|---|
| No **Play / pause** | Spread thumb and pinky, fold the other three fingers and keep **shaka** visible for 0.35 seconds. You can start in that pose. A peace sign scrolls. |
| Playback toggled once and will not toggle again | Show a different pose for about 0.2 seconds or take your hand fully out of view for about a second. Then make Shaka again. |
| **Rock ready** never appears | Extend index and pinky, curl middle and ring fingers, and pause briefly. Keep your wrist and knuckles visible. |
| A track change adjusts brightness | Move the wrist and fingertips sideways together. Keep your fingers pointing up. A wrist pivot adjusts brightness. |
| A level changes back as you reset | Release rock before returning to your starting position. For volume, move vertically. For brightness, pivot at the wrist. |
| Correct action label but no response | Confirm control is enabled. Try the matching keyboard media key with the same player, audio output or display. Check which player is active if multiple apps are open. |

See the [current mappings](../README.md#media-controls) for all seven media actions.
