# Motion filter comparison

From engine run `.venv/bin/python -m argus_engine.benchmark`. This uses a seeded synthetic 30 FPS trajectory, 90 stationary samples then 90 after a half-frame jump, with independent Gaussian noise (σ 0.006). Each filter sees the same points. Times exclude camera, inference and OS effects.

| Filter | Jitter | RMSE | 90% response ms | Overshoot | Acquisition ms | Roughness | Median µs/update |
|---|---:|---:|---:|---:|---:|---:|---:|
| Raw | .00557 | .00566 | 0 | .01743 | 0 | .02314 | 0.71 |
| EMA | .00264 | .01974 | 133 | .00772 | 200 | .00698 | .75 |
| Kalman | .00481 | .00773 | 33 | .04799 | 133 | .01565 | 5.12 |
| One Euro | .00194 | .00240 | 0 | .00615 | 0 | .00837 | 2.88 |

Jitter is horizontal standard deviation after 15 warmup frames. RMSE covers both normalized coordinates. Overshoot is peak horizontal excess including noise. Acquisition starts at the first of three frames within .02 horizontally. Roughness is mean second-difference magnitude per frame. Timings use 11 runs on this Apple Silicon Mac and vary with load.

Modified One Euro (1.1 Hz minimum, speed coefficient 5, additional response to residuals above .015) had the lowest stationary jitter and overshoot, so it is the provisional desktop default. EMA (.4) is smooth but trails the step. Kalman uses a variable-step position and velocity model and overshoots abrupt stops here. Raw has no smoothing lag. The CLI retains EMA for continuity. This synthetic step favors immediate responses and cannot predict human target acquisition or click accuracy.

Pass a consented landmark JSONL path as the final argument to benchmark recorded single-hand samples. Only timing and roughness are reported without ground truth. Use uninterrupted single-hand clips since roughness includes discontinuities.

## Continuous motion

The same benchmark command also runs four seconds of horizontal 1 Hz sinusoidal movement with amplitude .22 and Gaussian noise (seed 42, σ .003). Phase lag measures the delay of the output's 1 Hz component relative to the clean input. The original One Euro filter measured 35.8, 37.8 and 38.2 ms at 15, 30 and 60 FPS respectively. The modified filter measured 15.0, 15.5 and 15.1 ms. Stationary jitter in the 30 FPS step test increased from .00187 to .00194. A zero step response time means the threshold was reached on the first changed sample. None of these numbers includes camera, model, OS or display latency.
