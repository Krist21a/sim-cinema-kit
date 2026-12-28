# sim-cinema-kit

[![Pipeline checks](https://github.com/Krist21a/sim-cinema-kit/actions/workflows/checks.yml/badge.svg)](https://github.com/Krist21a/sim-cinema-kit/actions/workflows/checks.yml)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue?style=flat-square)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)

[中文](README.zh-CN.md) · [Real experiment](examples/real_contact/) · [Checks](https://github.com/Krist21a/sim-cinema-kit/actions/workflows/checks.yml) · [Production case study](https://krist21a.github.io/reel.html)

**Turn simulation samples into a film you can audit.** Record named MuJoCo bodies and contact forces, map integration steps to frames, render in Blender Cycles, and publish a film with contact-driven sound effects and an interactive timeline. The core also works standalone with existing renders.

![Two pendulums strike a stop. The strip tracks each contact independently.](assets/twin-impact.gif)

*Twin impact* runs locally from a small MJCF and a procedural studio. The preview is silent; the rendered MP4 carries four spatially panned, synthesized impacts. No account, external dataset or GPU required.

## What is checked (fail-closed)

Every run of the full pipeline re-checks the artifacts it produced rather than trusting the render script:

| Stage | Guarantee verified in [`verify.py`](sim_cinema/verify.py) |
|---|---|
| **Frame map** | Every output frame & layer maps to an exact integer physics step with `< 1e-9 s` clock error |
| **Blender Cycles poses** | Saved `.blend` is reopened and evaluated world transforms match MuJoCo within **`≤ 1 µm`** position and **`≤ 10 µrad`** orientation (quaternion double-cover safe) |
| **Decoded MP4 & AAC sync** | Full frame-by-frame decode, thumbnail agreement, exact frame count, and stereo AAC cue offset within **`≤ 48 samples`** (`1 ms` at 48 kHz) |
| **Headless CI** | Tested on Ubuntu & Windows (core, no MuJoCo) plus full Ubuntu **MuJoCo → CPU Cycles → decode → `--verify-only`** |

> These checks verify frame centres and export timing. They do not certify physical model accuracy, contact safety, or subframe motion. Rendered pixels may vary across platforms.

## Quickstart

Use a Python 3.10+ virtual environment from the repository root. The core installs NumPy, SciPy, Pillow and `imageio-ffmpeg` (set `IMAGEIO_FFMPEG_EXE` if you need a custom FFmpeg with libx264 and AAC).

### A. Full pipeline: MuJoCo → Cycles → Audit

Install a standalone Blender with Cycles and NumPy (Blender 4.5 LTS is tested locally). Put `blender` on `PATH`, set `BLENDER`, or pass `--blender "/path/to/blender"`.

```sh
python -m pip install -e ".[sim]"
python examples/real_contact/run.py
python examples/real_contact/run.py --verify-only
python examples/real_contact/run.py --post-only --style paper --credit "Example Lab"
```

- `--post-only` reuses rendered PNGs and rebuilds post-production files. Use a separate `--out DIR` for each independent run (and pass the same `--font` to `--verify-only` if customized).
- `--quick` renders the same 84 frames at 480×270 / 1 sample for CI. The default is 960×540 with denoising (a few minutes on CPU).

In [`impact.xml`](examples/real_contact/impact.xml), two pendulums hit opposite sides of a fixed stop across 2,200 MuJoCo steps (0.5 ms each). The film retimes 1.1 s of simulation to 3.5 s at 24 fps anchored on 1 N crossings: the first two impacts are **37 ms** apart in simulation and **125 ms** apart on screen, each keeping its own force channel.

| In `examples/real_contact/out/` | What to inspect |
|---|---|
| `storyboard.html`, `impact.mp4`, `storyboard.json` | Interactive playback and contact jumps (keep CSVs alongside for source links) |
| `trace.npz`, `frames.csv` | Per-step poses and forces, plus the integer frame-to-step map |
| `scene.blend`, `frames/`, `evaluated.npz` | Editable scene, Cycles PNGs and reloaded Blender world transforms |
| `impact.wav`, `cues.csv` | Stereo 48 kHz synthesized foley and event times |
| `verification.json` | Replay check, frame-centre pose/angle errors, decoded frames and AAC offsets |

### B. Core only (5 s smoke test, no Blender or MuJoCo)

```sh
python -m pip install -e .
python examples/minimal_demo.py
```

Open `examples/out/storyboard.html` beside `demo.mp4` (also writes WAV and cue CSV). This 4 s, 96-frame test uses **synthetic** tiles and four rising-edge pulses plus one manual release cue; no physics engine runs here.

## Adapt to another project

Follow the pattern in [`examples/real_contact/run.py`](examples/real_contact/run.py):

### 1. Record MuJoCo or wrap an existing log

```python
from sim_cinema import record, Trace

trace = record(model, data, steps=2200, bodies=["left", "right"], contacts=pairs)
# Or wrap an existing log: uniform dt, metres, wxyz unit quaternions, nonnegative forces (N)
```

Each contact channel maps to a pair of named geoms. An optional control callback updates inputs per step and advances the supplied `data`. See [`mujoco_io.py`](sim_cinema/mujoco_io.py) and [`timeline.py`](sim_cinema/timeline.py).

### 2. Map physics steps to frames

```python
from sim_cinema import Timeline, write_frames

timeline = Timeline.from_keys(fps=24, keys=[(0, 0), (23, 500), (47, 2000)])
write_frames("frames.csv", trace, timeline)
```

Each zero-based output frame selects an integer step. `movie_time(step)` interpolates the clock for subframe cues, held steps fire once, and `write_frames` tracks separate layers for splits and dissolves. Pure title cards carry no physics sample.

### 3. Render & reload poses in Blender Cycles

```python
from sim_cinema import render_cycles

render_cycles(trace, timeline, "out", stage="stage.py", size=(960, 540), samples=8, units_per_metre=1.0)
```

Provide a trusted stage `.py` script or a separate `.blend`. Each tracked body needs a matching unparented, unconstrained root with no prior animation or dynamics (parent artwork underneath). Match Z-up axes and set `units_per_metre` for scaled scenes. Blender frame 1 maps to movie frame 0. The worker saves, reopens, and exports evaluated transforms; pass `render=False` for a pose-only check. See [`blender_bridge.py`](sim_cinema/blender_bridge.py).

### 4. Detect contact cues & mix audio

```python
from sim_cinema import detect_contact_events, AudioMixer

cues = detect_contact_events(trace.forces, timeline.movie_time, min_gap_s=0.14)  # per channel by default
```

Use `contact_edges` for raw threshold crossings. `detect_contact_events` defaults to a **140 ms per-channel cooldown** (pass `cooldown="global"` for shared thinning or `min_gap_s=0` for every crossing) and accepts a sample rate in Hz for time-windowed peaks. `hush()` ducks only audio already placed on the music bus (the included examples contain no music).

### 5. Compose, publish & audit

Build the film and interactive player with `VideoEncoder` and `build_storyboard_html` (accepts relative media paths and HTTP(S) links), then audit with `check_frames`, `check_poses` and `check_media`. Only run Blender scripts you trust; generated scenes and media are excluded from the package.

## Styles, credits & agent CLI

Both examples start **unsigned**. No personal signature is inferred from the machine or Git account, and commands never prompt unless `--interactive` is passed.

| Preset | Canvas | Accent |
|---|---|---|
| `graphite` (default) | Dark graphite | Amber |
| `paper` | Warm white | Ochre |
| `marine` | Deep teal | Mint |

```sh
python examples/minimal_demo.py --interactive
python examples/real_contact/run.py --config examples/style.json --credit "Example Lab"
sim-cinema styles
sim-cinema resolve --config examples/style.json --style marine --credit "Example Lab"
```

<details>
<summary><b>JSON config schema & scoped Python API</b></summary>

The optional [JSON file](examples/style.json) accepts `preset`, `credit`, `font`, and six `#RRGGBB` fields: `background`, `panel`, `text`, `muted`, `accent`, `line`. CLI flags override JSON fields; individual colors override the preset; `--no-credit` clears a configured name. Set `--font` or `SIM_CINEMA_FONT` for a local CJK font (JSON font paths resolve relative to the JSON file). Styles affect overlays and the HTML page only; scene materials stay with the source artwork.

```python
from sim_cinema import build_storyboard_html, draw_watermark, load_style, optical_title_card

with load_style({"preset": "marine", "credit": "Example Lab"}).use():
    frame = optical_title_card("Impact", "Bench 01", 1.0)
    draw_watermark(frame)
    build_storyboard_html({"title": "Impact", "video_src": "impact.mp4"}, "index.html")
```

</details>

## Tests & origin

```sh
python -m unittest discover -s tests -v
```

This kit grew out of [After Contact](https://krist21a.github.io/reel.html) by Krist21a. Its [THREADLOCK G scene report](https://github.com/Krist21a/THREADLOCK/blob/088bee485a157f5232fd97b00e68e9e28ca5ca1b/threadlock/cinema/checks/scene.json) records 49,152 body/frame comparisons with a maximum position deviation of `0.00003584 mm` (that result belongs to the [original shot](https://github.com/Krist21a/THREADLOCK/tree/088bee485a157f5232fd97b00e68e9e28ca5ca1b/threadlock/cinema); each new run generates its own `verification.json`).

[MIT](LICENSE) covers this code and the included original example. Linked films, third-party assets, fonts and tools retain their respective terms. No personal branding, footage or soundtrack is required.
