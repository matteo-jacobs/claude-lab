#!/bin/bash
# One-time setup for the tennis coach. Run from this folder: ./setup.sh
set -e

# 1. Install uv (the Python project manager) if you don't have it yet.
if ! command -v uv >/dev/null 2>&1; then
  echo "Installing uv..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

# 2. Create the virtual environment and install the exact package versions
#    listed in pyproject.toml / uv.lock (uv also downloads Python 3.12 if needed).
uv sync

# 3. Download the pose model (about 30 MB) once.
mkdir -p models videos output
if [ ! -f models/pose_landmarker_heavy.task ]; then
  echo "Downloading the pose model..."
  curl -L -o models/pose_landmarker_heavy.task \
    https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/latest/pose_landmarker_heavy.task
fi

# 4. The person detector used by pro_pose.py for wide stadium clips (about 23 MB).
if [ ! -f models/efficientdet_lite2.tflite ]; then
  echo "Downloading the person detector..."
  curl -L -o models/efficientdet_lite2.tflite \
    https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite2/float32/latest/efficientdet_lite2.tflite
fi

echo "All set. Put a video in videos/ and run: uv run pose_overlay.py videos/<your-video>.mov"
