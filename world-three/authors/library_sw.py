"""Library at the south junction. Blender +Z up, campus metres east and north.

Observation: xl_gro_tushuguanlukou, right face. The short stops of sky below
each eave, the two different sizes of window, and the glass return are distinct
structures, not a printed elevation. The reference is closer and more oblique
than P4. Bay/depth estimates come from the shared corner record, not a survey.
"""
import json
from pathlib import Path

import bpy
from mathutils import Vector, geometry


ROOT = Path(__file__).resolve().parents[2]
LIBRARY = "仙林/图书馆"


def _read(name):
    return json.loads((ROOT / name).read_bytes())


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


def _material(key, finishes):
    recipe = finishes[key]
    mat = bpy.data.materials.new("Library / " + key)
    mat.use_nodes = True
    node = mat.node_tree.nodes.get("Principled BSDF")
    color = (*_rgb(recipe["base_color"]), 1.)
    if key == "tile-white":
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = _cladding("Library ceramic 960mm", recipe)
        mat.node_tree.links.new(tex.outputs["Color"], node.inputs["Base Color"])
    else:
        node.inputs["Base Color"].default_value = color
    node.inputs["Roughness"].default_value = recipe["roughness"]
    node.inputs["Metallic"].default_value = recipe["metallic"]
    return mat


def _bounds(form):
    points = form["footprint_enu"][0]
    x, y, _ = zip(*points)
    return min(x), min(y), max(x), max(y)


