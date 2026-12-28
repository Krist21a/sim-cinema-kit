"""Executed by Blender only. Keep the worker independent of the host venv."""

import runpy
import sys
from pathlib import Path

import bpy
import numpy as np


def main():
    folder, stage, width, height, samples, render = sys.argv[sys.argv.index("--") + 1 :]
    out = Path(folder)
    if Path(stage).suffix.lower() == ".py":
        bpy.ops.wm.read_factory_settings(use_empty=True)
        runpy.run_path(stage, run_name="__main__")
    scene = bpy.context.scene
    with np.load(out / "poses.npz", allow_pickle=False) as z:
        names = z["names"].tolist()
        xyz, quat, steps = z["xyz"], z["quat"], z["steps"]
        scale = float(z["scale"])
        scene.render.fps = int(z["fps"])
        scene.render.fps_base = 1.0
    scene.frame_start, scene.frame_end = 1, len(steps)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(samples)
    if int(samples) == 1:
        scene.cycles.use_denoising = False
    scene.cycles.seed = 7
    scene.render.resolution_x = int(width)
    scene.render.resolution_y = int(height)
    scene.render.resolution_percentage = 100
    scene.render.use_motion_blur = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.use_sequencer = False
    scene.render.use_border = False
    scene.render.use_file_extension = True
    for j, name in enumerate(names):
        obj = scene.objects[name]
        if obj.parent or obj.constraints or obj.animation_data or obj.rigid_body:
            raise ValueError(
                f"{name} must be an unparented root with no constraints, animation or dynamics"
            )
        obj.rotation_mode = "QUATERNION"
        last = None
        for i, (pos, q) in enumerate(zip(xyz[:, j], quat[:, j]), 1):
            if last is not None and np.dot(q, last) < 0:
                q = -q
            last = q
            obj.location = pos * scale
            obj.rotation_quaternion = q
            obj.keyframe_insert(data_path="location", frame=i)
            obj.keyframe_insert(data_path="rotation_quaternion", frame=i)
    scene.frame_set(1)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "scene.blend"))
    bpy.ops.wm.open_mainfile(filepath=str(out / "scene.blend"), load_ui=False)
    scene = bpy.context.scene
    result_xyz = np.empty_like(xyz, dtype=float)
    result_quat = np.empty_like(quat, dtype=float)
    for i in range(len(steps)):
        scene.frame_set(i + 1)
        graph = bpy.context.evaluated_depsgraph_get()
        for j, name in enumerate(names):
            matrix = scene.objects[name].evaluated_get(graph).matrix_world
            result_xyz[i, j] = np.array(matrix.translation) / scale
            result_quat[i, j] = matrix.to_quaternion()[:]
    np.savez(
        out / "evaluated.npz",
        xyz=result_xyz,
        quat=result_quat,
        steps=steps,
        names=names,
        fps=scene.render.fps,
        version=bpy.app.version_string,
    )
    if int(render):
        scene.render.filepath = str(out / "frames" / "frame_")
        bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
