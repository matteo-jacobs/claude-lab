"""Step 2 of the tennis coach: find each stroke and turn it into numbers.

Usage:
    uv run find_strokes.py output/forehand_landmarks.csv

It reads the landmark CSV made by pose_overlay.py and writes
output/<name>_strokes.csv with one row per stroke.

The idea, in plain words:
    1. Wrist speed. For every frame we work out how fast your hitting wrist
       is moving. A swing is the moment that speed shoots up.
    2. Peak detection. We look for the peaks in that speed curve: points that
       are higher than everything around them and high enough to be a real
       swing (not you walking back to the baseline).
    3. Measure each peak. Around each peak we measure your body: how far you
       turned, how much you bent your knees, and where the wrist was at the
       fastest point (a stand-in for the contact point).

Making the numbers fair:
    - Body-relative positions. We measure the wrist relative to your hips,
      not the screen, so if the camera pans the numbers don't jump.
    - Body-size units. Everything is divided by your torso length
      (shoulders to hips). A player far from the camera looks small in
      pixels; in torso lengths, near and far give the same answer.
"""

import argparse
import csv
import math
import sys
from pathlib import Path

import numpy as np

# Tuning knobs. Change these and re-run to see what happens!
SMOOTHING_FRAMES = 5         # average speed over this many frames to remove jitter
MIN_PEAK_SPEED = 6.0         # torso lengths per second: slower than this isn't a swing
MIN_GAP_SECONDS = 1.0        # two strokes can't be closer together than this
WINDOW_SECONDS = 0.6         # how far before a peak we look for the backswing
MIN_VISIBILITY = 0.5         # ignore a stroke if MediaPipe wasn't this sure it could see the wrist
MAX_SIZE_CHANGE = 1.6        # ignore a stroke if your torso looked 60% bigger/smaller during it
                             # (that means the camera moved or zoomed, not that you swung)


def load(csv_path):
    """Read the landmark CSV into a dict of numpy arrays, one per column."""
    with open(csv_path) as f:
        rows = list(csv.DictReader(f))
    if len(rows) < 10:
        sys.exit("Not enough frames with a body in them to analyse.")
    return {key: np.array([float(r[key]) for r in rows]) for key in rows[0]}


def point(d, name):
    """An (N, 2) array of x, y pixel positions for one landmark."""
    return np.stack([d[f"{name}_x"], d[f"{name}_y"]], axis=1)


def smooth(values, n):
    """Moving average: each value becomes the average of its n neighbours."""
    if n <= 1:
        return values
    kernel = np.ones(n) / n
    return np.convolve(values, kernel, mode="same")


def angle(a, b, c):
    """The angle at joint b, in degrees, made by points a-b-c (e.g. hip-knee-ankle)."""
    v1, v2 = a - b, c - b
    cos = np.sum(v1 * v2, axis=1) / (np.linalg.norm(v1, axis=1) * np.linalg.norm(v2, axis=1) + 1e-9)
    return np.degrees(np.arccos(np.clip(cos, -1, 1)))


def find_peaks(speed, min_height, min_gap):
    """Simple peak detection: highest points first, then skip any peak too close to one we kept."""
    candidates = [i for i in range(1, len(speed) - 1)
                  if speed[i] >= speed[i - 1] and speed[i] >= speed[i + 1] and speed[i] >= min_height]
    kept = []
    for i in sorted(candidates, key=lambda i: -speed[i]):
        if all(abs(i - k) >= min_gap for k in kept):
            kept.append(i)
    return sorted(kept)


def swing_angle(wrist_rel, p, half=2):
    """Angle of the wrist's movement around frame p: 0 = level, 90 = straight up."""
    a, b = wrist_rel[max(0, p - half)], wrist_rel[min(len(wrist_rel) - 1, p + half)]
    dx, dy = b[0] - a[0], -(b[1] - a[1])  # minus because image y points down
    return round(math.degrees(math.atan2(dy, abs(dx))))


