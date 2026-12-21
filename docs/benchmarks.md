# Motion filter comparison

From engine run `.venv/bin/python -m argus_engine.benchmark`. This uses a seeded synthetic 30 FPS trajectory, 90 stationary samples then 90 after a half-frame jump, with independent Gaussian noise (σ 0.006). Each filter sees the same points. Times exclude camera, inference and OS effects.

| Filter | Jitter | RMSE | 90% response ms | Overshoot | Acquisition ms | Roughness | Median µs/update |
|---|---:|---:|---:|---:|---:|---:|---:|
| Raw | .00557 | .00566 | 0 | .01743 | 0 | .02314 | 0.71 |
| EMA | .00264 | .01974 | 133 | .00772 | 200 | .00698 | .71 |
| Kalman | .00481 | .00773 | 33 | .04799 | 133 | .01565 | 5.08 |
| One Euro | .00184 | .00221 | 0 | .00607 | 0 | .00805 | 4.96 |

Jitter is horizontal standard deviation after 15 warmup frames. RMSE covers both normalized coordinates. Overshoot is peak horizontal excess including noise. Acquisition starts at the first of three frames within .02 horizontally. Roughness is mean second-difference magnitude per frame. Timings use 11 runs on this Apple Silicon Mac and vary with load.

Modified One Euro (1.1 Hz minimum, speed coefficient 5, separate axis response to smoothed residuals above .012) had the lowest stationary jitter and overshoot, so it is the provisional desktop default. EMA (.4) is smooth but trails the step. Kalman uses a variable-step position and velocity model and overshoots abrupt stops here. Raw has no smoothing lag. The CLI retains EMA for continuity. This synthetic step favors immediate responses and cannot predict human target acquisition or click accuracy.

Pass a consented landmark JSONL path as the final argument to benchmark recorded single-hand samples. Only timing and roughness are reported without ground truth. Use uninterrupted single-hand clips since roughness includes discontinuities.

## Continuous motion

The same benchmark command also runs four seconds of horizontal 1 Hz sinusoidal movement with amplitude .22 and Gaussian noise (seed 42, σ .003). Phase lag measures the delay of the output's 1 Hz component relative to the clean input. The original One Euro filter measured 35.8, 37.8 and 38.2 ms at 15, 30 and 60 FPS respectively. The previous revision measured 15.0, 15.5 and 15.1 ms. Independent per-axis smoothing with a 40 ms residual time constant measured 9.9, 10.8 and 10.7 ms. Stationary jitter decreased from .00194 to .00184 in the 30 FPS step test. A zero step response time means the threshold was reached on the first changed sample. None of these numbers includes camera, model, OS or display latency.

## Edge response

The slow Dock sweep uses a 1512 × 982 virtual display, 30 FPS timestamps and a horizontal step of 0.0015 of the camera width per frame. It reverses halfway through 40 samples. After five warmup frames, mean absolute horizontal tracking error divided by the step size gives an equivalent delay in frames. The recorded delay fell from about 90 ms to 15 ms near the Dock. This measures filter tracking error, not physical click latency.

From `engine/`, run `.venv/bin/python -m pytest -q tests/test_motion.py -k "dock or edge"` to check the current response and stationary jitter limits. These tests do not verify that macOS opens Dock apps.

## Desktop preview at 30 FPS

From engine, run `.venv/bin/python -m argus_engine.pipeline_benchmark right_hands.jpg` after obtaining the optional test image as described in the [verification instructions](../README.md#verification). The benchmark replaces camera capture and control commands with a paced two-hand image source and a stop signal. It runs the desktop preview path, including MediaPipe, drawing, JPEG and JSON encoding. No OS input is sent.

| Measurement | Before | Updated |
|---|---:|---:|
| Frames processed in 6 s | 179 | 180 |
| Previews encoded in 6 s | 60 | 180 |
| Median preview interval | 99.94 ms | 33.31 ms |
| p95 preview interval | 103.15 ms | 34.08 ms |
| Median wait before inference | 2 ms | 0 ms |
| p95 frame delivery to detection | 11.1 ms | 9 ms |
| Python CPU, one core = 100% | 33.1% | 35.6% |
| Python peak RSS | 172.1 MiB | 176.4 MiB |

One baseline run and one final comparison on the development Mac. Timings exclude a one-second warmup for frame counts and percentiles. CPU includes the warmup and shutdown, and RSS includes model loading. Input and detection timestamps have millisecond resolution. These short trials exclude camera hardware, desktop IPC, the webview, OS dispatch and display refresh. CPU and memory vary across runs. Preview production is not a measurement of rendered FPS.
