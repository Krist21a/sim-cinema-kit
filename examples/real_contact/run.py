"""Record, render and verify two independent impacts. Run from a source checkout."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
from experiment import HERE, plan, simulate
from PIL import Image, ImageDraw
from scipy.io import wavfile

from sim_cinema import (
    AudioMixer,
    Trace,
    VideoEncoder,
    build_storyboard_html,
    current_style,
    draw_watermark,
    load_style,
    render_cycles,
    write_frames,
)
from sim_cinema.compositor import load_font
from sim_cinema.foley import synthesize_click
from sim_cinema.style import resolve_args, style_args
from sim_cinema.verify import check_frames, check_media, check_poses, require


def save(path, obj):
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )


def picture(out, trace, clock, i):
    with Image.open(out / "frames" / f"frame_{i + 1:04d}.png") as src:
        frame = src.convert("RGB")
    style = current_style()
    step = int(clock.steps[i])
    # Render the instrument strip at one logical resolution for every export.
    band = Image.new("RGB", (960, 88), style.background)
    draw = ImageDraw.Draw(band)

    def label(x, y, s, px, color, bold=True):
        draw.text((x, y), s, font=load_font(px, bold), anchor="lm", fill=color)

    label(25, 28, "Twin impact", 23, style.text)
    label(25, 60, "MuJoCo   /   Slow motion", 15, style.muted, False)
    x0, x1 = 260, 663
    end = len(trace.xyz) - 1
    scale = 24 / max(trace.forces.max(), 1.0)
    for c, (name, color) in enumerate([("L", style.accent), ("R", style.text)]):
        y = 34 + c * 34
        label(225, y - 7, name, 16, color)
        draw.line((x0, y, x1, y), fill=style.line)
        # Include subframe spikes from every integration step up to this picture.
        pts = [
            (x0 + k * (x1 - x0) / end, y - f * scale)
            for k, f in enumerate(trace.forces[: step + 1, c])
        ]
        if len(pts) > 1:
            draw.line(pts, fill=color, width=2)
        label(682, y - 7, f"{trace.forces[step, c]:.1f} N", 16, color)
    x = x0 + step * (x1 - x0) / end
    draw.line((x, 10, x, 77), fill=style.muted, width=1)
    label(815, 27, "SIM TIME", 13, style.muted)
    label(815, 59, f"{step * trace.dt:.4f} s", 19, style.text)
    w, h = frame.size
    bh = round(w * band.height / band.width)
    frame.paste(band.resize((w, bh), Image.Resampling.LANCZOS), (0, h - bh))
    draw_watermark(frame)
    return frame


def mix(trace, clock, events):
    mixer = AudioMixer(clock.duration)
    for edge in events:
        ch = edge.channel
        gain = -4 + 10 * np.log10(edge.peak / max(trace.forces.max(), 1))
        mixer.place_contact(
            clock.movie_time(edge.step),
            synthesize_click(mixer.sr, (1280, 1920)[ch], 27),
            gain_db=float(gain),
            pan=(-0.65, 0.65)[ch],
            tag=trace.channels[ch],
        )
    return mixer


def screening(out, trace, clock, events):
    chapters = [dict(time=0.0, tc="00:00", label="Release")]
    shots = [
        dict(
            t0=0.0,
            tc="00:00",
            name="Release",
            note="Two hinged masses swing toward a fixed stop.",
            url="frames.csv",
        )
    ]
    for e in events:
        t = clock.movie_time(e.step)
        tc = f"00:{t:06.3f}"
        name = f"{trace.channels[e.channel].title()} impact"
        chapters.append(dict(time=t, tc=tc, label=name))
        shots.append(
            dict(
                t0=t,
                tc=tc,
                name=name,
                url="cues.csv",
                note=f"Step {e.step} · {e.step * trace.dt:.4f} s in simulation · {e.peak:.1f} N peak",
            )
        )
    manifest = dict(
        title="Twin impact",
        video_src="impact.mp4",
        author=current_style().credit,
        description="MuJoCo · 0.5 ms steps · Cycles · slow motion. The strip shows instantaneous normal force. Each click marks a 1 N crossing.",
        chapters=chapters,
        shots=shots,
    )
    save(out / "storyboard.json", manifest)
    build_storyboard_html(manifest, out / "storyboard.html")


def compose(out, trace, clock, events):
    write_frames(out / "frames.csv", clock.rows(trace))
    mixer = mix(trace, clock, events)
    wav = mixer.render_wav(out / "impact.wav", cue_csv=out / "cues.csv")
    size = picture(out, trace, clock, 0).size
    with VideoEncoder(
        out / "impact.mp4", size=size, fps=clock.fps, audio_path=wav, crf=17, title="Twin impact"
    ) as enc:
        for i in range(len(clock.steps)):
            enc.write(picture(out, trace, clock, i))
    screening(out, trace, clock, events)
    settings = asdict(current_style())
    settings.pop("font")  # Do not publish local paths.
    save(out / "style.json", settings)


def verify(out):
    fresh = simulate()
    trace = Trace.load(out / "trace.npz")
    require(
        (trace.bodies, trace.channels, trace.dt) == (fresh.bodies, fresh.channels, fresh.dt),
        "Unexpected trace schema",
    )
    for key in ("xyz", "quat", "forces"):
        np.testing.assert_allclose(getattr(trace, key), getattr(fresh, key), atol=1e-8, rtol=1e-7)
    clock, events = plan(fresh)
    count = check_frames(out / "frames.csv", clock.rows(fresh))
    geometry = check_poses(fresh, clock, out / "evaluated.npz")
    with (out / "cues.csv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    require(len(rows) == len(events), "Unexpected cue count")
    times = []
    sr, y = wavfile.read(out / "impact.wav")
    require(sr == 48000 and y.ndim == 2, "Wrong audio format")
    for row, event in zip(rows, events):
        t = clock.movie_time(event.step)
        times.append(t)
        require(
            abs(float(row["time_s"]) - t) < 0.51e-6 and row["tag"] == fresh.channels[event.channel],
            "Wrong cue time or channel",
        )
        pcm = y[round(t * sr) : round((t + 0.015) * sr)].astype(float)
        energy = np.linalg.norm(pcm, axis=0)
        require(np.any(pcm[:48]) and energy.argmax() == event.channel, "Missing or reversed impact")
    manifest = json.loads((out / "storyboard.json").read_text(encoding="utf8"))
    require([ch["time"] for ch in manifest["chapters"]] == [0.0, *times], "Chapter drift")
    require([sh["t0"] for sh in manifest["shots"]] == [0.0, *times], "Shot drift")
    require(
        (out / "storyboard.html").is_file() and manifest["video_src"] == "impact.mp4",
        "Missing player",
    )
    size = picture(out, trace, clock, 0).size
    media = check_media(
        out / "impact.mp4",
        fps=clock.fps,
        count=count,
        size=size,
        wav=out / "impact.wav",
        cues=times,
        reference=lambda i: picture(out, trace, clock, i),
    )
    report = dict(
        simulation_steps=len(fresh.xyz) - 1,
        step_s=fresh.dt,
        force_crossing_steps=[e.step for e in events],
        pose_check=geometry,
        media=media,
    )
    save(out / "verification.json", report)
    print(json.dumps(report, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "out")
    parser.add_argument("--blender", help="Path to the Blender executable, or set BLENDER")
    parser.add_argument("--threads", type=int, default=4)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--quick",
        action="store_true",
        help="480x270, one sample, same physics and full frame count",
    )
    mode.add_argument(
        "--post-only", action="store_true", help="Reuse existing validated poses and PNG files"
    )
    mode.add_argument(
        "--verify-only",
        action="store_true",
        help="Repeat simulation and check an existing output folder",
    )
    style_args(parser)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.verify_only:
        with load_style(out / "style.json", font=args.font).use():
            verify(out)
        return
    with resolve_args(args).use():
        trace = Trace.load(out / "trace.npz") if args.post_only else simulate()
        clock, events = plan(trace)
        if not args.post_only:
            trace.save(out / "trace.npz")
            render_cycles(
                trace,
                clock,
                out,
                HERE / "stage.py",
                blender=args.blender,
                size=(480, 270) if args.quick else (960, 540),
                samples=1 if args.quick else 5,
                threads=args.threads,
            )
        check_poses(trace, clock, out / "evaluated.npz")
        compose(out, trace, clock, events)
        verify(out)


if __name__ == "__main__":
    main()
