# Tennis Coach 🎾

A Carv-style coach for tennis, built one step at a time while learning how it works.
It is based on NextWork's "Build an AI Tennis Coach" project, plus extras: automation,
progress tracking over sessions, and live audio feedback while you play.

## The roadmap

| Step | What you get | Main concept |
|---|---|---|
| **1. Pose lab** ✅ | Your skeleton drawn on a video, plus raw body data | Pose estimation, virtual environments |
| **2. Strokes into numbers** ✅ | Each stroke found automatically and measured | Peak detection, turning motion into metrics |
| **3. Coach report** ✅ | Compare with a pro, get one cue, refilm, check it worked | Fair before/after testing |
| **3b. Player profile** ✅ | Your style, strengths and top 3 to work on, in real units | Calibration, style-aware comparison |
| 4. Automation | Drop a video in a folder, analysis runs by itself, "Tennis IQ" over time | Automation, file watchers |
| 5. Live feedback | Phone on the fence speaks a cue after each shot | Real-time, on-device ML |

---

## Step 1: Pose lab

### The concepts, in plain words

**Pose estimation.** A computer-vision model looks at a picture of a person and guesses
where their joints are. We use Google's **MediaPipe Pose Landmarker**. It finds 33
"landmarks" (shoulders, elbows, wrists, hips, knees and more) and gives each one an
`x` and `y` position from 0 to 1 across the picture, plus a `visibility` score that
says how sure it is. A video is just ~30 pictures per second, so running the model on
every frame gives you a moving skeleton. That moving skeleton is the raw material for
everything else: wrist speed, shoulder turn and knee bend are all calculated from it.

**Virtual environment.** Python projects need packages (here `mediapipe` and
`opencv`). Instead of installing them for your whole Mac, `uv` creates a private
folder (`.venv`) just for this project. `pyproject.toml` lists the exact versions, and
`uv.lock` pins every sub-package too. That way the project works the same on any Mac,
today and in a year. This is called a **reproducible environment**.

**OpenCV** is the toolbox for reading video frame by frame, drawing on frames, and
saving a new video.

**The model file** (`pose_landmarker_heavy.task`) is the trained "brain" of the pose
estimator. "Heavy" is the most accurate version. It's slower, but that's fine for
analysing recorded videos. For live feedback in step 5 we'll switch to a lighter one.

### Run it

1. Open **Terminal** and get the code:
   ```bash
   git clone https://github.com/matteo-jacobs/claude-lab.git
   cd claude-lab/tennis-coach
   ./setup.sh
   ```
2. Film a short clip (10 to 20 seconds) of yourself hitting a few forehands. Filming tips:
   - **Side-on**, the camera level with your hips and about 4 to 6 m away.
   - Your **whole body in frame** for the entire swing, including the racket.
   - Good light, and if your phone allows it, **60 fps** (sharper wrists in fast swings).
   - Prop the phone on the fence or your bag so it doesn't move.
3. AirDrop it to your Mac and move it into the `videos/` folder.
4. Run:
   ```bash
   uv run pose_overlay.py videos/forehand.mov
   ```
5. Open `output/forehand_skeleton.mp4` and watch your skeleton swing.
   `output/forehand_landmarks.csv` holds the numbers behind it (open it in Numbers or Excel).

### Check your understanding

