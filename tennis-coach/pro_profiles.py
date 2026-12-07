"""Build a profile for every pro, then find the pros who play most like you.

Usage:
    uv run pro_profiles.py
    uv run pro_profiles.py --me output/2026-*_strokes.csv

Needs:
    - pro clips analysed with pro_pose.py and find_strokes.py (output/*_near/far_strokes.csv)
    - reference/pro_labels.json: who is who in each clip (see the file for the format)

The idea, in plain words:
    1. Label. A computer can track "the near player" but doesn't know their name.
       A person says who is who once per match, by outfit, and the script applies it
       to every clip of that match (players switch ends, outfits don't change).
    2. Pool. All strokes from all clips of one player become that player's profile.
    3. Similarity. To find "players like you" we compare style measurements only
       (swing path, how much you use your legs and body) using a distance: the
       smaller the distance, the more alike the styles. Speed is left out on purpose,
       because a pro being faster says nothing about style.
    4. Learn from the similar ones. Your comparison then uses the pros who already
       play your way, not the world number one.
"""

import argparse
import json
import statistics
from pathlib import Path

from coach_report import load_strokes

HERE = Path(__file__).parent
OUT = HERE / "output"

STYLE = {  # measurement -> how big a difference counts as "1 unit" of style difference
    "swing_path_angle": 10.0,
    "deepest_knee_angle": 15.0,
}


def view_for(stem, labels):
    for rule in labels["clips"]:
        if stem.startswith(rule["clip_starts_with"]):
            return rule.get("view", "stadium")
    return "stadium"


def label_for(stem, side, labels):
    """Who is the near/far player in this clip?"""
    for rule in labels["clips"]:
        if not stem.startswith(rule["clip_starts_with"]):
            continue
        if side in rule:
            return rule[side]
        if "by_shirt" in rule:
            info_path = OUT / f"{stem}_players.json"
            if not info_path.exists():
                return None
            colour = json.loads(info_path.read_text()).get(side, {}).get("shirt_bgr")
            if not colour:
                return None
            white = min(colour) > 200  # all three colour channels bright = white kit
            return rule["by_shirt"]["white" if white else "other"]
    return None


def summarise(strokes):
    out = {"n": len(strokes)}
    for key in ("peak_wrist_speed", "swing_path_angle", "shoulder_turn", "deepest_knee_angle",
                "contact_height", "contact_reach"):
        values = [s[key] for s in strokes if s[key] is not None]
        if len(values) >= 2:
            out[key] = (statistics.median(values), statistics.stdev(values))
    return out


def style_distance(a, b):
    parts = [((a[k][0] - b[k][0]) / unit) ** 2 for k, unit in STYLE.items() if k in a and k in b]
    return (sum(parts) / len(parts)) ** 0.5 if parts else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--me", type=Path, nargs="*", default=[], help="your *_strokes.csv files")
    args = parser.parse_args()

    labels = json.loads((HERE / "reference" / "pro_labels.json").read_text())
    by_player, unlabelled = {}, 0
    for path in sorted(OUT.glob("*_strokes.csv")):
        stem = path.name.replace("_strokes.csv", "")
        for side in ("near", "far"):
            if stem.endswith("_" + side):
                clip = stem[: -len(side) - 1]
                if side == "far" and labels.get("skip_far_tracks", True):
                    break  # far players are tiny in stadium shots, so their numbers are unreliable
                name = label_for(clip, side, labels)
                if not name or name == "skip":
                    unlabelled += 1
                    break
                strokes = load_strokes([path])
                if view_for(clip, labels) != "side":
                    # Filmed from high up: the camera angle bends swing path and knee angle,
                    # so keep only the measurements that survive a high camera.
                    for st in strokes:
                        st["swing_path_angle"] = st["deepest_knee_angle"] = None
                for st in strokes:
                    st["view"] = view_for(clip, labels)
                by_player.setdefault(name, []).extend(strokes)
                break

    lines = ["# Pro profiles", "",
             "Built from openly licensed Wikimedia Commons clips (see CREDITS.md). Stadium clips are",
             "filmed from high up and far away, so treat each number as a rough estimate.", ""]
    profiles = {}
    for name, strokes in sorted(by_player.items()):
        ground = [s for s in strokes if s["type"] == "groundstroke"]
        if len(ground) < 3:
            continue
        p = summarise(ground)
        profiles[name] = p
        path = p.get("swing_path_angle", (None,))[0]
        views = sorted({s["view"] for s in ground})
        speed = p.get("peak_wrist_speed", (None,))[0]
        if path is not None:
            style = "flat drive" if path < 15 else "balanced" if path < 30 else "topspin"
            lines.append(f"- **{name}** ({p['n']} groundstrokes, {'/'.join(views)} view): "
                         f"swing path {path:.0f}° ({style})")
        else:
            lines.append(f"- **{name}** ({p['n']} groundstrokes, stadium view only): style can't be "
                         "measured from this camera angle"
                         + (f"; wrist speed {speed:.1f} torso lengths/s" if speed else ""))

    if args.me:
        me = summarise([s for s in load_strokes(args.me) if s["type"] == "groundstroke"])
        ranked = sorted(((style_distance(me, p), n) for n, p in profiles.items()
                         if style_distance(me, p) is not None))
        lines += ["", "## Pros who play most like you", "",
                  "Style distance: 0 = identical style, 1 = one noticeable step apart.", ""]
        for d, n in ranked[:5]:
            lines.append(f"- {n}: {d:.2f}")
        if ranked:
            close = [n for _, n in ranked[:3]]
            lines += ["", f"## You vs your closest pros ({', '.join(close)})", "",
                      "| Measurement | You | Closest pros |", "|---|---|---|"]
            for key, label in (("swing_path_angle", "swing path (°)"), ("shoulder_turn", "shoulder turn"),
                               ("deepest_knee_angle", "knee angle (°)"), ("contact_reach", "contact reach"),
                               ("contact_height", "contact height")):
                pro_vals = [profiles[n][key][0] for n in close if key in profiles[n]]
                if key in me and pro_vals:
                    lines.append(f"| {label} | {me[key][0]:.2f} ±{me[key][1]:.2f} | "
                                 f"{statistics.mean(pro_vals):.2f} |")

    lines += ["", f"_{len(profiles)} pros with enough strokes; {unlabelled} player tracks not labelled yet._"]
    (OUT / "pro_profiles.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
