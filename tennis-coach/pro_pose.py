"""Pose tracking for wide broadcast/stadium clips, where players are small.

Usage:
    uv run pro_pose.py videos/pro/alcaraz_01.webm

Writes output/<name>_near_landmarks.csv and output/<name>_far_landmarks.csv
(same format as pose_overlay.py), one per player, ready for find_strokes.py.

Why a separate script? pose_overlay.py hands the whole frame to the pose
model. That works when you fill the frame, but in a stadium shot each player
is a tiny part of a 4K picture and the model often misses them. So we use a
classic computer-vision trick: DETECT, then ZOOM, then TRACK.
    1. Detect: an object detector finds every person in the frame (players,
       ball kids, umpire, crowd). It runs on overlapping tiles because small
       people are easier to spot in a cut-out than in the whole 4K frame.
    2. Pick the players: the tallest person on each side of the net. Ball kids,
       line judges and the umpire are smaller or further back.
    3. Zoom: cut out a square around each player and run the pose model on that.
    4. Track: next frame, cut out around where the player was last time.
       Only run the slow detector again every so often, or if we lose them.
"""

import argparse
import csv
import json
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

from pose_overlay import LANDMARK_NAMES

HERE = Path(__file__).parent
POSE_MODEL = HERE / "models" / "pose_landmarker_heavy.task"
DETECT_MODEL = HERE / "models" / "efficientdet_lite2.tflite"
REDETECT_EVERY = 15  # processed frames between detector runs


def court_colored(frame, x, y):
    """Is the ground at (x, y) a saturated blue/green court colour (not crowd or wall)?"""
    h, w = frame.shape[:2]
    patch = frame[min(h - 1, max(0, y)):min(h, y + 12), max(0, x - 10):min(w, x + 10)]
    if patch.size == 0:
        return False
    hue, sat, val = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV).reshape(-1, 3).mean(axis=0)
    return 35 <= hue <= 130 and sat > 60 and val > 60