- Open the CSV and find the `right_wrist_x` column (or `left_wrist_x` if you're left-handed).
  While you swing, how does that number change? That change over time is what step 2 turns into **wrist speed**.
- The script prints "found your body in X of Y frames". If it's below 80%, what do you think is wrong with the video?

### Files in this step

- `pyproject.toml`, `uv.lock`: the project's package list, with exact versions
- `setup.sh`: one-time setup (installs uv and packages, downloads the model)
- `pose_overlay.py`: reads a video, finds your skeleton, writes a skeleton video and a CSV
- `videos/`, `output/`, `models/`: kept on your Mac only (listed in `.gitignore`)

---

## Step 2: Strokes into numbers

### The concepts, in plain words

**A signal over time.** Take your hitting wrist's position in every frame. The
distance it moves from one frame to the next, divided by the time between frames,
is its **speed**. Plot that speed over the whole clip and you get a curve that sits
low while you wait and walk, then shoots up for a split second on every swing.

**Smoothing.** Pose tracking jitters a little from frame to frame. A **moving average**
(each value becomes the average of its neighbours) irons out the jitter so the
real peaks stand out.

**Peak detection.** A peak is a point higher than its neighbours. We keep peaks that
are fast enough to be a swing (`MIN_PEAK_SPEED`) and at least `MIN_GAP_SECONDS`
apart, so one swing isn't counted twice. This is how the script finds every stroke
in the video automatically, with no one marking the times by hand.

**Normalising (fair units).** A player far from the camera looks small, so they
move fewer pixels for the same swing. Dividing every distance by your **torso
length** (shoulders to hips) turns pixels into "body sizes". Measuring the wrist
**relative to your hips** instead of the screen means a moving camera doesn't look
like a moving wrist.

**Quality checks.** Data is only as good as the tracking. The script skips a peak
when your body was lost for some frames, the wrist was hard to see, the camera
moved or zoomed, or the stroke is cut off at the start of the video, and tells
you why. Throwing out bad data is a big part of real data work.

**Proxies and their limits.** A phone sees a flat 2D picture, so these numbers are
**stand-ins** (proxies) for what a coach looks at, not exact physics:

| Column | What it means | Read it as |
|---|---|---|
| `peak_wrist_speed` | Fastest wrist speed in the swing, in torso lengths per second | Higher = faster arm |
| `shoulder_turn` | How much the shoulders open from the backswing to the hit | Higher = more body rotation (best seen side-on) |
| `deepest_knee_angle` | Smallest knee angle during the backswing | 180° = straight legs, lower = more bend |
| `contact_height` | Wrist height at the fastest point, above (+) or below (-) the hips | In torso lengths |
| `contact_reach` | Sideways distance from hips to wrist at the fastest point | In torso lengths |

### Run it

```bash
uv run pose_overlay.py videos/forehand.mov     # step 1 makes the landmark CSV
uv run find_strokes.py output/forehand_landmarks.csv
```

It guesses your hitting hand (the wrist that moves fastest). If it guesses wrong,
add `--hand right` or `--hand left`. The table is also saved as
`output/forehand_strokes.csv`.

### Getting good numbers: filming checklist

- **Fix the phone** (fence, bag or a cheap clamp). A handheld phone that follows you
  makes the camera-move filter skip strokes.
- **Side-on** for forehands and backhands, so shoulder turn and contact point show up.
- **Closer is better.** You should fill at least a third of the frame height.
- Start filming a second **before** the first stroke.

### Experiment

Open `find_strokes.py` and change `MIN_PEAK_SPEED` to 3, then to 15. Run it again
each time. How many strokes does it find? Which setting finds your real strokes
and nothing else? That's called **tuning a threshold**.

---

## Step 3: Coach report

### The concepts, in plain words

**Average and spread.** Your *average* is what you usually do. Your *spread*
(standard deviation) is how much it changes from one stroke to the next. A small
spread means a repeatable stroke.

**Comparing different units.** Knee bend is in degrees, contact height is in torso
lengths. To decide which one matters most, the script divides each spread by a
"noticeable difference" (`NOTICEABLE` in `coach_report.py`). A score of 2.0 means
"this changes twice as much as a coach would notice".

**One cue.** Ten tips at once don't stick. The report picks one:
- **With a pro reference** (`--pro`): the measurement where you are furthest from the
  pro, counted in your own spreads, so a gap only counts if it's bigger than your normal
  stroke-to-stroke wobble.
- **Without one:** your least consistent measurement. Consistency first.

**A fair before/after test.** To know if the cue worked, the only thing that should
change between two videos is you. Same camera spot, same angle, same distance,
same kind of ball (feed or rally). Then compare the two reports.

### Run it

```bash
# Name videos with the date first so the report can group by day:
#   videos/2026-12-07_forehand.mov
uv run coach_report.py output/*_strokes.csv
```

The report is printed and saved as `output/report.md`.

**Pro comparison:** find a slow-motion, side-on video of a pro hitting the same stroke
(a screen recording works), save it as `videos/pro_forehand.mov` and run steps 1 and 2
on it. Then:

```bash
uv run coach_report.py output/2026-*_strokes.csv --pro output/pro_forehand_strokes.csv
```

The pro's clip must be filmed from the same angle as yours, or the comparison isn't fair.

### Ask Claude to coach you

Open Claude Code in this folder and try:

> Read output/report.md and the stroke CSVs. Explain my one cue like a tennis coach,
> give me a 15-minute drill for it, and tell me what number should change in my retest.

---

## Step 3b: Player profile

### The concepts, in plain words

**Calibration (real units).** Torso lengths are fair, but hard to picture. Your
torso is about 29% of your height, so once the app knows your height it can turn
torso lengths into metres and speeds into metres per second. Sports scientists
call these **anthropometric ratios**.

**Swing path = style.** The angle the wrist travels up through the ball shows your
style: under 15° is a flat drive, 15 to 30° is balanced, over 30° is topspin. Tour
players cover the whole range, so the profile **describes** your style and never
tells you to change it.

**Style-aware feedback.** The profile only compares you with tour numbers on things
every good player shares, whatever their style: a consistent contact point,
reaching up on the serve, and using the legs. Spin and swing shape stay yours.

**Know your sources.** `reference/tour_reference.json` lists every tour number with
the study it came from. Lab studies use 3D motion capture, while a phone sees 2D,
so treat tour numbers as a rough guide and your own progress as the real test.

**Keep personal data out of git.** Your details go in `player.json`, which is in
`.gitignore`, because this repo is public.

### Run it

```bash
cp player.example.json player.json    # once, then edit it with your height, hand and style
uv run player_profile.py output/*_strokes.csv
```

The profile is printed and saved as `output/profile.md`.
