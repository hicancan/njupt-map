"""Verify diffuse energy and coordinate conventions on four white cards in Cycles."""

import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bake import configure
from daylight import read_light


def probe(profile: Path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    configure(scene, 128, profile)
    rig, direction, _, _ = read_light(profile)
    sun, sky = rig["sun"], rig["sky"]
    bpy.ops.mesh.primitive_plane_add(size=1)
    plane = bpy.context.object
    mat = bpy.data.materials.new("White card")
    mat.use_nodes = True
    graph = mat.node_tree
    graph.nodes.clear()
    diffuse = graph.nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.inputs["Color"].default_value = (1, 1, 1, 1)
    out = graph.nodes.new("ShaderNodeOutputMaterial")
    graph.links.new(diffuse.outputs[0], out.inputs[0])
    plane.data.materials.append(mat)
    image = bpy.data.images.new("Surface", width=16, height=16, alpha=False, float_buffer=True)
    image.colorspace_settings.name = "Non-Color"
    target = graph.nodes.new("ShaderNodeTexImage")
    target.image = image
    target.select = True
    graph.nodes.active = target
    pixels = np.empty(16 * 16 * 4, np.float32)
    errors = []
    for source in ("fill", "key"):
        bpy.data.objects["Static key"].data.energy = 0 if source == "fill" else sun["intensity"]
        background = scene.world.node_tree.nodes.get("Background")
        background.inputs["Strength"].default_value = 1 if source == "fill" else 0
        for side in ((0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)):
            normal = Vector(side)
            plane.rotation_euler = normal.to_track_quat("Z", "Y").to_euler()
            bpy.context.view_layer.update()
            code = bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT"}, margin=0,
                                       use_clear=True, use_selected_to_active=False)
            if "FINISHED" not in code:
                raise RuntimeError("Probe bake failed")
            image.pixels.foreach_get(pixels)
            actual = pixels.reshape(16, 16, 4)[1:-1, 1:-1, :3].mean(axis=(0, 1))
            if source == "fill":
                top = np.array(sky["top"]) * (normal.z + 1)
                bottom = np.array(sky["bottom"]) * (1 - normal.z)
                expected = (top + bottom) * sky["intensity"] / (2 * math.pi)
            else:
                facing = max(0, -normal.dot(Vector(direction)))
                expected = np.array(sun["rgb"]) * sun["intensity"] * facing / math.pi
            err = float(np.max(np.abs(actual - expected)))
            errors.append(err)
            print(source, side, "max error", err)
    if not all(e < 0.0005 for e in errors):
        raise ValueError("Unexpected diffuse energy response")
    print("Lighting probe:", len(errors), "checks; max channel error", max(errors))


if __name__ == "__main__":
    probe(Path(sys.argv[sys.argv.index("--") + 1]))
