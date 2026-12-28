"""Fail-closed checks for frame tables, evaluated Blender poses, and decoded MP4s."""

from __future__ import annotations

import csv
import subprocess
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from scipy.io import wavfile
from scipy.signal import correlate


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_frames(path, expected):
    """Check all source layers, integer steps and time columns against a shot plan."""
    with Path(path).open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    plan = sorted(expected, key=lambda r: (r["frame"], r["layer"]))
    require(len(rows) == len(plan) > 0, "Frame table length mismatch")
    for row, ref in zip(rows, plan):
        for key in ("frame", "layer", "source", "step"):
            require(row[key] == str(ref[key]), f"Wrong {key} at frame {ref['frame']}")
        for key in ("movie_s", "physics_s"):
            require(abs(float(row[key]) - ref[key]) < 1e-9, f"Wrong {key} at frame {ref['frame']}")
    return len(rows)


def check_poses(trace, timeline, evaluated, *, position_tol_m=1e-6, rotation_tol_rad=1e-5):
    """Compare Blender world transforms to MuJoCo at the selected frame centres."""
    steps = timeline.steps
    with np.load(evaluated, allow_pickle=False) as z:
        require(
            np.array_equal(z["steps"], steps) and float(z["fps"]) == timeline.fps,
            "Blender clock mismatch",
        )
        require(tuple(z["names"]) == trace.bodies, "Body ordering mismatch")
        p, q = z["xyz"], z["quat"]
        require(
            p.shape == trace.xyz[steps].shape and q.shape == trace.quat[steps].shape,
            "Pose shape mismatch",
        )
        require(np.allclose(np.linalg.norm(q, axis=-1), 1, atol=1e-5, rtol=0), "Invalid rotation")
        pos = float(np.linalg.norm(p - trace.xyz[steps], axis=-1).max())
        ref = trace.quat[steps].astype(float)
        ref /= np.linalg.norm(ref, axis=-1, keepdims=True)
        q = q.astype(float) / np.linalg.norm(q.astype(float), axis=-1, keepdims=True)
        # q and -q are the same orientation. The chord is stable near zero.
        chord = np.minimum(np.linalg.norm(q - ref, axis=-1), np.linalg.norm(q + ref, axis=-1))
        angle = float(4 * np.arcsin(np.clip(chord.max() / 2, 0, 1)))
        require(
            pos <= position_tol_m and angle <= rotation_tol_rad,
            f"Pose drift: {pos} m / {angle} rad",
        )
        return dict(
            blender=str(z["version"]),
            body_frame_pairs=len(steps) * len(trace.bodies),
            max_position_m=pos,
            max_angle_rad=angle,
            position_limit_m=position_tol_m,
            angle_limit_rad=rotation_tol_rad,
        )


def check_media(video, *, fps, count, size, wav=None, cues=(), reference=None):
    """Decode every frame and optionally compare thumbnails and stereo AAC cue timing."""
    frames = imageio_ffmpeg.read_frames(str(video), pix_fmt="rgb24")
    worst = 0.0
    try:
        meta = next(frames)
        require(
            tuple(meta["size"]) == tuple(size) and abs(meta["fps"] - fps) < 0.01,
            "Unexpected movie format",
        )
        n = 0
        for n, buf in enumerate(frames, 1):
            require(n <= count, "Extra movie frame")
            if reference is not None:
                from PIL import Image

                actual = np.asarray(Image.frombytes("RGB", size, buf).resize((80, 45)), dtype=float)
                expected = np.asarray(reference(n - 1).convert("RGB").resize((80, 45)), dtype=float)
                worst = max(worst, float(np.abs(actual - expected).mean()))
        require(
            n == count and worst < 8, f"Movie mismatch: {n} frames, maximum thumbnail error {worst}"
        )
    finally:
        frames.close()
    report = dict(frames=n, fps=fps, size=list(size), duration_s=n / fps)
    if reference is not None:
        report["max_thumbnail_mae_8bit"] = worst
    if wav is None:
        return report
    sr, y = wavfile.read(wav)
    require(
        sr == 48000 and y.shape == (round(count / fps * sr), 2),
        "Expected duration-matched 48 kHz stereo WAV",
    )
    pcm = subprocess.check_output(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v",
            "error",
            "-xerror",
            "-i",
            str(video),
            "-map",
            "0:a:0",
            "-ar",
            str(sr),
            "-ac",
            "2",
            "-f",
            "f32le",
            "-",
        ]
    )
    decoded = np.frombuffer(pcm, dtype="<f4").reshape(-1, 2)
    require(abs(len(decoded) - len(y)) <= 1024, "Unexpected decoded audio length")
    errors = []
    for t in cues:
        # Look for a short transient around each cue in the encoded audio.
        start = round(t * sr)
        span = min(round(0.025 * sr), len(y) - start)
        require(start >= 0 and span >= 48, "Cue outside audio")
        a = max(0, start - 480)
        b = min(len(decoded), start + span + 480)
        channel = int(np.argmax(np.linalg.norm(y[start : start + span].astype(float), axis=0)))
        target = y[start : start + span, channel].astype(float)
        window = decoded[a:b, channel].astype(float)
        require(len(window) >= span and np.linalg.norm(target) > 0, "Missing cue in WAV")
        scores = correlate(window, target, mode="valid")
        energy = np.maximum(0, correlate(window**2, np.ones(span), mode="valid"))
        scores /= np.maximum(1e-12, np.sqrt(energy) * np.linalg.norm(target))
        err = a + int(scores.argmax()) - start
        require(abs(err) <= 48 and scores.max() > 0.7, f"Decoded cue mismatch near {t:.6f}s")
        errors.append(err)
    report["cue_offsets_samples"] = errors
    return report
