"""Step 3 of the tennis coach: turn your stroke numbers into ONE thing to work on.

Usage:
    uv run coach_report.py output/*_strokes.csv
    uv run coach_report.py output/*_strokes.csv --pro reference/pro_forehand_strokes.csv

It writes output/report.md.

The idea, in plain words:
    1. Pool. Put every stroke from every clip together, then split them into
       serves and groundstrokes (a serve is hit with the wrist far above the head).
    2. Summarise. For each measurement, work out your average (what you usually do)
       and your spread (how much it changes from one stroke to the next).
    3. Choose one cue. Good coaches give one thing to think about, not ten.
       - With a pro reference: the measurement where you are furthest from the pro.
       - Without one: the measurement where you are least consistent.
         Consistency first: a stroke you can repeat is a stroke you can improve.

Tip: name your videos with the date first (2026-12-07_serve.mov) and the report
groups strokes by day, so you can see progress between sessions.
"""

import argparse
import csv
import re
import statistics
from pathlib import Path

OUTPUT_DIR = Path(__file__).parent / "output"
SERVE_HEIGHT = 1.3  # wrist this many torso lengths above the hips at the fastest point = a serve

METRICS = {
    "peak_wrist_speed": "wrist speed",
    "shoulder_turn": "shoulder turn",
    "deepest_knee_angle": "knee bend (angle)",
    "contact_height": "contact height",
    "contact_reach": "contact reach",
    "swing_path_angle": "swing path (degrees up)",
}

# How big a difference has to be before a coach would notice it. Used to compare
# consistency across measurements that have different units (degrees vs torso lengths).
NOTICEABLE = {
    "peak_wrist_speed": 2.5,     # torso lengths per second
    "shoulder_turn": 0.15,
    "deepest_knee_angle": 10.0,  # degrees
    "contact_height": 0.3,       # torso lengths
    "contact_reach": 0.3,        # torso lengths
    "swing_path_angle": 10.0,    # degrees
}

# What to say for each measurement. "low" = you're lower than the target, "high" = higher,
# "spread" = you're not consistent.
CUES = {
    "serve": {
        "contact_height": {
            "spread": "Reach up and hit at full stretch, every time. Toss to the same spot so your arm fully extends at contact.",
            "low": "Hit higher: let the toss go a little higher and reach up to it with a straight arm.",
            "high": "Your contact is already high; keep that and focus on the toss being in front of you.",
        },
        "deepest_knee_angle": {
            "spread": "Bend your knees the same amount on every serve; the leg drive is your engine.",
            "high": "Bend your knees more in the trophy position, then push up into the ball.",
            "low": "You're sitting very deep; a slightly smaller bend can be quicker to push up from.",
        },
        "peak_wrist_speed": {
            "spread": "Same swing speed every time: relax the arm and let it whip through the same way.",
            "low": "Accelerate up through the ball: loose arm, fast racket head.",
            "high": "Great racket speed; keep it while making contact cleaner.",
        },
        "shoulder_turn": {
            "spread": "Turn your shoulders the same amount on every serve, side-on in the trophy position.",
            "low": "Turn your shoulders more in the trophy position so you uncoil into the ball.",
            "high": "Lots of turn; make sure you finish facing the net.",
        },
        "contact_reach": {
            "spread": "Toss to the same place every time so contact is in the same spot.",
            "low": "Toss slightly more into the court so you hit the ball in front.",
            "high": "Toss a bit less far out so you're not chasing the ball.",
        },
    },
    "groundstroke": {
        "shoulder_turn": {
            "spread": "Same unit turn on every ball: turn shoulders and hips together as soon as you see the ball coming.",
            "low": "Turn earlier and further: show your back a little to the net before you swing.",
            "high": "Big turn; make sure you're early so the turn doesn't make you late.",
        },
        "deepest_knee_angle": {
            "spread": "Get low the same way every time: bend your knees as you set up, then push up through the ball.",
            "high": "Bend your knees more: load the legs as you set up, then drive up into the shot.",
            "low": "You're very low; stand a bit taller so you can move to the next ball quicker.",
        },
        "contact_reach": {
            "spread": "Find the same contact point every time: arm's length to the side and in front of your front hip.",
            "low": "Make room: you're jammed close to the ball, take an extra small step away.",
            "high": "You're reaching for the ball; move your feet to get closer.",
        },
        "peak_wrist_speed": {
            "spread": "Swing at the same speed every time; let the racket do the work with a relaxed grip.",
            "low": "Accelerate through contact: loose arm, finish over your shoulder.",
            "high": "Fast swing; focus on control and a consistent contact point.",
        },
        "contact_height": {
            "spread": "Hit at the same height every time, ideally between waist and chest; move your feet to get there.",
            "low": "Your contact is low; move to take the ball at waist height.",
            "high": "Your contact is high; step back a bit so the ball drops into your strike zone.",
        },
    },
}


def load_strokes(paths):
    strokes = []
    for path in paths:
        with open(path) as f:
            for row in csv.DictReader(f):
                stroke = {"clip": path.name.replace("_strokes.csv", ""), "time_s": row["time_s"]}
                for m in METRICS:
                    value = row.get(m, "")
                    stroke[m] = float(value) if value not in ("", None) else None
                stroke["type"] = "serve" if stroke["contact_height"] > SERVE_HEIGHT else "groundstroke"
                date = re.match(r"\d{4}-\d{2}-\d{2}", stroke["clip"])
                stroke["day"] = date.group(0) if date else "undated"
                strokes.append(stroke)
    return strokes


