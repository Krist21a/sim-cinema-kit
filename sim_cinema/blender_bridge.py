"""Launch a local, background Blender process. No bpy dependency in the kit."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import numpy as np


def render_cycles(
    trace,
    timeline,
    directory,
    stage,
    *,
    blender=None,
    size=(960, 540),
    samples=8,
    threads=4,
    units_per_metre=1.0,
    render=True,
):
    """Bake named world transforms, reload the saved scene, and export evaluated poses.

    stage is a trusted Blender setup script or a .blend with unparented,
    unanimated objects named after trace.bodies. Use a dedicated output folder.
    """
    stage = Path(stage).resolve(strict=True)
    out = Path(directory).resolve()
    if stage.suffix.lower() not in (".blend", ".py") or stage == out / "scene.blend":
        raise ValueError("Supply a .py stage or a separate .blend file")
    if min(*size, samples, threads, units_per_metre) <= 0 or not np.isfinite(units_per_metre):
        raise ValueError("Expected positive dimensions, samples, threads and scale")
    if timeline.steps[-1] >= len(trace.xyz):
        raise ValueError("Timeline outside trace")
    out.mkdir(parents=True, exist_ok=True)
    np.savez(
        out / "poses.npz",
        xyz=trace.xyz[timeline.steps],
        quat=trace.quat[timeline.steps],
        names=trace.bodies,
        steps=timeline.steps,
        fps=timeline.fps,
        scale=units_per_metre,
    )
    exe = blender or os.environ.get("BLENDER") or "blender"
    cmd = [str(exe), "-b", "--factory-startup", "--disable-autoexec", "-t", str(threads)]
    if stage.suffix.lower() == ".blend":
        cmd.append(str(stage))
    cmd.extend(
        [
            "--python-exit-code",
            "1",
            "-P",
            str(Path(__file__).with_name("_cycles.py")),
            "--",
            str(out),
            str(stage),
            str(size[0]),
            str(size[1]),
            str(samples),
            str(int(render)),
        ]
    )
    log = out / "blender.log"
    with log.open("wb") as f:
        try:
            result = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, check=False)
        except FileNotFoundError as e:
            raise FileNotFoundError("Install Blender or set BLENDER to its executable") from e
    if result.returncode:
        raise RuntimeError(
            f"Blender failed (see {log}):\n{log.read_text('utf8', errors='replace')[-1400:]}"
        )
    return out / "evaluated.npz"
