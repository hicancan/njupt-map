"""Reproducible isolated Cycles checks; neither browser evidence nor match scores.

From njupt-map, after compiling the truth bundle:
  blender -b --factory-startup -t 3 --python-exit-code 1 \
    -P world-three/review/library_sweep.py -- --round v01

For an earlier state use --author with that revision of library_sw.py, in its
original source tree. All images are synthetic. No external media is opened.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import runpy
import sys

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "build/world-three"
AUTHOR = ROOT / "world-three/authors/library_sw.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def diagnostic_views(spec):
    # Keep the real fixed shot intact. The rest diagnose geometry only.
    yield next(c for c in spec["cameras"] if c["id"] == "P4")
    yaw, pitch = .861, .23
    for name, pos, vec, fov in [
        ("near", [56.5, -13.03, 265.5], [math.sin(yaw)*math.cos(pitch),
                                         math.sin(pitch), -math.cos(yaw)*math.cos(pitch)], 72),
        ("south", [77.99, -13.03, 277], [0, .155, -1], 41),
        ("west", [41, -13.03, 236.9], [1, .18, 0], 40),
        ("oblique", [56, -13.03, 262], [.74, 0, -.672], 90),
    ]:
        view = {"id": name, "position": pos, "target": [a+b for a, b in zip(pos, vec)],
                "vfov": fov, "viewport": [960, 540], "near": .1, "far": 200}
        if name == "oblique":
            # Approximate standing position, NOT a solved panorama pose. The
            # reference's right cube face is cropped to [0,482,4352,2930].
            view.update(viewport=[1280, 720], view_offset=[1280, 1280, 0, 482*1280/4352, 1280, 720])
        yield view


def enu(p):
    return Vector((p[0], -p[2], p[1]))


def stage():
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 16
    scene.cycles.seed = 3
    scene.cycles.max_bounces = 2
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.use_stamp = False
    scene.world = bpy.data.worlds.new('Day')
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes['Background']
    sky.inputs[0].default_value = (.6, .71, .85, 1)
    sky.inputs[1].default_value = .95
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    bpy.ops.object.light_add(type='SUN', location=(0, 0, 40))
    sun = bpy.context.object
    sun.data.energy = 2.25
    sun.data.angle = .04
    sun.data.color = (1, .85, .7)
    sun.rotation_euler = Vector((.35, .85, -1)).to_track_quat('-Z', 'Y').to_euler()
    # A neutral witness plane at the south street height, not the authored terrain.
    bpy.ops.mesh.primitive_plane_add(size=500, location=(80, -260, -14.5))
    mat = bpy.data.materials.new('Diagnostic plane')
    mat.diffuse_color = (.18, .17, .16, 1)
    bpy.context.object.data.materials.append(mat)
    bpy.ops.object.camera_add()
    scene.camera = bpy.context.object
    return scene


def render(scene, view, path):
    camera = scene.camera
    camera.location = enu(view["position"])
    direction = enu(view["target"]) - enu(view["position"])
    camera.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    camera.data.clip_start = view["near"]
    camera.data.clip_end = view["far"]
    camera.data.sensor_fit = 'HORIZONTAL'
    w, h = view["viewport"]
    full_w, full_h, _, offset_y, _, _ = view.get("view_offset", [w, h, 0, 0, w, h])
    camera.data.shift_y = (.5*(full_h-h)-offset_y)/w
    camera.data.lens = camera.data.sensor_width * full_h / (
        2 * math.tan(math.radians(view["vfov"])/2) * w)
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    return sha(path)


def main(args):
    if bpy.app.version != (4, 3, 2):
        raise RuntimeError("Expected Blender 4.3.2")
    spec = json.loads(args.spec.read_bytes())
    folder = BUILD / "sweeps/library-sw" / args.round
    if folder.resolve().parent != (BUILD / "sweeps/library-sw").resolve():
        raise ValueError("Use a plain round label")
    folder.mkdir(parents=True, exist_ok=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sys.path.insert(0, str(args.author.resolve().parent))  # same author-local imports as the GLB exporter
    runpy.run_path(str(args.author))["build"](spec)
    meshes = {}
    for obj in bpy.context.scene.objects:
        obj.data.calc_loop_triangles()
        if any(f.area <= 0 for f in obj.data.polygons) or obj.data.validate():
            raise ValueError(f"Invalid surface in {obj.name}")
        meshes[obj.name] = len(obj.data.loop_triangles)
    scene = stage()
    frames = []
    for view in diagnostic_views(spec):
        path = folder / (view["id"] + ".png")
        frames.append({"view": view, "file": path.name, "sha256": render(scene, view, path)})
    record = {"author": sha(args.author), "truth": sha(args.spec), "sweep": sha(Path(__file__)),
              "map": spec["map_commit"], "blender": bpy.app.version_string,
              "triangles": meshes, "frames": frames}
    (folder / "manifest.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--round", required=True)
    parser.add_argument("--author", type=Path, default=AUTHOR)
    parser.add_argument("--spec", type=Path, default=BUILD / "truth/library-sw.json")
    main(parser.parse_args(sys.argv[sys.argv.index("--")+1:]))
