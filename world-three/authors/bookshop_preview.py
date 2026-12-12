"""Reproducible private Cycles study. Not a gameplay or frame-time test."""
import json
import math
import runpy
import sys
from pathlib import Path

import bpy
from mathutils import Vector


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "build/world-three/verify"


def enu(xyz):
    x, y, z = xyz
    return x, -z, y


def views(spec):
    fixed, = (camera for camera in spec["cameras"] if camera["id"] == "W1")
    yield "W1", enu(fixed["position"]), enu(fixed["target"]), fixed["vfov"]
    # Close approach, looking across the corner and down the public arcade.
    poses = ROOT / "bindings/world/south-shops/review-124-poses.json"
    near = json.loads(poses.read_text(encoding="utf8"))["poses"]["R8"]
    p, yaw = near["pos"], near["yaw"]
    eye = (p["x"]+.5, p["z"]+.5, fixed["position"][1])
    yield "R8", eye, Vector(eye)+Vector((-math.sin(yaw), math.cos(yaw), 0)), 72
    yield "fold", (220.3,-508.5,-12.98), (223.65,-504.04,-12.85), 49
    yield "walk", (223.93,-509.1,-12.93), (222.4,-502.,-12.93), 66


def studio(scene, seat):
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 12
    scene.cycles.max_bounces = 5
    scene.cycles.use_denoising = False
    scene.cycles.seed = 406
    scene.render.resolution_percentage = 100
    scene.render.resolution_x, scene.render.resolution_y = 960, 540
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.world = bpy.data.worlds.new('Diffuse sky')
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get('Background')
    bg.inputs[0].default_value = (.55, .76, 1., 1.)
    bg.inputs[1].default_value = .79
    bpy.ops.object.light_add(type='SUN', location=(210,-510,10))
    sun = bpy.context.object
    sun.data.energy = 4.
    sun.data.angle = .05
    sun.data.color = (1.,.85,.69)
    sun.rotation_euler = Vector((.88,.58,-1.)).to_track_quat('-Z', 'Y').to_euler()

    # The isolated study floor is a neutral bounce card, never exported.
    bpy.ops.mesh.primitive_plane_add(size=300, location=(230,-500,seat))
    floor = bpy.context.object
    pave = bpy.data.materials.new('preview-pave')
    pave.use_nodes = True
    shader = pave.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (.37,.325,.295,1.)
    floor.data.materials.append(pave)
    bpy.ops.object.camera_add()
    scene.camera = bpy.context.object


def main(tag, *selected):
    if not tag.isalnum():
        raise ValueError("use an alphanumeric iteration name")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    spec = json.loads((OUT.parent / "truth/bookshop.json").read_text(encoding="utf8"))
    runpy.run_path(str(HERE / 'bookshop.py'))['build'](spec)
    for obj in scene.objects:
        if obj.type == 'MESH' and obj.data.validate(verbose=True):
            raise ValueError(f"invalid mesh {obj.name}")
    studio(scene, spec["ground_m"])
    OUT.mkdir(parents=True, exist_ok=True)
    for name, eye, aim, vfov in views(spec):
        if selected and name not in selected:
            continue
        cam = scene.camera
        cam.data.sensor_fit = 'VERTICAL'
        cam.data.lens = cam.data.sensor_height / (2*math.tan(math.radians(vfov/2)))
        cam.rotation_euler = (Vector(aim)-Vector(eye)).to_track_quat('-Z','Y').to_euler()
        cam.location = eye
        scene.render.filepath = str(OUT / f"{tag}-{name}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main(*sys.argv[sys.argv.index("--")+1:])
