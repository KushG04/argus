# Argus conventions

Use Python 3.12 and uv in engine. Keep uv.lock current. Run `.venv/bin/python -m pytest -q` there and follow README for model verification. Update docs/progress.md after milestones.

Keep capture, recognition and OS effects separate. Use monotonic milliseconds. Keep only the newest frame. Never treat handedness probability as gesture confidence. Replay and tests must never touch real input or start a webcam. Require explicit activation, cancel ambiguous gestures, and release held input on every shutdown or failure path. Never commit recordings, models or user data.