def main():
    parser = argparse.ArgumentParser(description="Find strokes in a landmark CSV and measure them.")
    parser.add_argument("landmarks", type=Path, help="the *_landmarks.csv from pose_overlay.py")
    parser.add_argument("--hand", choices=["right", "left", "auto"], default="auto",
                        help="your hitting hand (default: guess from which wrist moves faster)")
    args = parser.parse_args()

    d = load(args.landmarks)
    t = d["time_s"]
    fps = round(1 / np.median(np.diff(t)))

    # Body landmarks, in pixels.
    ls, rs = point(d, "left_shoulder"), point(d, "right_shoulder")
    lh, rh = point(d, "left_hip"), point(d, "right_hip")
    shoulder_mid, hip_mid = (ls + rs) / 2, (lh + rh) / 2

    # Torso length per frame, smoothed, is our "ruler".
    torso = smooth(np.linalg.norm(shoulder_mid - hip_mid, axis=1), 15)

    def wrist_speed(side):
        # Wrist position relative to the hips, in torso lengths.
        rel = (point(d, f"{side}_wrist") - hip_mid) / torso[:, None]
        step = np.linalg.norm(np.diff(rel, axis=0), axis=1) / np.diff(t)
        return smooth(np.concatenate([[0], step]), SMOOTHING_FRAMES)

    if args.hand == "auto":
        speeds = {side: wrist_speed(side) for side in ("right", "left")}
        hand = max(speeds, key=lambda s: np.percentile(speeds[s], 95))
        print(f"Hitting hand looks like your {hand} (use --hand to override).")
    else:
        hand = args.hand
    other = "left" if hand == "right" else "right"
    speed = wrist_speed(hand)

    peaks = find_peaks(speed, MIN_PEAK_SPEED, int(MIN_GAP_SECONDS * fps))

    # Quality checks: throw away peaks that come from bad tracking, not a swing.
    window = int(WINDOW_SECONDS * fps)
    frame = d["frame"]
    trusted = []
    for p in peaks:
        around = slice(max(0, p - window), min(len(t), p + window // 2 + 1))
        reasons = []
        if frame[around][-1] - frame[around][0] > len(frame[around]) * 1.2:
            reasons.append("your body was lost for some frames")
        if d[f"{hand}_wrist_visibility"][p] < MIN_VISIBILITY:
            reasons.append("the wrist was hard to see")
        if torso[around].max() / torso[around].min() > MAX_SIZE_CHANGE:
            reasons.append("the camera moved or zoomed")
        if p < window:
            reasons.append("it's cut off at the start of the video")
        if reasons:
            print(f"  skipped a peak at {t[p]:.1f}s: {', '.join(reasons)}")
        else:
            trusted.append(p)
    peaks = trusted

    if not peaks:
        print(f"No strokes found. The fastest wrist speed was {speed.max():.1f} torso lengths/s "
              f"(threshold {MIN_PEAK_SPEED}). Try a lower MIN_PEAK_SPEED.")
        return

    # Body measurements for every frame.
    shoulder_width = np.linalg.norm(ls - rs, axis=1) / torso   # small = side-on, big = facing camera
    def knee(side):
        a = angle(point(d, f"{side}_hip"), point(d, f"{side}_knee"), point(d, f"{side}_ankle"))
        seen = (d[f"{side}_knee_visibility"] > MIN_VISIBILITY) & (d[f"{side}_ankle_visibility"] > MIN_VISIBILITY)
        return np.where(seen, a, np.nan)  # nan = "unknown", so a hidden leg can't fake a deep bend
    knee_angle = np.fmin(knee("left"), knee("right"))
    wrist_rel = (point(d, f"{hand}_wrist") - hip_mid) / torso[:, None]

    out_path = args.landmarks.with_name(args.landmarks.name.replace("_landmarks.csv", "_strokes.csv"))
    fields = ["stroke", "time_s", "peak_wrist_speed", "shoulder_turn", "deepest_knee_angle",
              "contact_height", "contact_reach", "swing_path_angle"]
    results = []
    for n, p in enumerate(peaks, start=1):
        before = slice(max(0, p - window), p + 1)
        results.append({
            "stroke": n,
            "time_s": round(t[p], 2),
            # How fast the hitting wrist moved at its fastest, in torso lengths per second.
            "peak_wrist_speed": round(speed[p], 1),
            # How much the shoulders "opened" from the most-turned point of the backswing
            # to the hit. Bigger = more body rotation. (A 2D stand-in for real rotation.)
            "shoulder_turn": round(shoulder_width[p] - shoulder_width[before].min(), 2),
            # Smallest knee angle in the backswing. 180 = straight legs, lower = more bend.
            "deepest_knee_angle": (round(np.nanmin(knee_angle[before]))
                                   if not np.all(np.isnan(knee_angle[before])) else ""),
            # Wrist height at the fastest point, above (+) or below (-) the hips, in torso lengths.
            "contact_height": round(-wrist_rel[p, 1], 2),
            # Sideways distance from hips to wrist at the fastest point, in torso lengths.
            "contact_reach": round(abs(wrist_rel[p, 0]), 2),
            # Direction the wrist is travelling at the fastest point, in degrees above
            # horizontal. Low-to-high (big angle) = topspin swing, flatter (small) = drive.
            # Only meaningful when filmed side-on.
            "swing_path_angle": swing_angle(wrist_rel, p),
        })

    with open(out_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(results)

    print(f"Found {len(results)} strokes:\n")
    print(f"{'#':>2} {'time':>6} {'speed':>6} {'turn':>5} {'knee':>5} {'height':>7} {'reach':>6} {'path':>5}")
    for r in results:
        print(f"{r['stroke']:>2} {r['time_s']:>5}s {r['peak_wrist_speed']:>6} {r['shoulder_turn']:>5} "
              f"{str(r['deepest_knee_angle']) or '?':>4}° {r['contact_height']:>7} {r['contact_reach']:>6} {r['swing_path_angle']:>4}°")
    print(f"\nSaved to {out_path}")


if __name__ == "__main__":
    main()
