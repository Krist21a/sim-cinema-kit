"""Original metre-scale studio rig, created inside Blender. The MuJoCo solver owns both poses."""

import math

import bpy
from mathutils import Vector

scene = bpy.context.scene
scene.world = bpy.data.worlds.new("Softbox")
scene.world.color = (0.15, 0.15, 0.14)
scene.cycles.max_bounces = 4
scene.cycles.use_denoising = True


def material(name, rgb, metal=0.0, rough=0.3):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*rgb, 1)
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Roughness"].default_value = rough
    return mat


ink = material("Onyx", (0.024, 0.027, 0.028), 0.65)
alloy = material("Titanium", (0.45, 0.46, 0.46), 0.84, 0.21)
amber = material("Amber", (0.88, 0.263, 0.021), 0.54, 0.22)
floor = material("Slate", (0.035, 0.041, 0.043), 0.16, 0.38)
brass = material("Champagne", (0.74, 0.43, 0.18), 0.76, 0.22)
mark = material("Calibration", (0.55, 0.56, 0.56), 0.35)
white = material("Porcelain", (0.84, 0.81, 0.74), 0.44, 0.15)


def finish(mat, loc, parent=None, bevel=0):
    ob = bpy.context.object
    ob.data.materials.append(mat)
    ob.parent = parent
    ob.location = loc
    if bevel:
        m = ob.modifiers.new("Machined edge", "BEVEL")
        m.width = bevel
        m.segments = 4
        m.harden_normals = True
        ob.modifiers.new("Normals", "WEIGHTED_NORMAL")
    return ob


def block(loc, dims, mat, bevel=0.003):
    bpy.ops.mesh.primitive_cube_add(size=1)
    bpy.context.object.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(mat, loc, bevel=bevel)


def rod(loc, r, h, mat, parent=None, axle=False):
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=r, depth=h)
    ob = finish(mat, loc, parent, bevel=min(0.0009, r * 0.3, h * 0.20))
    if axle:
        ob.rotation_euler.x = math.pi / 2
    return ob


block((0, 0, -0.025), (20, 20, 0.04), floor)
block((0, 0, 0.013), (0.84, 0.29, 0.036), ink, 0.014)
block((0, 0, 0.032), (0.814, 0.27, 0.003), alloy, 0.0012)
block((0, 0, 0.036), (0.81, 0.265, 0.006), ink, 0.002)
block((0, 0, 0.042), (0.13, 0.145, 0.006), alloy)
block((0, 0, 0.105), (0.072, 0.094, 0.122), alloy, 0.004)
block((0, -0.047, 0.105), (0.057, 0.002, 0.11), ink, 0.001)
for z in [0.071, 0.139]:
    rod((0, -0.049, z), 0.006, 0.003, brass, axle=True)
for i in range(-37, 38):
    length = 0.018 if i % 5 == 0 else 0.007
    block((i * 0.01, -0.118 + length / 2, 0.0392), (0.0008, length, 0.0003), mark, 0)
block((0, 0.083, 0.405), (0.334, 0.042, 0.032), alloy, 0.005)
for sign, name, mat in [(-1, "left", amber), (1, "right", white)]:
    x = sign * 0.080
    block((sign * 0.146, 0.083, 0.22), (0.029, 0.039, 0.37), ink, 0.005)
    block((sign * 0.146, 0.083, 0.05), (0.064, 0.074, 0.021), alloy)
    rod((x, 0.045, 0.405), 0.015, 0.09, alloy, axle=True)
    rod((x, 0, 0.405), 0.018, 0.026, ink, axle=True)
    rod((x, -0.015, 0.405), 0.012, 0.006, brass, axle=True)
    rod((x, -0.019, 0.405), 0.005, 0.003, ink, axle=True)
    bpy.ops.object.empty_add(type="PLAIN_AXES")
    root = bpy.context.object
    root.name = name
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=0.045)
    finish(mat, (0, 0, 0), root)
    bpy.ops.object.shade_smooth()
    rod((0, 0, 0.17), 0.0029, 0.26, alloy, root)
    rod((0, 0, 0.047), 0.010, 0.008, brass, root)
    rod((0, 0, 0.056), 0.006, 0.012, ink, root)


def aim(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()


bpy.ops.object.camera_add(location=(0.23, -1.63, 0.62))
camera = scene.camera = bpy.context.object
camera.data.lens = 58
aim(camera, (0, 0, 0.162))
for loc, energy, dims, rgb in [
    ((-0.48, -0.4, 0.85), 22, (0.56, 0.42), (1, 0.97, 0.93)),
    ((0.4, 0.24, 0.7), 19, (0.55, 0.16), (0.76, 0.9, 1)),
    ((0.17, -0.54, 0.32), 4, (0.08, 0.5), (0.97, 0.95, 0.90)),
    ((-0.42, 0.44, 0.28), 9, (0.65, 0.22), (1, 0.54, 0.21)),
]:
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.data.shape = "RECTANGLE"
    ob.data.size, ob.data.size_y = dims
    ob.data.energy = energy
    ob.data.color = rgb
    aim(ob, (0, 0, 0.155))
