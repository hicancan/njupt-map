"""Procedural ceramic and material helpers from the original library author."""

import bpy


def _rgb(code):
    def linear(x):
        return x/12.92 if x <= .04045 else ((x+.055)/1.055)**2.4
    return tuple(linear(v/255) for v in bytes.fromhex(code.removeprefix("#")))


def _cladding(name, finish):
    """One original metre-scale repeat, generated only from the material recipe."""
    p = finish["pattern"]
    width, height = p["size_m"]
    side = 128
    joint, tile = _rgb(p["joint_color"]), _rgb(finish["base_color"])
    pixels = []
    for y in range(side):
        v = (y+.5)*.96/side
        for x in range(side):
            u = (x+.5)*.96/side
            row, col = int(v/height), int(u/width)
            distance = min(v % height, height-v % height, u % width, width-u % width)
            # Small kiln-batch shifts, with a continuous hairline between courses.
            shade = 1 + p["variation"] * (((row*13 + col*23 + row*col) % 17)/8-1)
            t = max(0., min(1., .5 + (distance-p["joint_m"]*.5)*side/.96))
            pixels.extend((1-t)*a + t*b*shade for a, b in zip(joint, tile))
            pixels.append(1.)
    image = bpy.data.images.new(name, width=side, height=side, alpha=False)
    image.file_format = "PNG"
    image.pixels.foreach_set(pixels)
    image.update()
    image.pack()
    return image


def _material(key, finishes, *, namespace="Library"):
    recipe = finishes[key]
    mat = bpy.data.materials.new(namespace + " / " + key)
    mat.use_nodes = True
    node = mat.node_tree.nodes.get("Principled BSDF")
    color = (*_rgb(recipe["base_color"]), 1.)
    if key == "tile-white" or recipe.get("generated_uv_tile"):
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = _cladding("Library ceramic 960mm" if key == "tile-white" else key, recipe)
        mat.node_tree.links.new(tex.outputs["Color"], node.inputs["Base Color"])
    else:
        node.inputs["Base Color"].default_value = color
    node.inputs["Roughness"].default_value = recipe["roughness"]
    node.inputs["Metallic"].default_value = recipe["metallic"]
    if "opacity" in recipe:
        mat.surface_render_method = "BLENDED"
        mat.use_backface_culling = True
        node.inputs["Alpha"].default_value = recipe["opacity"]
    return mat
