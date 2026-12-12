"""Blender author of the registered low south gate and separated high portal."""
from collections import defaultdict

import bpy

from library_sw import _material


def build(spec):
    if spec["schema"] != "world-three-south-gate/v1":
        raise ValueError("wrong entrance scene contract")
    emit(spec, "South Gate")


def emit(spec, namespace):
    used = {key: _material(key, spec["materials"], namespace=namespace) for key in sorted(spec["materials"])}
    for entity, parts in sorted(spec["groups"].items()):
        batches = defaultdict(lambda: ([], []))
        for part in parts:
            coords, links = batches[part["material"]]
            coords.extend(part["positions"])
            links.extend(part["uv"])
        for material, (coords, links) in sorted(batches.items()):
            name = f"{entity}/{material}"
            mesh = bpy.data.meshes.new(name)
            mesh.from_pydata(coords, [], [(i,i+1,i+2) for i in range(0,len(coords),3)])
            mesh.update()
            mesh.materials.append(used[material])
            uv = mesh.uv_layers.new(name="Material UV")
            for item in mesh.loops:
                u, v = links[item.vertex_index]
                uv.data[item.index].uv = u/.96, v/.96
            obj = bpy.data.objects.new(name, mesh)
            bpy.context.collection.objects.link(obj)
