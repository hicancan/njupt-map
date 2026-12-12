"""Optional two-pass Cycles test for an author-selected static opaque subset.

R is glTF's standard ambient occlusion. GBA encode the square root of the
reflected indirect diffuse term in linear RGB. The two lookups use the same unique
lightmap coordinates and can never drift relative to each other.
"""

import json
import math
from pathlib import Path
import struct
import time
import zlib

import bpy
from mathutils import Vector
import numpy as np


def png(payload: np.ndarray, path: Path) -> None:
    """Keep the four channels independent; A is data, not premultiplied opacity."""
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    h, w, channels = payload.shape
    if channels != 4:
        raise ValueError("Expected RGBA")
    rows = b"".join(b"\0" + row.tobytes() for row in payload[::-1])
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows, level=6)) + chunk(b"IEND", b""))


def configure(scene, samples: int, light: Path | None = None) -> None:
    scene.render.engine = "CYCLES"
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 1
    cycles = scene.cycles
    cycles.device = "CPU"
    cycles.samples = samples
    cycles.seed = 20261212
    cycles.use_animated_seed = False
    cycles.use_adaptive_sampling = False
    cycles.use_denoising = False
    cycles.max_bounces = 3
    cycles.diffuse_bounces = 2
    scene.world = bpy.data.worlds.new("Static sky")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.49, 0.61, 0.78, 1)
    background.inputs["Strength"].default_value = 0.77
    source = bpy.data.lights.new("Static key", type="SUN")
    source.energy = 2.6
    source.color = (1.0, 0.93, 0.87)
    source.angle = math.radians(1)
    key = bpy.data.objects.new(source.name, source)
    scene.collection.objects.link(key)
    # The original diagnostic key stays available for reproducing the first pass.
    direction = (0.45, 0.38, -0.86)
    if light:
        from daylight import read_light
        rig, direction, lower, upper = read_light(light)
        source.energy = rig["sun"]["intensity"]
        source.color = rig["sun"]["rgb"]
        graph = scene.world.node_tree
        coords = graph.nodes.new("ShaderNodeTexCoord")
        split = graph.nodes.new("ShaderNodeSeparateXYZ")
        graph.links.new(coords.outputs["Generated"], split.inputs[0])
        weight = graph.nodes.new("ShaderNodeMath")
        weight.operation = "MULTIPLY_ADD"
        graph.links.new(split.outputs["Z"], weight.inputs[0])
        weight.inputs[1].default_value = 0.5
        weight.inputs[2].default_value = 0.5
        sky = graph.nodes.new("ShaderNodeMixRGB")
        sky.blend_type = "MIX"
        graph.links.new(weight.outputs[0], sky.inputs[0])
        sky.inputs[1].default_value = (*lower, 1.0)
        sky.inputs[2].default_value = (*upper, 1.0)
        graph.links.new(sky.outputs[0], background.inputs["Color"])
        background.inputs["Strength"].default_value = 1.0
        print("Bake profile:", rig["commit"], rig["report"]["instant"])
    key.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()


def unwrap(objects, size: int) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = objects[0]
    originals = {}
    for obj in objects:
        obj.select_set(True)
        layers = obj.data.uv_layers
        if len(layers) > 1:
            raise ValueError(f"Do not overwrite UV1 on {obj.name}")
        if not layers:
            layers.new(name="Primary")
        originals[obj.name] = [tuple(uv.uv) for uv in layers[0].data]
        layers.new(name="PilotIndirect", do_init=False)
        layers.active_index = 1
        layers[0].active_render = True
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    try:
        bpy.ops.uv.smart_project(
            angle_limit=math.radians(65), margin_method="FRACTION",
            island_margin=4 / size, correct_aspect=False, scale_to_bounds=False)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    for obj in objects:
        layers = obj.data.uv_layers
        if originals[obj.name] != [tuple(uv.uv) for uv in layers[0].data]:
            raise ValueError(f"Primary UVs changed on {obj.name}")
        if not all(0 <= x <= 1 for uv in layers[1].data for x in uv.uv):
            raise ValueError("Lightmap unwrap outside atlas")


def bake(output: Path, size: int, samples: int, light: Path | None = None) -> None:
    start = time.monotonic()
    scene = bpy.context.scene
    objects = sorted((o for o in scene.objects if o.type == "MESH" and o.get("pilot_bake")),
                     key=lambda o: o.name)
    if not objects:
        raise ValueError("No tagged opaque pilot_bake mesh")
    if any(o.type == "MESH" and len(o.data.uv_layers) > 1 for o in scene.objects):
        raise ValueError("UV1 is reserved exclusively for the opt-in pilot atlas")
    configure(scene, samples, light)
    unwrap(objects, size)
    mats = []
    for obj in objects:
        for slot in obj.material_slots:
            if not slot.material or not slot.material.use_nodes:
                raise ValueError("Bake target requires explicit node materials")
            if slot.material.users > 1:
                slot.material = slot.material.copy()
            mats.append(slot.material)
    def render(kind: str):
        image = bpy.data.images.new(kind, width=size, height=size, alpha=False, float_buffer=True)
        image.colorspace_settings.name = "Non-Color"
        nodes = []
        for mat in mats:
            graph = mat.node_tree.nodes
            node = graph.new("ShaderNodeTexImage")
            node.image = image
            node.select = True
            graph.active = node
            nodes.append((graph, node))
        options = {"pass_filter": {"INDIRECT"}} if kind == "DIFFUSE" else {}
        status = bpy.ops.object.bake(type=kind, margin=2, margin_type="EXTEND", use_clear=True,
                                     use_selected_to_active=False, uv_layer="PilotIndirect", **options)
        if "FINISHED" not in status:
            raise RuntimeError(f"Cycles failed: {kind}")
        pixels = np.empty(size * size * 4, np.float32)
        image.pixels.foreach_get(pixels)
        for graph, node in nodes:
            graph.remove(node)
        bpy.data.images.remove(image)
        return pixels.reshape((size, size, 4))[:, :, :3]

    ao = render("AO")[:, :, 0]
    indirect = render("DIFFUSE")
    if not np.isfinite(indirect).all() or not np.isfinite(ao).all():
        raise ValueError("Non-finite bake")
    if ao.max() <= 0 or indirect.max() <= 0:
        raise ValueError("No light reached the tagged subset")
    fields = np.dstack((ao, np.sqrt(np.clip(indirect, 0, 1))))
    png(np.rint(np.clip(fields, 0, 1) * 255).astype(np.uint8), output / "lighting.png")
    for obj in objects:
        obj.data.uv_layers.active_index = 0
        obj.data.uv_layers[0].active_render = True
    print("Cycles trial:", json.dumps({
        "objects": [o.name for o in objects], "size": size, "samples": scene.cycles.samples,
        "cpu_seconds_elapsed": round(time.monotonic() - start, 3),
        "ao_mean": float(ao.mean()), "peak_bounce": float(indirect.max()),
        "clipped_channels": int((indirect > 1).sum()),
    }, sort_keys=True))
