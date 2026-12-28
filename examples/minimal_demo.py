"""Zero-data runnable demo for sim-cinema-kit.

Synthesizes a 4-second 720p showreel with:
- A 4-way counterfactual rollout split (3 stopped branches dim out)
- Real-time dual-curve load-transfer sparkline + impulse arrow
- Optical title card reveal
- Contact-triggered stereo foley WAV with stereo panning
- Local interactive HTML screening room
"""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor, ImageDraw

from sim_cinema import (
    AudioMixer,
    VideoEncoder,
    build_storyboard_html,
    detect_contact_events,
    draw_impulse_arrow,
    draw_label,
    draw_sparkline,
    draw_watermark,
    optical_title_card,
    ramp,
    split_quad,
)
from sim_cinema.compositor import load_font
from sim_cinema.foley import synthesize_click
from sim_cinema.style import current_style, resolve_args, style_args
from sim_cinema.verify import check_media

OUT = Path(__file__).resolve().parent / "out"
W, H, FPS = 1280, 720, 24
DUR = 4.0
N_FRAMES = int(FPS * DUR)


def make_rollout_tile(k: int, t: float) -> Image.Image:
    im = Image.new("RGB", (640, 360), current_style().panel)
    d = ImageDraw.Draw(im)
    for gx in range(0, 640, 48):
        d.line((gx, 0, gx, 360), fill=current_style().line, width=1)
    for gy in range(0, 360, 48):
        d.line((0, gy, 640, gy), fill=current_style().line, width=1)
    colors = [(117, 121, 120), (114, 133, 122), current_style().accent, (84, 107, 115)]
    progress = min(t, 0.9 if k == 0 else (1.1 if k == 1 else (0.75 if k == 3 else 2.2)))
    cx = int(120 + progress * 195)
    cy = 180 + int(np.sin(progress * 6.0 + k) * (10 if k == 2 else 22))
    d.rounded_rectangle((cx - 42, cy - 22, cx + 42, cy + 22), radius=10, fill=colors[k])
    d.text(
        (22, 20),
        ["Hold", "Slow Down", "Compensate", "Slow + Comp."][k],
        font=load_font(21),
        fill=current_style().text,
    )
    return im


