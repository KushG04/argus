# Motion filter comparison

From engine run `.venv/bin/python -m argus_engine.benchmark`. This uses a seeded synthetic 30 FPS trajectory, 90 stationary samples then 90 after a half-frame jump, with independent Gaussian noise (σ 0.006). Each filter sees the same points. Times exclude camera, inference and OS effects.

| Filter | Jitter | RMSE | 90% response ms | Overshoot | Acquisition ms | Roughness | Median µs/update |
|---|---:|---:|---:|---:|---:|---:|---:|
| Raw | .00557 | .00566 | 0 | .01743 | 0 | .02314 | 1.71 |
| EMA | .00264 | .01974 | 133 | .00772 | 200 | .00698 | .75 |
| Kalman | .00481 | .00773 | 33 | .04799 | 133 | .01565 | 9.21 |
| One Euro | .00187 | .00683 | 33 | .00615 | 66 | .00708 | 3.42 |

Jitter is horizontal standard deviation after 15 warmup frames. RMSE covers both normalized coordinates. Overshoot is peak horizontal excess including noise. Acquisition starts at the first of three frames within .02 horizontally. Roughness is mean second-difference magnitude per frame. Timings use 11 runs on this Apple Silicon Mac and vary with load.

One Euro (1.1 Hz minimum, speed coefficient 5) had the lowest stationary jitter and overshoot, so it is the provisional desktop default. EMA (.4) is smooth but trails the step. Kalman uses a variable-step position and velocity model and overshoots abrupt stops here. Raw has no smoothing lag. The CLI retains EMA for continuity. This synthetic step favors immediate responses and cannot predict human target acquisition or click accuracy.

Pass a consented landmark JSONL path as the final argument to benchmark recorded single-hand samples. Only timing and roughness are reported without ground truth. Use uninterrupted single-hand clips since roughness includes discontinuities.