class _Fabric:
    """One batched mesh. Flat faces, consistent 960 mm UV grid on either return."""

    def __init__(self, ground):
        self.ground = ground
        self.xyz, self.faces, self.materials = [], [], []

    def _face(self, mat, indices):
        self.faces.append(indices)
        self.materials.append(mat)

    def box(self, mat, x, y, z, X, Y, Z):
        if not (x < X and y < Y and z < Z):
            raise ValueError((mat, x, y, z, X, Y, Z))
        start = len(self.xyz)
        self.xyz.extend((a, b, c+self.ground) for c in (z, Z)
                        for a, b in ((x, y), (X, y), (X, Y), (x, Y)))
        for face in ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
                     (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            self._face(mat, tuple(start+i for i in face))

    def shell(self, form, material):
        """Use the actual rings, including the lights cut into the south wing."""
        rings = []
        for index, points in enumerate(form["footprint_enu"]):
            ring = [Vector((x, y)) for x, y, _ in points]
            if ring[0] == ring[-1]:
                ring.pop()
            if (sum(a.cross(b) for a, b in zip(ring, ring[1:]+ring[:1])) < 0) != bool(index):
                ring.reverse()
            rings.append(ring)
        points = [p for ring in rings for p in ring]
        start, count = len(self.xyz), len(points)
        for z in (form["base_m"], form["top_m"]):
            self.xyz.extend((u, v, self.ground+z) for u, v in points)
        offset = start
        for ring in rings:
            for k in range(len(ring)):
                a, b = offset+k, offset+(k+1) % len(ring)
                self._face(material, (a, b, b+count, a+count))
            offset += len(ring)
        for tri in geometry.tessellate_polygon(rings):
            p, q, r = (points[i] for i in tri)
            area = (q-p).cross(r-p)
            if abs(area) < 1e-7:
                continue
            top = tuple(start+i for i in (tri if area > 0 else tri[::-1]))
            self._face(material, top[::-1])
            self._face(material, tuple(i+count for i in top))

    def finish(self, label, *, bake=False):
        mesh = bpy.data.meshes.new("Library SW " + label)
        mesh.from_pydata(self.xyz, [], self.faces)
        mesh.update()
        lookup = _read("twin/vocabulary/materials.json")
        slots = {name: i for i, name in enumerate(sorted(set(self.materials)))}
        for name in slots:
            mesh.materials.append(_material(name, lookup))
        uv = mesh.uv_layers.new(name="Ceramic")
        for face, name in zip(mesh.polygons, self.materials, strict=True):
            face.material_index = slots[name]
            axis = max(range(3), key=lambda i: abs(face.normal[i]))
            for i in face.loop_indices:
                x, y, z = self.xyz[mesh.loops[i].vertex_index]
                u, v = ((y, z) if axis == 0 else (x, z) if axis == 1 else (x, y))
                # Keep local UVs compact. The offsets are integer multiples of the repeat.
                uv.data[i].uv = (u/.96 + (240 if axis == 0 else -72),
                                 v/.96 + (240 if axis == 2 else 16))
        obj = bpy.data.objects.new(mesh.name, mesh)
        if bake:
            obj["pilot_bake"] = True
        bpy.context.collection.objects.link(obj)


def _corner(fabric, spec):
    cfg, forms = spec["corner"], spec["forms"]
    wall, cap = forms[cfg["wall"]], forms[cfg["cap"]]
    if cfg["corner"] != "SW" or wall["top_m"] != cap["base_m"]:
        raise ValueError("The SW wing must carry its own roof")
    m = cfg["finishes"]
    x, y, X, Y = _bounds(wall)
    roof, depth, drop = cap["top_m"], cfg["depth_m"], cfg["drop_m"]
    beam, rib, blades = cfg["beam_m"], cfg["rib_m"], cfg["blade_count"]
    lower = roof-drop
    fabric.shell(wall, m["recess"])
    fabric.shell(cap, m["beam"])
    # Close just the solid elbow and the two noses. The two combs below remain
    # empty between ribs; lit planes visible through them belong to the sky.
    for top in (lower, roof):
        fabric.box(m["beam"], x-depth, y-depth, top-beam, x, y, top)
    for west, (length, bays) in enumerate(zip((X-x, Y-y), cfg["bays"], strict=True)):
        pitch = length / bays

        def course(key, a, b, inset, front, bottom, top):
            if west:
                fabric.box(key, x-front, y+a, bottom, x-inset, y+b, top)
            else:
                fabric.box(key, x+a, y-front, bottom, x+b, y-inset, top)

        for top in (lower, roof):
            course(m["beam"], 0, length, depth-.38, depth, top-beam, top)
            course(m["beam"], 0, length, -.04, .23, top-beam, top)
            for i in range(1, bays+1):
                end = pitch*i
                course(m["rib"], end-rib, end, .23, depth-.38, top-beam, top-.06)
        course(m["recess"], -.085 if not west else 0, length, -.02, .085, lower, roof-beam)
        for i in range(blades):
            h = lower+(i+.5)*(drop-beam)/blades
            course(m["blade"], -.26 if not west else 0, length, .085, .26, h-.065, h+.065)
        for i in range(0, bays, 2):
            course("alu-grey", i*pitch, i*pitch+.055, .086, .23, lower, roof-beam)

        # Dark narrow two-storey light behind a ceramic pier. Shorter clerestory
        # above an uninterrupted spandrel, with the deep piers tied to the ribs.
        sill, belt, head = 1.55, lower-2.80, lower-beam
        course("granite-grey", -.22 if not west else 0, length, -.02, .22, 0, sill)
        course(m["beam"], -.24 if not west else 0, length, -.02, .24, belt-.46, belt+.40)
        for i in range(bays):
            a, b = pitch*i, pitch*(i+1)
            for short, (low, high) in enumerate(((sill, belt-.46), (belt+.40, head))):
                left, right = a+pitch*(.39 if short else .44), a+pitch*.83
                course(m["pane"], left, right, -.01, .025, low, high)
                course(m["beam"], a, left, -.02, .22, low, high)
                course(m["beam"], right, b, -.02, .22, low, high)
                course("alu-grey", left, right, .026, .115, low, low+.06)
                if not short:
                    course("alu-grey", left, right, .025, .115, 3.82, 3.91)
                elif (i+1) % 3 == 0:
                    course(m["rib"], b-rib, b, .22, .47, low, high)
        if not west:
            for low, high in ((sill, belt-.46), (belt+.40, head)):
                course(m["beam"], -.22, 0, 0, .22, low, high)


def _setbacks(fabric, spec):
    """Only the building behind P4: upper returns and the south glass junction."""
    def form(number):
        return spec["forms"][f"form/{LIBRARY}/{number}"]

    for n in (49, 53, 59, 60, 66, 70, 76, 77):
        fabric.shell(form(n), "glass-blue" if n in (53, 59) else "tile-white")
    # The curtain turns onto the high return immediately east of the low roof.
    # Keep the sawcut to its right, without extending the lower eaves across it.
    x, y, X, Y = _bounds(form(53))
    top = form(53)["top_m"]
    wing = form(63)["top_m"]
    west = min(a for a, b, _ in form(53)["footprint_enu"][0] if b < y+.1)
    for i in range(18):
        n = y + i*(Y-y-1.5)/17
        fabric.box("paint-navy", west-.085, n, wing, west, n+.055, top)
    for i in range(5):
        z = wing + i*(top-wing-.065)/4
        fabric.box("paint-navy", west-.05, y, z, west, Y-1.48, z+.065)
    for i in range(3):
        e = west + i*(X-west-.065)/2
        fabric.box("paint-navy", e, y-.11, .2, e+.065, y, top)
    # Use the anchored entrance, glazing and canopy as-authored, not a second
    # revision of the door design or a reconstructed sign from another entrance.
    porch = _read("twin/landscape/porticos/library-south.json")
    east = spec["entrances"][porch["entrance"]][0]
    _, south, _, _ = _bounds(spec["forms"][porch["form"]])
    for group in porch["groups"]:
        for piece in group["members"]:
            count, *step = piece.get("repeat", [1, 0, 0, 0])
            for i in range(count):
                a, b, c, d, e, f = (v+i*s for v, s in zip(piece["bounds_m"], step*2, strict=True))
                fabric.box(piece["material"], east+a, south-e, c, east+d, south-b, f)

    # South face of the upper step, patterned from the shared library rhythm.
    x, y, X, Y = _bounds(form(46))
    setback = min(n for e, n, _ in form(49)["footprint_enu"][0] if e < X-.3)
    h = form(49)["top_m"]
    for i in range(6):
        a = x + (i+.5)*(X-x)/6
        fabric.box("glass-dark", a-.55, setback-.055, wing+.87, a+.55, setback+.06, h-2.15)
        fabric.box("concrete-light", a-.61, setback-.19, wing+.77, a+.61, setback, wing+.87)
    fabric.box("paint-navy", x, setback-.10, h-1.86, X, setback, h-.3)
    for i in range(7):
        z = h-1.8+i*.225
        fabric.box("stone-dark-grey", x, setback-.25, z, X, setback-.10, z+.09)
    fabric.box("tile-white", x, setback-1.24, h-.3, X, setback, h+.36)


def build(spec: dict) -> None:
    if spec["site_id"] != "library-sw" or spec["building"]["id"] != LIBRARY:
        raise ValueError("Expected the library SW site")
    fabric = _Fabric(spec["ground_m"])
    _corner(fabric, spec)
    fabric.finish("sun screens", bake=True)
    fabric = _Fabric(spec["ground_m"])
    _setbacks(fabric, spec)
    fabric.finish("upper returns")
