# Animated Gesture Guide

Choose **Start camera** to practice in preview. Follow one panel at a time with one hand. The arrows show the direction to move in the mirrored preview. The dot marks your wrist. Some movements are slowed down so you can see each step.

[Pointer](#pointer-and-scrolling) · [Clicks](#clicks-and-dragging) · [Apps](#launcher-and-app-switcher) · [Palm](#palm-swipes) · [Fist](#fist-swipes) · [Media](#media-controls) · [Pointer And Scrolling](../../README.md#pointer-and-scrolling)

## Pointer And Scrolling

![Point with your index finger. Flick and hold for momentum. Move a pair of extended fingers vertically or horizontally.](scroll.gif)

Both finger pairs work on both axes. Use index and middle or middle and ring. To repeat a scroll, pause for a quarter second before moving your fingers back. Return to pointing to stop momentum.

## Clicks And Dragging

![Tap the thumb to the index for a left click or to the middle finger for a right click. Repeat the index tap for a double-click or hold it while moving to drag.](clicks.gif)

The gold dot between fingers marks contact. Return to pointing after each tap. For a double-click, finish the second tap within 0.35 seconds of the first. For a drag, hold the pinch for at least 0.35 seconds before moving, then release to drop.

## Launcher And App Switcher

![Close a palm into a fist to open Apps. Reverse the gesture to dismiss it. Swipe a fist horizontally to open the app switcher, move to choose and open your palm to select.](apps.gif)

Wait for **Palm ready** or **Fist ready**. Change shape in place for the Apps launcher. For the ⌘Tab switcher, swipe sideways with a fist. Once it opens, move your fist in either direction without recentering. Open your palm to select. Three seconds without a step cancels the switch.

## Palm Swipes

![Swipe an open palm left for the desktop on the right, right for the desktop on the left, up for Mission Control or down for App Exposé.](palm.gif)

The desktop moves opposite your swipe. Keep your fingers spread throughout the movement.

## Fist Swipes

![Swipe a fist left for the previous app, right for the next app, up to toggle fullscreen or down to minimize the active window.](fist.gif)

App selection follows your hand. For vertical swipes, start with the switcher closed.

## Media Controls

![Shaka extends the thumb and pinky to toggle playback. Rock extends the index and pinky to prepare for media adjustments.](playback.gif)

**Shaka** toggles play/pause once after 0.35 seconds. Relax your hand before repeating. **Rock** waits for movement. Watch for **Rock ready** before starting.

![With rock, slide left or right for previous or next track. Move down or up for volume. Rotate counterclockwise or clockwise for brightness.](rock.gif)

Watch the wrist dot. Move your whole hand for tracks and volume. For brightness, keep the wrist still and tilt your fingertips like a clock hand. Release rock before moving back to keep the new level.

[Check Gestures In Preview](../../README.md#check-gestures-in-preview) · [Troubleshooting](../troubleshooting.md)

## Regenerate The Illustrations

The GIFs are drawn locally from [render.py](render.py) without camera footage. From the repository root after completing [Setup](../../README.md#setup), run the following command.

```sh
engine/.venv/bin/python docs/gestures/render.py
```

The renderer uses Pillow and prefers Arial Bold or DejaVu Sans Bold. Rendering replaces the seven GIFs in this folder.
