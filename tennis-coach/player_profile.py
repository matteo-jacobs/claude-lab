"""Build YOUR player profile: your style, strengths and what to work on, in real units.

Usage:
    cp player.example.json player.json      # once, then fill in your details
    uv run player_profile.py output/*_strokes.csv

It writes output/profile.md.

The idea, in plain words:
    1. Real units. Steps 2 and 3 measure in torso lengths. Your torso
       (shoulders to hips) is about 29% of your height, so with your height we
       can turn torso lengths into metres, and speeds into km/h.
    2. Style first. Your swing path (how steeply the wrist travels up through the
       ball) tells us whether you swing flatter or with more topspin. Neither is
       "right": the profile describes your style and keeps it.
    3. Compare fairly. Tour numbers from published studies are a rough guide.
       We only compare things that every good player shares whatever their
       style (consistency, leg drive, reaching up on the serve). We never tell you
       to change your swing path to match someone else's.
"""

import argparse
import json
import statistics
import sys
from pathlib import Path

from coach_report import NOTICEABLE, load_strokes

HERE = Path(__file__).parent
TORSO_SHARE_OF_HEIGHT = 0.29   # shoulder-to-hip distance is about 29% of body height
HIP_SHARE_OF_HEIGHT = 0.53     # hips sit at about 53% of body height
RACKET_REACH_M = 0.60          # ball is roughly this far above the wrist at a full-stretch serve


def mean(strokes, key):
    values = [s[key] for s in strokes if s[key] is not None]
    return statistics.mean(values) if values else None


def spread(strokes, key):
    values = [s[key] for s in strokes if s[key] is not None]
    return statistics.stdev(values) if len(values) >= 2 else None


def describe_swing(angle):
    if angle < 15:
        return "flat drive", "a low, flat swing path that sends the ball through the court"
    if angle < 30:
        return "balanced", "a medium low-to-high path: a mix of drive and spin"
    return "topspin", "a steep low-to-high path that brushes up the back of the ball"


def main():
    parser = argparse.ArgumentParser(description="Build your player profile from stroke CSVs.")
    parser.add_argument("strokes", type=Path, nargs="+")
    parser.add_argument("--player", type=Path, default=HERE / "player.json")
    args = parser.parse_args()

    if not args.player.exists():
        sys.exit("No player.json yet. Run: cp player.example.json player.json and fill it in.")
    player = json.loads(args.player.read_text())
    ref = json.loads((HERE / "reference" / "tour_reference.json").read_text())
    height = player["height_m"]
    torso_m = TORSO_SHARE_OF_HEIGHT * height

    strokes = load_strokes(args.strokes)
    serves = [s for s in strokes if s["type"] == "serve"]
    ground = [s for s in strokes if s["type"] == "groundstroke"]

    lines = [f"# Player profile: {player.get('name', 'you')}", "",
             f"{height:.2f} m, {player.get('hand', '?')}-handed, {player.get('backhand', '?')} backhand. "
             f"Style you described: **{player.get('style', 'not set')}**.", "",
             f"Based on {len(ground)} groundstrokes and {len(serves)} serves. "
             "Numbers are estimates from 2D phone video; tour numbers come from 3D lab studies, "
             "which usually read higher. Your own trend matters most.", ""]
    strengths, work_ons = [], []

    if ground:
        speed_ms = mean(ground, "peak_wrist_speed") * torso_m
        path = mean(ground, "swing_path_angle")
        lines += ["## Groundstrokes", ""]
        lines.append(f"- **Wrist speed:** {speed_ms:.1f} m/s. "
                     f"ATP pros in a lab study: {ref['forehand_wrist_speed_ms']['value']} m/s.")
        if path is not None:
            label, words = describe_swing(path)
            lines.append(f"- **Your swing style:** {label}, {path:.0f}° up through the ball ({words}). "
                         f"Tour average is about {ref['forehand_swing_path_deg']['value']}°, but tour players range "
                         "from flat to heavy spin. **This is your style, and the profile keeps it.**")
            stated = player.get("style", "").lower()
            if ("topspin" in stated and label != "topspin") or ("flat" in stated and label == "topspin"):
                lines.append(f"  - Note: you describe yourself as '{player['style']}', but these clips "
                             f"look more like {label}. Worth checking with more side-on clips.")
        if "defend" in player.get("style", "").lower():
            lines.append("- **Defender note:** defenders take balls at many heights on the run, so some "
                         "variation in contact height is normal. Compare rally clips with rally clips, "
                         "and fed balls with fed balls.")
        for key, label in (("contact_height", "contact height"), ("contact_reach", "contact point")):
            sp = spread(ground, key)
            if sp is None:
                continue
            (strengths if sp < NOTICEABLE[key] else work_ons).append(
                (sp / NOTICEABLE[key], f"groundstroke {label} "
                 f"(varies about {sp * torso_m * 100:.0f} cm from stroke to stroke)"))
        lines.append("")

    if serves:
        wrist_h = (HIP_SHARE_OF_HEIGHT + mean(serves, "contact_height") * TORSO_SHARE_OF_HEIGHT) * height
        impact_est = wrist_h + RACKET_REACH_M
        target = ref["serve_impact_height_ratio"]["value"] * height
        knee = mean(serves, "deepest_knee_angle")
        knee_ref = 180 - ref["serve_front_knee_flexion_deg"]["value"]
        lines += ["## Serve", ""]
        lines.append(f"- **Estimated contact height:** {impact_est:.2f} m ({impact_est / height:.2f}x your height). "
                     f"ATP players hit at about {ref['serve_impact_height_ratio']['value']}x their height, "
                     f"which would be {target:.2f} m for you.")
        if knee is not None:
            lines.append(f"- **Knee bend:** {180 - knee:.0f}° of bend (published average: "
                         f"{ref['serve_front_knee_flexion_deg']['value']}°).")
        sp = spread(serves, "contact_height")
        if sp is not None:
            (strengths if sp < NOTICEABLE["contact_height"] else work_ons).append(
                (sp / NOTICEABLE["contact_height"],
                 f"serve contact height (varies about {sp * torso_m * 100:.0f} cm from serve to serve)"))
        if impact_est < target - 0.15:
            work_ons.append((2.0, f"reaching up on the serve (about {(target - impact_est) * 100:.0f} cm "
                                  "below a full-stretch contact for your height)"))
        if knee is not None and knee > knee_ref + 15:
            work_ons.append((1.5, f"leg drive on the serve ({180 - knee:.0f}° of knee bend vs about "
                                  f"{180 - knee_ref:.0f}° typical)"))
        sp = spread(serves, "peak_wrist_speed")
        if sp is not None and sp < NOTICEABLE["peak_wrist_speed"] * 1.5:
            strengths.append((0, "a repeatable serve swing speed"))
        lines.append("")

    lines += ["## Strengths", ""]
    lines += [f"- {text}" for _, text in strengths] or ["- Need more strokes to say."]
    lines += ["", "## What would help your game most", ""]
    for i, (_, text) in enumerate(sorted(work_ons, reverse=True)[:3], start=1):
        lines.append(f"{i}. {text}")
    if not work_ons:
        lines.append("Nothing stands out yet. Film more strokes.")
    lines += ["", "These are all things every good player shares whatever their style. "
              "Swing path and spin are left as they are.", "",
              "_Sources: " + "; ".join(sorted({f"[{v['source']}]({v['url']})" for k, v in ref.items()
                                               if not k.startswith("_")})) + "_"]

    out = HERE / "output" / "profile.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nSaved to {out}")


if __name__ == "__main__":
    main()
