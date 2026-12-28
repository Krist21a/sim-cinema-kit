"""Zero-data runnable demo for sim-cinema-kit.

Synthesizes a 4-second 720p showreel with:
- A 4-way counterfactual rollout split (3 stopped branches dim out)
- Real-time dual-curve load-transfer sparkline + impulse arrow
- Optical title card reveal
- Contact-triggered stereo foley WAV with hush() breath
- Self-contained interactive HTML screening room
"""
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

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
from sim_cinema.foley import synthesize_click

OUT = Path(__file__).resolve().parent / "out"
W, H, FPS = 1280, 720, 24
DUR = 4.0
N_FRAMES = int(FPS * DUR)


def make_rollout_tile(k: int, t: float, stopped: bool) -> Image.Image:
    im = Image.new("RGB", (640, 360), (242, 240, 249))
    d = ImageDraw.Draw(im)
    for gx in range(0, 640, 48):
        d.line((gx, 0, gx, 360), fill=(224, 220, 236), width=1)
    for gy in range(0, 360, 48):
        d.line((0, gy, 640, gy), fill=(224, 220, 236), width=1)
    colors = [(120, 120, 145), (165, 118, 198), (112, 64, 224), (105, 130, 165)]
    progress = min(t, 0.9 if k == 0 else (1.1 if k == 1 else (0.75 if k == 3 else 2.2)))
    cx = int(120 + progress * 195)
    cy = 180 + int(np.sin(progress * 6.0 + k) * (10 if k == 2 else 22))
    d.rounded_rectangle((cx - 42, cy - 22, cx + 42, cy + 22), radius=10, fill=colors[k])
    d.text((22, 20), ["Hold", "Slow Down", "Compensate", "Slow + Comp."][k], fill=(32, 28, 44))
    return im


def main():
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
    for evt_t, _, _ in events:
        mixer.place_contact(evt_t, click, gain_db=-8.0, tag="contact_edge")
    # Dramatic breath + hero click at release (t = 2.30 s)
    mixer.hush(2.30, duck_db=-14.0)
    mixer.place_contact(2.30, synthesize_click(48000, 2150.0, 22.0), gain_db=-4.0, tag="release_click")
    wav_path = mixer.render_wav(OUT / "demo_mix.wav", cue_csv=OUT / "demo_cues.csv")

    # 2. Compose video frames deterministically
    video_path = OUT / "demo.mp4"
    with VideoEncoder(video_path, size=(W, H), fps=FPS, audio_path=wav_path, crf=22, title="sim-cinema-kit demo", artist="Krist21a") as enc:
        for n in range(N_FRAMES):
            t = n / FPS
            if t < 1.5:
                stopped = (t > 0.90, t > 1.10, False, t > 0.75)
                tiles = [make_rollout_tile(k, t, stopped[k]) for k in range(4)]
                im = split_quad(tiles, stopped_flags=stopped, dim_amount=0.82, stopped_label="Stopped")
                draw_label(im, "Counterfactual Rollouts  /  4-Way Split", (42, H - 52), t, 1.45, size=24, dark_text=True)
                draw_watermark(im, "sim-cinema-kit", dark_text=True)
            elif t < 2.8:
                im = Image.new("RGB", (W, H), (18, 17, 26))
                d = ImageDraw.Draw(im)
                d.line((120, 390, 1160, 390), fill=(52, 48, 70), width=2)
                # Animated handover block
                bx = int(420 + (t - 1.5) * 180)
                d.rounded_rectangle((bx - 60, 310, bx + 60, 390), radius=12, fill=(192, 165, 255))
                draw_impulse_arrow(im, (bx - 130, 350), (bx - 68, 350), "125 N", fade=ramp(1.5, 1.7, t) * (1.0 - ramp(2.1, 2.3, t)))
                draw_sparkline(
                    im, ts,
                    [("R", giver, (224, 207, 168)), ("L", recv, (194, 163, 255))],
                    t_now=t, t_range=(1.4, 2.8), y_max=1.0,
                    event_t=2.30, event_label="release",
                    box=(W - 380, H - 140, W - 28, H - 28),
                    fade=1.0,
                )
                draw_label(im, "Force-Gated Transfer  /  0.80 N Load", (42, H - 52), t - 1.5, 1.25, size=24)
                draw_watermark(im, "sim-cinema-kit", dark_text=False)
            else:
                im = optical_title_card("sim-cinema-kit", "Deterministic Simulation Showreels", t - 2.8, size=(W, H))
            enc.write(im)

    # 3. Generate interactive HTML screening room
    html_path = build_storyboard_html(
        {
            "title": "sim-cinema-kit Demo Reel",
            "author": "Krist21a",
            "video_src": "demo.mp4",
            "description": "Zero-data minimal demo showcasing quad counterfactual dimming, real-time telemetry sparklines, hush() foley, and optical title cards.",
            "chapters": [
                {"time": 0.0, "tc": "00:00", "label": "4-Way Split"},
                {"time": 1.5, "tc": "00:01.5", "label": "Load Transfer"},
                {"time": 2.8, "tc": "00:02.8", "label": "Title Card"},
            ],
            "shots": [
                {"tc": "00:00–00:01.5", "t0": 0.0, "name": "Counterfactual Rollouts", "note": "Stopped branches desaturate automatically."},
                {"tc": "00:01.5–00:02.8", "t0": 1.5, "name": "Telemetry Overlay", "note": "Live twin load curve synchronized to rising-edge foley."},
                {"tc": "00:02.8–00:04.0", "t0": 2.8, "name": "Optical End Card", "note": "Smooth blur-to-sharp typography reveal."},
            ],
        },
        OUT / "storyboard.html",
    )
    print(f"Done! Video: {video_path} ({video_path.stat().st_size/1e3:.1f} KB) | HTML: {html_path}")


if __name__ == "__main__":
    main()