def build(OUT):
    theme = current_style()
    accent = ImageColor.getrgb(theme.accent)
    OUT.mkdir(parents=True, exist_ok=True)
    # 1. Generate synthetic contact-force telemetry and data-driven foley WAV
    ts = np.linspace(0.0, DUR, 400)
    giver = 0.80 * (1.0 - np.clip((ts - 1.6) / 0.7, 0.0, 1.0))
    recv = 0.80 * np.clip((ts - 1.5) / 0.7, 0.0, 1.0)
    fake_foot_force = np.zeros((400, 1), dtype=np.float32)
    for idx in (40, 95, 155, 225):
        fake_foot_force[idx : idx + 6, 0] = 28.0

    mixer = AudioMixer(DUR, sr=48000)
    click = synthesize_click(sr=48000, freq=1780.0, decay_ms=16.0)
    events = detect_contact_events(fake_foot_force, lambda i: float(ts[i]), threshold=12.0)
    for i, (evt_t, _, _) in enumerate(events):
        mixer.place_contact(
            evt_t, click, gain_db=-8.0, pan=(-0.55 if i % 2 == 0 else 0.55), tag="contact_edge"
        )
    # An explicit editorial cue, separate from the four sensor edges.
    mixer.place_contact(
        2.30, synthesize_click(48000, 2150.0, 22.0), gain_db=-4.0, tag="release_click"
    )
    wav_path = mixer.render_wav(OUT / "demo_mix.wav", cue_csv=OUT / "demo_cues.csv")

    # 2. Compose video frames deterministically
    video_path = OUT / "demo.mp4"
    with VideoEncoder(
        video_path, size=(W, H), fps=FPS, audio_path=wav_path, crf=22, title="sim-cinema-kit demo"
    ) as enc:
        for n in range(N_FRAMES):
            t = n / FPS
            if t < 1.5:
                stopped = (t > 0.90, t > 1.10, False, t > 0.75)
                tiles = [make_rollout_tile(k, t) for k in range(4)]
                im = split_quad(
                    tiles,
                    stopped_flags=stopped,
                    dim_amount=0.82,
                    stopped_label="Stopped",
                    size=(W, H),
                )
                draw_label(
                    im,
                    "Synthetic Rollouts  /  4-Way Split",
                    (42, H - 52),
                    t,
                    1.45,
                    size=24,
                    dark_text=theme.light,
                )
            elif t < 2.8:
                im = Image.new("RGB", (W, H), theme.background)
                d = ImageDraw.Draw(im)
                d.line((120, 390, 1160, 390), fill=(76, 81, 80), width=2)
                # Animated handover block
                bx = int(420 + (t - 1.5) * 180)
                d.rounded_rectangle((bx - 60, 310, bx + 60, 390), radius=12, fill=accent)
                draw_impulse_arrow(
                    im,
                    (bx - 130, 350),
                    (bx - 68, 350),
                    "125 N",
                    fade=ramp(1.5, 1.7, t) * (1.0 - ramp(2.1, 2.3, t)),
                )
                draw_sparkline(
                    im,
                    ts,
                    [("R", giver, ImageColor.getrgb(theme.text)), ("L", recv, accent)],
                    t_now=t,
                    t_range=(1.4, 2.8),
                    y_max=1.0,
                    event_t=2.30,
                    event_label="release",
                    box=(W - 380, H - 140, W - 28, H - 28),
                    fade=1.0,
                )
                draw_label(
                    im,
                    "Synthetic Transfer  /  0.80 N Load",
                    (42, H - 52),
                    t - 1.5,
                    1.25,
                    size=24,
                    dark_text=theme.light,
                )
            else:
                im = optical_title_card(
                    "sim-cinema-kit", "Deterministic Simulation Showreels", t - 2.8, size=(W, H)
                )
            draw_watermark(im, dark_text=theme.light)
            enc.write(im)

    # 3. Generate interactive HTML screening room
    html_path = build_storyboard_html(
        {
            "title": "sim-cinema-kit Demo Reel",
            "video_src": "demo.mp4",
            "description": "Synthetic data demo with four detected clicks and one manually timed release.",
            "chapters": [
                {"time": 0.0, "tc": "00:00", "label": "4-Way Split"},
                {"time": 1.5, "tc": "00:01.5", "label": "Load Transfer"},
                {"time": 2.8, "tc": "00:02.8", "label": "Title Card"},
            ],
            "shots": [
                {
                    "tc": "00:00–00:01.5",
                    "t0": 0.0,
                    "name": "Counterfactual Rollouts",
                    "note": "Stopped branches desaturate automatically.",
                },
                {
                    "tc": "00:01.5–00:02.8",
                    "t0": 1.5,
                    "name": "Telemetry Overlay",
                    "note": "Synthetic load curves with an editorial release cue at 2.30 s.",
                },
                {
                    "tc": "00:02.8–00:04.0",
                    "t0": 2.8,
                    "name": "Optical End Card",
                    "note": "Unbranded end slate with a short fade.",
                },
            ],
        },
        OUT / "storyboard.html",
    )
    check_media(
        video_path,
        fps=FPS,
        count=N_FRAMES,
        size=(W, H),
        wav=wav_path,
        cues=[event[0] for event in events] + [2.30],
    )
    print(
        f"Done! Video: {video_path} ({video_path.stat().st_size / 1e3:.1f} KB) | HTML: {html_path}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    style_args(parser)
    parser.add_argument("--out", type=Path, default=OUT)
    options = parser.parse_args()
    with resolve_args(options).use():
        build(options.out)
