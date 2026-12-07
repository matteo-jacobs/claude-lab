"""Step 1 of the tennis coach: draw your skeleton on a video.

Usage:
    uv run pose_overlay.py videos/forehand.mov

What it does, in plain words:
    1. Opens your video with OpenCV and reads it one frame (one picture) at a time.
    2. Gives each frame to MediaPipe's Pose Landmarker, which finds 33 body
       points ("landmarks"): shoulders, elbows, wrists, hips, knees, ankles...
    3. Draws those points and the lines between them on the frame.
    4. Saves everything as a new video in output/, plus a CSV with the raw
       landmark positions (in pixels) so step 2 can measure your strokes.
"""

import argparse
import csv
import sys
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions
from mediapipe.tasks.python import vision

MODEL_PATH = Path(__file__).parent / "models" / "pose_landmarker_heavy.task"
OUTPUT_DIR = Path(__file__).parent / "output"

# The landmark numbers MediaPipe uses for the body parts we care about.
# Full list: https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker
LANDMARK_NAMES = {
    11: "left_shoulder", 12: "right_shoulder",
    13: "left_elbow", 14: "right_elbow",
    15: "left_wrist", 16: "right_wrist",
    23: "left_hip", 24: "right_hip",
    25: "left_knee", 26: "right_knee",
    27: "left_ankle", 28: "right_ankle",
}

# Pairs of landmarks to join with a line, so the dots look like a skeleton.
BONES = [
    (11, 12), (11, 13), (13, 15), (12, 14), (14, 16),  # shoulders and arms
    (11, 23), (12, 24), (23, 24),                      # torso
    (23, 25), (25, 27), (24, 26), (26, 28),            # legs
]


def draw_skeleton(frame, landmarks):
    """Draw bones (lines) and joints (dots) on one frame."""
    height, width = frame.shape[:2]
    # MediaPipe gives positions from 0 to 1, so multiply by the frame size
    # to get pixel positions.
    points = {i: (int(lm.x * width), int(lm.y * height)) for i, lm in enumerate(landmarks)}
    for a, b in BONES:
        cv2.line(frame, points[a], points[b], (255, 255, 255), 3)
    for i in LANDMARK_NAMES:
        cv2.circle(frame, points[i], 6, (0, 200, 255), -1)


def main():
    parser = argparse.ArgumentParser(description="Draw a pose skeleton on a tennis video.")
    parser.add_argument("video", type=Path, help="path to your video file")
    args = parser.parse_args()

    if not MODEL_PATH.exists():
        sys.exit(f"Model not found at {MODEL_PATH}. Run ./setup.sh first.")
    if not args.video.exists():
        sys.exit(f"Video not found: {args.video}")

    capture = cv2.VideoCapture(str(args.video))
    fps = capture.get(cv2.CAP_PROP_FPS) or 30
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))

    OUTPUT_DIR.mkdir(exist_ok=True)
    out_video = OUTPUT_DIR / f"{args.video.stem}_skeleton.mp4"
    out_csv = OUTPUT_DIR / f"{args.video.stem}_landmarks.csv"
    writer = cv2.VideoWriter(str(out_video), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))

    # VIDEO mode tells MediaPipe the frames come in order, so it can follow
    # your body from one frame to the next instead of searching from scratch.
    options = vision.PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(MODEL_PATH)),
        running_mode=vision.RunningMode.VIDEO,
        num_poses=1,
    )

    frames, found = 0, 0
    with vision.PoseLandmarker.create_from_options(options) as landmarker, open(out_csv, "w", newline="") as f:
        rows = csv.writer(f)
        header = ["frame", "time_s"]
        for name in LANDMARK_NAMES.values():
            header += [f"{name}_x", f"{name}_y", f"{name}_visibility"]
        # x and y are saved in pixels (not 0 to 1), so a distance across the
        # frame and a distance up the frame mean the same thing in step 2.
        rows.writerow(header)

        while True:
            ok, frame = capture.read()
            if not ok:
                break  # end of the video
            timestamp_ms = int(frames * 1000 / fps)

            # OpenCV stores colours as BGR, MediaPipe expects RGB.
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            result = landmarker.detect_for_video(image, timestamp_ms)

            if result.pose_landmarks:
                found += 1
                landmarks = result.pose_landmarks[0]
                draw_skeleton(frame, landmarks)
                row = [frames, round(timestamp_ms / 1000, 3)]
                for i in LANDMARK_NAMES:
                    lm = landmarks[i]
                    row += [round(lm.x * width, 1), round(lm.y * height, 1), round(lm.visibility, 3)]
                rows.writerow(row)

            writer.write(frame)
            frames += 1
            if frames % 30 == 0:
                print(f"  processed {frames} frames...", end="\r")

    capture.release()
    writer.release()

    if frames == 0:
        sys.exit("Could not read any frames. Is the file a normal video (.mov or .mp4)?")
    print(f"\nDone: found your body in {found} of {frames} frames ({found / frames:.0%}).")
    print(f"Skeleton video: {out_video}")
    print(f"Landmark data:  {out_csv}")
    if found / frames < 0.8:
        print("Tip: under 80% means the camera may be too far, too dark, or you're out of frame.")


if __name__ == "__main__":
    main()