def detect_people(detector, frame):
    """Find people on overlapping tiles. Returns boxes (x, y, w, h) in full-frame pixels."""
    H, W = frame.shape[:2]
    tw, th = int(W / 2.4), int(H / 1.6)
    boxes = []
    for ty in range(2):
        for tx in range(3):
            x0, y0 = int(tx * (W - tw) / 2), int(ty * (H - th))
            tile = cv2.cvtColor(frame[y0:y0 + th, x0:x0 + tw], cv2.COLOR_BGR2RGB)
            for d in detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=tile)).detections:
                b = d.bounding_box
                boxes.append((x0 + b.origin_x, y0 + b.origin_y, b.width, b.height))
    # Keep people standing on the court, taller than wide.
    keep = [b for b in boxes if b[3] > 1.2 * b[2] and court_colored(frame, b[0] + b[2] // 2, b[1] + b[3] + 4)]
    # Merge duplicates from overlapping tiles.
    merged = []
    for b in sorted(keep, key=lambda b: -b[3]):
        cx, cy = b[0] + b[2] / 2, b[1] + b[3] / 2
        if all(abs(cx - (m[0] + m[2] / 2)) > m[2] / 2 or abs(cy - (m[1] + m[3] / 2)) > m[3] / 2 for m in merged):
            merged.append(b)
    return merged


def pick_players(history, frame_height):
    """Choose the two players: the tallest person in the near half, and in the far half.

    Players are the people closest to the camera on each side of the net, so they look
    tallest. Ball kids, line judges and the umpire are smaller or further back. People cut
    off by the bottom of the picture are spectators, so we skip them.
    """
    boxes = [b for boxes in history for b in boxes if b[1] + b[3] < 0.97 * frame_height]
    mid = 0.55 * frame_height
    near = [b for b in boxes if b[1] + b[3] > mid]
    far = [b for b in boxes if b[1] + b[3] <= mid]
    players = []
    for group in (near, far):
        if group:
            b = max(group, key=lambda b: b[3])
            players.append((np.array([b[0] + b[2] / 2, b[1] + b[3] / 2]), b[3]))
    return players


def main():
    parser = argparse.ArgumentParser(description="Track both players' poses in a wide tennis clip.")
    parser.add_argument("video", type=Path)
    parser.add_argument("--step", type=int, default=2, help="analyse every Nth frame (2 = 30 fps from 60 fps)")
    args = parser.parse_args()

    def read_frames():
        """Yield every step-th frame. 4K frames are big, so we never keep them all in memory."""
        cap = cv2.VideoCapture(str(args.video))
        i = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if i % args.step == 0:
                yield frame
            i += 1
        cap.release()

    cap = cv2.VideoCapture(str(args.video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    cap.release()

    detector = vision.ObjectDetector.create_from_options(vision.ObjectDetectorOptions(
        base_options=BaseOptions(model_asset_path=str(DETECT_MODEL)),
        score_threshold=0.25, category_allowlist=["person"], max_results=60))
    pose = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(POSE_MODEL)), running_mode=vision.RunningMode.IMAGE))

    # 1 and 2: detect over the first second and pick the two players.
    sample = [detect_people(detector, f) for k, f in zip(range(30), read_frames()) if k % 6 == 0]
    if not sample:
        raise SystemExit("Could not read the video.")
    first = next(read_frames())
    picked = pick_players(sample, first.shape[0])
    if not picked:
        raise SystemExit("No players found on court.")
    players = [c for c, _ in picked]
    sizes = [h for _, h in picked]

    out_rows = {name: [] for name in ("near", "far")[:len(players)]}
    lost = [0] * len(players)
    shirt = {name: [] for name in out_rows}  # shirt colours, to tell the two players apart later
    still = None
    total = 0
    for n, frame in enumerate(read_frames()):
        total += 1
        if any(l in (1, 6, 16) or (l and l % 15 == 0) for l in lost):  # retry soon, then less often
            # Lost someone (fast movement or the camera panned): look for them again,
            # using the same rule as at the start (tallest person on their side of the net).
            for i, (c, h) in enumerate(pick_players([detect_people(detector, frame)], frame.shape[0])):
                if i < len(players) and lost[i]:
                    players[i], sizes[i] = c, h
        elif n and n % REDETECT_EVERY == 0:
            boxes = detect_people(detector, frame)
            for i, c in enumerate(players):  # snap each player to the closest detection
                near = min(boxes, key=lambda b: np.hypot(b[0] + b[2] / 2 - c[0], b[1] + b[3] / 2 - c[1]), default=None)
                if near and np.hypot(near[0] + near[2] / 2 - c[0], near[1] + near[3] / 2 - c[1]) < 2 * sizes[i]:
                    players[i] = np.array([near[0] + near[2] / 2, near[1] + near[3] / 2])
                    sizes[i] = near[3]
        H, W = frame.shape[:2]
        for i, name in enumerate(out_rows):
            # 3: zoom. A square crop, 2.2x the player's height, around their centre.
            half = int(1.1 * max(sizes[i], 120))
            cx, cy = int(players[i][0]), int(players[i][1])
            x0, y0 = max(0, cx - half), max(0, cy - half)
            crop = frame[y0:min(H, cy + half), x0:min(W, cx + half)]
            if crop.size == 0:
                continue
            scale = 512 / max(crop.shape[:2])
            crop = cv2.resize(crop, None, fx=scale, fy=scale)
            result = pose.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)))
            if not result.pose_landmarks:
                lost[i] += 1
                continue
            lost[i] = 0
            lms = result.pose_landmarks[0]
            # Back to full-frame pixels.
            pts = np.array([(x0 + lm.x * crop.shape[1] / scale, y0 + lm.y * crop.shape[0] / scale) for lm in lms])
            # 4: track. Next crop centres on where the body is now.
            body = pts[[11, 12, 23, 24, 27, 28]]
            players[i] = body.mean(axis=0)
            sizes[i] = 0.8 * sizes[i] + 0.2 * max(60, np.ptp(pts[[0, 27, 28], 1]) * 1.1)
            chest = ((pts[11] + pts[12]) * 0.35 + (pts[23] + pts[24]) * 0.15).astype(int)
            patch = frame[max(0, chest[1] - 6):chest[1] + 6, max(0, chest[0] - 6):chest[0] + 6]
            if patch.size:
                shirt[name].append(patch.reshape(-1, 3).mean(axis=0))
            if n == 30:  # a labelled picture, so a person can say who is NEAR and who is FAR
                if still is None:
                    still = frame.copy()
                label_pos = (int(pts[0][0]) - 60, max(80, int(pts[0][1]) - 80))
                cv2.putText(still, name.upper(), label_pos, cv2.FONT_HERSHEY_SIMPLEX, 3, (0, 0, 255), 8)
            row = [n, round(n * args.step / fps, 3)]
            for j in LANDMARK_NAMES:
                row += [round(pts[j][0], 1), round(pts[j][1], 1), round(lms[j].visibility, 3)]
            out_rows[name].append(row)

    if still is not None:
        cv2.imwrite(str(HERE / "output" / f"{args.video.stem}_players.jpg"),
                    cv2.resize(still, (1280, int(still.shape[0] * 1280 / still.shape[1]))))
    # Throw away tracks that aren't a second player: someone who barely moves (a line
    # judge or ball kid) or a copy of the other track (both locked onto the same person).
    def hips(rows):
        cols = [list(LANDMARK_NAMES).index(j) for j in (23, 24)]
        return {r[0]: np.mean([[r[2 + 3 * c], r[3 + 3 * c]] for c in cols], axis=0) for r in rows}
    if "far" in out_rows and out_rows["far"]:
        far, near = hips(out_rows["far"]), hips(out_rows.get("near", []))
        body = np.median(sizes) if sizes else 200
        moved = np.ptp(np.array(list(far.values())), axis=0).max() if len(far) > 1 else 0
        shared = [f for f in far if f in near]
        same = shared and np.median([np.linalg.norm(far[f] - near[f]) for f in shared]) < 0.5 * body
        if moved < 0.4 * body or same:
            print("far track dropped:", "same person as near" if same else "hardly moves (not a player)")
            del out_rows["far"]

    # A real person can't teleport. If the hips jump more than ~2 torso lengths between
    # two frames too often, the tracker kept switching between people: drop that track.
    for name in list(out_rows):
        rows = out_rows[name]
        if len(rows) < 10:
            continue
        h = np.array(list(hips(rows).values()))
        torso = np.median([np.hypot(r[2] - r[2 + 3 * 6], r[3] - r[3 + 3 * 6]) for r in rows])
        jumps = np.mean(np.linalg.norm(np.diff(h, axis=0), axis=1) > 2 * torso)
        if jumps > 0.05:
            print(f"{name} track dropped: it jumped between people in {jumps:.0%} of frames")
            del out_rows[name]

    header = ["frame", "time_s"]
    for lname in LANDMARK_NAMES.values():
        header += [f"{lname}_x", f"{lname}_y", f"{lname}_visibility"]
    (HERE / "output").mkdir(exist_ok=True)
    for name, rows in out_rows.items():
        path = HERE / "output" / f"{args.video.stem}_{name}_landmarks.csv"
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
        colour = np.median(np.array(shirt[name]), axis=0).round().tolist() if shirt[name] else None
        info_path = HERE / "output" / f"{args.video.stem}_players.json"
        info = json.loads(info_path.read_text()) if info_path.exists() else {}
        info[name] = {"shirt_bgr": colour, "frames": len(rows), "of": total}
        info_path.write_text(json.dumps(info))
        print(f"{name} player: found in {len(rows)} of {total} frames ({len(rows) / max(total, 1):.0%}) -> {path.name}")


if __name__ == "__main__":
    main()
