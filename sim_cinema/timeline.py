"""One clock for images, measured forces and sound. SI units, zero-based rows."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class Trace:
    """Uniformly sampled world poses (metres, wxyz) and contact magnitudes (N)."""

    dt: float
    bodies: tuple[str, ...]
    channels: tuple[str, ...]
    xyz: np.ndarray
    quat: np.ndarray
    forces: np.ndarray

    def __post_init__(self):
        n, b = len(self.xyz), len(self.bodies)
        if not np.isfinite(self.dt) or self.dt <= 0 or n < 2 or not b:
            raise ValueError("Need a positive dt, a body and at least two states")
        for names in (self.bodies, self.channels):
            if len(set(names)) != len(names) or not all(names):
                raise ValueError("Expected unique, nonempty names")
        for data, shape in (
            (self.xyz, (n, b, 3)),
            (self.quat, (n, b, 4)),
            (self.forces, (n, len(self.channels))),
        ):
            if data.shape != shape or not np.isfinite(data).all():
                raise ValueError(f"Expected finite data of shape {shape}")
        if np.any(self.forces < 0) or not np.allclose(
            np.linalg.norm(self.quat, axis=-1), 1, atol=1e-6, rtol=0
        ):
            raise ValueError("Expected nonnegative contact forces and unit quaternions")

    @property
    def times(self):
        return np.arange(len(self.xyz)) * self.dt

    def save(self, path):
        np.savez_compressed(
            path,
            dt=self.dt,
            bodies=self.bodies,
            channels=self.channels,
            xyz=self.xyz,
            quat=self.quat,
            forces=self.forces,
        )

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as z:
            return cls(
                float(z["dt"]),
                tuple(z["bodies"].tolist()),
                tuple(z["channels"].tolist()),
                z["xyz"],
                z["quat"],
                z["forces"],
            )


@dataclass(frozen=True)
class Timeline:
    """A monotone shot. Output row n starts at n/fps. Frames select whole steps."""

    fps: int
    steps: np.ndarray

    def __post_init__(self):
        s = np.asarray(self.steps)
        if not isinstance(self.fps, int) or self.fps <= 0 or s.ndim != 1 or len(s) < 2:
            raise ValueError("Expected positive integer fps and at least two frames")
        if s.dtype.kind not in "iu" or np.any(s < 0) or np.any(s[1:] < s[:-1]) or s[0] == s[-1]:
            raise ValueError(
                "Expected nondecreasing, nonnegative integer steps with motion in time"
            )
        s = s.astype(np.int64, copy=True)
        s.setflags(write=False)
        object.__setattr__(self, "steps", s)

    @classmethod
    def from_keys(cls, fps, keys):
        """(zero-based frame, integration step) knots, including the last frame."""
        a = np.asarray(keys)
        if a.ndim != 2 or a.shape[1] != 2 or a.dtype.kind not in "iu" or len(a) < 2:
            raise ValueError("Expected at least two integer (frame, step) pairs")
        frames, steps = a.T
        if frames[0] != 0 or np.any(frames[1:] <= frames[:-1]) or np.any(steps[1:] < steps[:-1]):
            raise ValueError("Frame keys must start at zero and increase, steps may hold")
        return cls(
            fps, np.rint(np.interp(np.arange(frames[-1] + 1), frames, steps)).astype(np.int64)
        )

    @property
    def duration(self):
        return len(self.steps) / self.fps

    def movie_time(self, step):
        """Invert the sampled clock. A held event fires at its first appearance."""
        if not self.steps[0] <= step <= self.steps[-1]:
            raise ValueError("Event outside shot")
        j = int(np.searchsorted(self.steps, step))
        if self.steps[j] == step:
            return j / self.fps
        return (j - 1 + (step - self.steps[j - 1]) / (self.steps[j] - self.steps[j - 1])) / self.fps

    def rows(self, trace, source="trace.npz", layer="main", offset=0):
        if self.steps[-1] >= len(trace.xyz):
            raise ValueError("Frame exceeds trace")
        for i, step in enumerate(self.steps):
            yield dict(
                frame=i + offset,
                movie_s=(i + offset) / self.fps,
                layer=layer,
                source=source,
                step=int(step),
                physics_s=step * trace.dt,
            )


def write_frames(path, *layers):
    """Multiple sources may contribute at a frame. Use distinct layer IDs."""
    rows = sorted((r for layer in layers for r in layer), key=lambda r: (r["frame"], r["layer"]))
    if not rows or len({(r["frame"], r["layer"]) for r in rows}) != len(rows):
        raise ValueError("Missing or duplicate frame/layer")
    with Path(path).open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["frame", "movie_s", "layer", "source", "step", "physics_s"]
        )
        writer.writeheader()
        writer.writerows(rows)
