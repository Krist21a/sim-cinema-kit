# sim-cinema-kit

[中文](README.zh-CN.md) · [Real experiment](examples/real_contact/) · [Checks](https://github.com/Krist21a/sim-cinema-kit/actions/workflows/checks.yml) · [Production case study](https://krist21a.github.io/reel.html)

**Turn simulation samples into a film you can audit.** Record named MuJoCo bodies and contact forces, map integration steps to frames, render in Blender Cycles, and publish a film with contact-driven sound effects and an interactive timeline. The core can also work with existing renders.

![Two pendulums strike a stop. The strip tracks each contact independently.](assets/twin-impact.gif)

*Twin impact* runs locally from a small MJCF and a procedural studio. The preview is silent. The MP4 has four spatially panned, synthesized impacts. No account, external dataset or GPU required.

## Start with the core

Run from this repository in a Python 3.10+ virtual environment. The core installs NumPy, SciPy, Pillow and imageio-ffmpeg. On common platforms the latter includes FFmpeg. If needed, set `IMAGEIO_FFMPEG_EXE` to an FFmpeg build with libx264 and AAC.

```sh
python -m pip install -e .
python examples/minimal_demo.py
```

Open `examples/out/storyboard.html` beside `demo.mp4`. The command also writes a WAV and cue CSV. This 4 s, 96-frame smoke test uses **synthetic** tiles and sensor pulses. Four rising edges trigger clicks. One release cue is placed manually. No simulation engine runs here.

## Choose a look and credit

Both examples start **unsigned**. Pick a look in a terminal or supply settings directly.

```sh
python examples/minimal_demo.py --interactive
python examples/minimal_demo.py --style paper --credit "Example Lab"
python examples/minimal_demo.py --config examples/style.json --no-credit
```

| Preset | Canvas | Accent |
|---|---|---|
| `graphite` (default) | Dark graphite | Amber |
| `paper` | Warm white | Ochre |
| `marine` | Deep teal | Mint |

**Agents and scripts** can inspect choices and validate settings as JSON before rendering. Use only a supplied display name. No personal signature is inferred from the machine or Git account. Neither command prompts unless explicitly requested.

```sh
sim-cinema styles
sim-cinema resolve --config examples/style.json --style marine --credit "Example Lab"
python examples/real_contact/run.py --config examples/style.json --credit "Example Lab"
```

The optional [JSON file](examples/style.json) accepts `preset`, `credit`, `font` and six `#RRGGBB` fields named `background`, `panel`, `text`, `muted`, `accent`, `line`. Explicit flags override the corresponding fields. A preset supplies the base colors and individual colors override them. `--no-credit` clears a configured name. Set `--font` or `SIM_CINEMA_FONT` for a local CJK font. JSON font paths are relative to the JSON file.

Styles apply to graphics and the HTML page. Scene materials stay with the source artwork. The examples apply the credit to the corner, MP4 artist and player. To use a style in Python, scope it to one export.

```python
from sim_cinema import build_storyboard_html, draw_watermark, load_style, optical_title_card

with load_style({"preset": "marine", "credit": "Example Lab"}).use():
    frame = optical_title_card("Impact", "Bench 01", 1.0)
    draw_watermark(frame)
    build_storyboard_html({"title": "Impact", "video_src": "impact.mp4"}, "index.html")
```

## Run the real pipeline

Install a standalone Blender with Cycles and NumPy. Blender 4.5 LTS is tested locally. Put `blender` on PATH, set `BLENDER`, or pass `--blender "/path/to/blender"`. MuJoCo is an optional Python extra. Run the first two commands for the full experiment.

```sh
python -m pip install -e ".[sim]"
python examples/real_contact/run.py
python examples/real_contact/run.py --verify-only
python examples/real_contact/run.py --post-only --style paper --credit "Example Lab"
```

The last command reuses rendered PNGs and replaces the post-production files. Use a separate `--out DIR` for each independent run. If using a custom font, pass it again to verification. `--quick` renders the same 84 frames at 480×270 and one sample for CI. The default is 960×540 with denoising. A CPU render can take several minutes.

The [two pendulums](examples/real_contact/impact.xml) hit opposite sides of a fixed stop. MuJoCo takes 2,200 steps of 0.5 ms each. The film maps 1.1 s of simulation to 3.5 s at 24 fps. The 1 N crossings anchor the slow-motion frames. The first two contacts are 37 ms apart in simulation and 125 ms apart on screen. Each channel keeps its own event. The strip shows instantaneous normal forces. Shot notes report local peaks.

| In `examples/real_contact/out/` | What to inspect |
|---|---|
| `storyboard.html`, `impact.mp4`, `storyboard.json` | Play the film and jump to a contact. Keep the CSVs alongside for source links. |
| `trace.npz`, `frames.csv` | Poses and forces at every step, plus the frame-to-step map |
| `scene.blend`, `frames/`, `evaluated.npz` | Editable scene, Cycles images and reloaded world transforms |
| `impact.wav`, `cues.csv` | Stereo 48 kHz sound design and event times |
| `verification.json` | Simulation replay, frame-centre position and angle errors, decoded frames and cue offsets |

## Adapt to another project

1. [Record](sim_cinema/mujoco_io.py) with `record(model, data, steps, bodies, contacts)`. Map each channel to a pair of named geoms. A control callback can update inputs per step. The recorder advances the supplied data. To use an existing log, construct [Trace](sim_cinema/timeline.py) with uniform time steps, world XYZ in metres, unit quaternions in **wxyz** order and nonnegative normal forces in newtons.
2. Use `Timeline.from_keys(fps, [(0, 0), (23, 500), (47, 2000)])` for a retimed shot. Each zero-based output frame selects an integer step. `movie_time(step)` interpolates the clock for subframe cues. Held steps fire once. `write_frames` accepts separate layers for splits and dissolves. List only actual source contributions. Pure title cards have no physics sample.
3. Pass a trusted stage script or separate .blend to [render_cycles](sim_cinema/blender_bridge.py). Give each tracked body a matching unparented, unconstrained root without prior animation or dynamics. Parent artwork to that root. Match Z-up axes and set `units_per_metre` for scaled scenes. Blender frame 1 corresponds to movie frame 0. The worker saves and reopens the scene before reading evaluated transforms. Use `render=False` for a pose-only check.
4. Use `contact_edges` for raw threshold crossings, or `detect_contact_events` for mapped cues. A 140 ms cooldown now applies **per channel**. Choose `cooldown="global"` for shared thinning or `min_gap_s=0` for every crossing. Pass the sample rate in Hz for a time-based local peak. `hush()` only affects material already on the music bus. The examples contain no music.
5. Compose and verify using the [complete driver](examples/real_contact/run.py). The player accepts relative media paths and HTTP(S) links. Only run Blender scripts you trust. Generated media and scenes are excluded from the package.

## Evidence and scope

```sh
python -m unittest discover -s tests -v
```

The real example repeats the simulation and checks the frame table, saved-scene poses, cue channels, WAV, MP4 thumbnails, frame count and AAC timing. Limits include 1 µm position, 10 µrad orientation and 48 audio samples at 48 kHz. These checks cover frame centres and export timing. They do not certify physical accuracy, contact safety or subframe motion. Rendered pixels can vary by platform.

The project grew out of [After Contact](https://krist21a.github.io/reel.html) by Krist21a. Its [THREADLOCK G scene report](https://github.com/Krist21a/THREADLOCK/blob/088bee485a157f5232fd97b00e68e9e28ca5ca1b/threadlock/cinema/checks/scene.json) records 49,152 body/frame comparisons and a maximum position deviation of 0.00003584 mm. That result belongs to the [original shot](https://github.com/Krist21a/THREADLOCK/tree/088bee485a157f5232fd97b00e68e9e28ca5ca1b/threadlock/cinema). Each new run produces its own report.

[MIT](LICENSE) covers this code and the included original example. The preview comes from Twin impact. Linked films, third-party assets, fonts and tools retain their respective terms. No personal branding, footage or soundtrack is required.
