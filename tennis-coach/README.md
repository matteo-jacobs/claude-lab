# Tennis Coach 🎾

A Carv-style coach for tennis, built one step at a time while learning how it works.
It is based on NextWork's "Build an AI Tennis Coach" project, plus extras: automation,
progress tracking over sessions, and live audio feedback while you play.

## The roadmap

| Step | What you get | Main concept |
|---|---|---|
| **1. Pose lab** (this step) | Your skeleton drawn on a video, plus raw body data | Pose estimation, virtual environments |
| 2. Strokes into numbers | Each stroke found automatically and measured | Peak detection, turning motion into metrics |
| 3. Coach report | Compare with a pro, get one cue, refilm, check it worked | Fair before/after testing |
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