def summary(strokes, metric):
    values = [s[metric] for s in strokes if s[metric] is not None]
    if len(values) < 2:
        return None
    return {"mean": statistics.mean(values), "spread": statistics.stdev(values), "n": len(values)}


def pick_cue(kind, mine, pro):
    """Return (metric, direction, explanation) for the single most important thing."""
    if pro:
        # Distance from the pro, measured in "your spreads", so every metric is comparable.
        best = None
        for m, s in mine.items():
            p = pro.get(m)
            if not s or not p or m not in CUES[kind]:
                continue
            gap = (s["mean"] - p["mean"]) / max(s["spread"], 1e-6)
            if best is None or abs(gap) > abs(best[1]):
                best = (m, gap)
        # Only trust a gap bigger than your normal stroke-to-stroke spread;
        # otherwise you're already "pro-like" here and consistency matters more.
        if best and abs(best[1]) >= 1:
            m, gap = best
            direction = "low" if gap < 0 else "high"
            # (For knee angle, "high" means a bigger angle, so straighter legs.)
            return m, direction, f"furthest from the pro ({abs(gap):.1f}x your normal spread)"
    # No pro: least consistent metric. Spread divided by a "noticeable" difference
    # puts all measurements on the same scale: 2.0 means twice what a coach would notice.
    best = max(((m, s["spread"] / NOTICEABLE[m]) for m, s in mine.items() if s and m in CUES[kind]),
               key=lambda x: x[1])
    return best[0], "spread", (f"your least consistent measurement (it changes {best[1]:.1f}x more "
                               "from stroke to stroke than a coach would notice)")


def main():
    parser = argparse.ArgumentParser(description="Write a one-cue coaching report from stroke CSVs.")
    parser.add_argument("strokes", type=Path, nargs="+", help="*_strokes.csv files from find_strokes.py")
    parser.add_argument("--pro", type=Path, help="a pro's *_strokes.csv, made with the same steps 1 and 2")
    args = parser.parse_args()

    strokes = load_strokes(args.strokes)
    pro_strokes = load_strokes([args.pro]) if args.pro else []
    lines = ["# Tennis coach report", ""]
    lines.append(f"{len(strokes)} strokes from {len(args.strokes)} clips. "
                 "Numbers are 2D estimates from a phone video: use them to compare yourself "
                 "with yourself, filmed the same way.")

    for kind in ("serve", "groundstroke"):
        mine_strokes = [s for s in strokes if s["type"] == kind]
        if not mine_strokes:
            continue
        # Swing path only means something for side-on groundstrokes, not serves.
        mine = {m: summary(mine_strokes, m) for m in METRICS
                if not (kind == "serve" and m == "swing_path_angle")}
        pro_kind = [s for s in pro_strokes if s["type"] == kind]
        pro = {m: summary(pro_kind, m) for m in METRICS} if len(pro_kind) >= 2 else None

        lines += ["", f"## {kind.capitalize()}s ({len(mine_strokes)} strokes)", ""]
        header = "| Measurement | Your average | Your spread |" + (" Pro average |" if pro else "")
        lines += [header, "|---|---|---|" + ("---|" if pro else "")]
        for m, label in METRICS.items():
            s = mine.get(m)
            if not s:
                continue
            row = f"| {label} | {s['mean']:.2f} | ±{s['spread']:.2f} |"
            if pro:
                row += f" {pro[m]['mean']:.2f} |" if pro.get(m) else " - |"
            lines.append(row)

        days = sorted({s["day"] for s in mine_strokes})
        if len(days) > 1:
            lines += ["", "**By day:**", ""]
            for day in days:
                day_strokes = [s for s in mine_strokes if s["day"] == day]
                parts = [f"{METRICS[m]} {summary(day_strokes, m)['mean']:.2f}"
                         for m in ("peak_wrist_speed", "contact_height") if summary(day_strokes, m)]
                lines.append(f"- {day}: {len(day_strokes)} strokes" + (f", {', '.join(parts)}" if parts else ""))

        if len(mine_strokes) < 2:
            lines += ["", "Need at least 2 strokes of this type to choose a cue."]
            continue
        metric, direction, why = pick_cue(kind, mine, pro)
        if len(mine_strokes) < 5:
            lines += ["", f"_Only {len(mine_strokes)} strokes, so treat this cue as a hint. "
                          "Film 5 or more for a solid answer._"]
        lines += ["", f"### Your one cue: **{CUES[kind][metric][direction]}**", "",
                  f"Why this one: {METRICS[metric]} is {why}.", "",
                  "**Retest:** film again the same way (same spot, same angle), run steps 1 to 3, "
                  f"and check whether your {METRICS[metric]} "
                  + ("spread got smaller." if direction == "spread" else "moved toward the pro.")]
        lines += ["", "Strokes:", ""]
        lines += [f"- {s['clip']} at {s['time_s']}s: " + ", ".join(
            f"{METRICS[m]} {s[m]}" for m in mine if s[m] is not None) for s in mine_strokes]

    OUTPUT_DIR.mkdir(exist_ok=True)
    out = OUTPUT_DIR / "report.md"
    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nSaved to {out}")


if __name__ == "__main__":
    main()
