"""Meilan arcade and the Meiyuan 1 silhouette, in absolute Blender ENU metres.

Source: compiled world-three-checkpoint/v1, 84e6b7a96ea00ffe655516219d68446366c33663.
The low row occupies 112 m², E218..229/N-517..-491. Platform +0.15, soffit
+2.86 and crown +3.20 m are measured from the row seat, NOT the dorm seat.
Open bays, deep covered walk, exposed sign ends and the two-sided corner
follow bindings/world/south-shops/review-126.md. Interior dressing and
joinery are design estimates, not surveyed leases or contemporary signage.
The dorm is profile-based context, not evidence of this building's finish.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
ROW = "仙林/梅苑/梅兰西街南段"


def linear(rgb):
    def channel(n):
        s = n / 255
        return s / 12.92 if s <= .04045 else ((s + .055) / 1.055) ** 2.4

    return tuple(channel(x) for x in bytes.fromhex(rgb.lstrip("#")))


def ceramic():
    """A 1 m repeat of ivory 200×100 mm tile; mortar is drawn, not scanned."""
    size = 200
    img = bpy.data.images.new("Meilan.ceramic", width=size, height=size, alpha=False)
    pixels = []
    for y in range(size):
        for x in range(size):
            seam = min(x % 40, y % 20)
            tone = .80 if seam == 0 else 1
            tile = .004 * ((3 * (x // 40) + 4 * (y // 20)) % 5)
            pixels.extend((tone * (.805 - tile), tone * (.765 - tile),
                           tone * (.685 - tile), 1.0))
    img.pixels.foreach_set(pixels)
    img.pack()
    return img


def palette(row):
    """BSDF colours in sRGB, roughness and metallic in [0,1]."""
    mats = {}

    def add(name, color, roughness, metal=0., *, opacity=1., lamp=0.):
        mat = bpy.data.materials.new("Bookshop." + name)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        rgba = (*linear(color), 1.)
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Metallic"].default_value = metal
        bsdf.inputs["Roughness"].default_value = roughness
        if name == "return":
            tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
            tex.image = ceramic()
            mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        if opacity < 1:
            mat.surface_render_method = 'BLENDED'
            mat.use_backface_culling = True
            bsdf.inputs["Alpha"].default_value = opacity
        if lamp:
            bsdf.inputs["Emission Color"].default_value = rgba
            bsdf.inputs["Emission Strength"].default_value = lamp
        mats[name] = mat

    src = json.loads((ROOT / "twin/vocabulary/materials.json").read_text(encoding="utf8"))
    for role, key in sorted(row["materials"].items()):
        m = src[key]
        add(role, m["base_color"], m["roughness"], m["metallic"],
            opacity=.29 if role == "screen" else 1., lamp=2.2 if role == "lamp" else 0.)
    # The vermilion rim belongs to one corner, not every panel of the row.
    add("rim", "C93828", .33, .10)
    add("porcelain", "F3F0E7", .54)
    add("blue", "1871A2", .27, .09)
    add("glass-rear", "355466", .23, .15)
    # A softly lit internal surface, not a sticker on the shop glass.
    add("inside", "879CAA", .67, lamp=.19)
    add("paper", "E4D7BA", .62, lamp=.12)
    add("steel", "B7BCBE", .24, .33)
    add("shadow", "182936", .39)
    add("joinery", "9D714B", .52)
    add("floor", "BBAB97", .72)
    return mats


class Parts:
    """Batch by finish. ENU world transforms and metre UVs survive GLB export."""

    def __init__(self, label, mats):
        self.collection = bpy.data.collections.new(label)
        bpy.context.scene.collection.children.link(self.collection)
        self.mats = mats
        self.chunks = {}
        self.frame(0, 0, 0)

    def frame(self, east, north, up, c=1., s=0.):
        self.basis = east, north, up, c, s

    def face(self, mat, local):
        e, n, u, c, s = self.basis
        points, faces, uv = self.chunks.setdefault(mat, ([], [], []))
        i = len(points)
        # All profiles are flat caps or upright sides. Keep the UV metric on
        # returns as well as the front; lightmap baking can add UV1 separately.
        horizontal = all(p[2] == local[0][2] for p in local)
        axis = int(abs(local[1][1] - local[0][1]) > abs(local[1][0] - local[0][0]))
        off = math.floor(local[0][axis])
        for point in local:
            x, y, z = point
            points.append((e + x*c - y*s, n + x*s + y*c, u + z))
            uv.append((x - math.floor(local[0][0]), y - math.floor(local[0][1]))
                      if horizontal else (point[axis] - off, z))
        faces.append(tuple(range(i, len(points))))

    def box(self, mat, x, y, z, xx, yy, zz):
        if not (xx > x and yy > y and zz > z):
            raise ValueError((mat, x, y, z, xx, yy, zz))
        self.slab(mat, [(x, y), (xx, y), (xx, yy), (x, yy)], z, zz)

    def slab(self, mat, ring, z, zz):
        self.face(mat, [(x, y, z) for x, y in reversed(ring)])
        self.face(mat, [(x, y, zz) for x, y in ring])
        for (x, y), (xx, yy) in zip(ring, ring[1:] + ring[:1]):
            self.face(mat, [(x, y, z), (xx, yy, z), (xx, yy, zz), (x, y, zz)])

    def flush(self):
        for role in sorted(self.chunks):
            verts, faces, uv = self.chunks[role]
            name = f"{self.collection.name}.{role}"
            mesh = bpy.data.meshes.new(name)
            mesh.from_pydata(verts, [], faces)
            mesh.materials.append(self.mats[role])
            layer = mesh.uv_layers.new(name="UVMap")
            layer.data.foreach_set("uv", [v for xy in uv for v in xy])
            mesh.update()
            obj = bpy.data.objects.new(name, mesh)
            if self.collection.name == "MeilanSoffit":
                obj["pilot_bake"] = True
            self.collection.objects.link(obj)


def outline(runs, supports=()):
    """Keep the tread raster exact. The overhead brow spans the outer piers."""
    east, west = [], []
    for s, n, w, e in runs:
        for side, x in ((east, e), (west, w)):
            if side and side[-1] == (x, s):
                side.pop()
            else:
                side.append((x, s))
            side.append((x, n))
    if supports:
        # The one-metre steps describe the ground cells, not eight awnings.
        # Span the fronts of consecutive column stations, retaining the
        # measured limits at the end returns. Only the upper slab can project
        # across the paved seam. No new pier or collision on the forecourt.
        if supports[0] != 0 or supports[-1] != len(runs)-1:
            raise ValueError("arcade support line no longer reaches both ends")
        west = [(runs[i][2], runs[i][0]) for i in supports] + [west[-1]]
    return east + west[::-1]


def deck(parts, row, crown, soffit, tread):
    runs = row["west_runs_m"]
    ring = outline(runs, row["outer_columns"])
    box = parts.box
    parts.slab("base", outline(runs), 0., tread)
    # Structural concrete, a narrow shadow reveal, then the continuous coping.
    underside = Parts("MeilanSoffit", parts.mats)
    underside.frame(*parts.basis)
    underside.slab("porcelain", ring, soffit, crown - .10)
    underside.flush()
    parts.slab("frame", ring, crown - .10, crown - .067)
    parts.slab("roof", ring, crown - .067, crown)
    for i, (s, n, w, e) in enumerate(runs):
        # Vertical rear; the horizontal, short returns are closed per bay.
        box("return", e - .12, s, tread, e, n, soffit)
        if i in row["outer_columns"]:
            a, b = w + .07, s + .28
            box("base", a, b, tread, a + .34, b + .37, tread + .21)
            box("return", a, b, tread + .21, a + .34, b + .37, soffit)
            box("porcelain", a - .035, b - .035, soffit - .12,
                a + .375, b + .405, soffit)
        # Round downlights, visible from within the colonnade only.
        xc, yc = w + .88, (s+n)*.5
        for radius, finish, dz in ((.106, "frame", .016), (.085, "lamp", .023)):
            circle = [(xc + radius*math.cos(k*math.pi/8), yc + radius*math.sin(k*math.pi/8))
                      for k in range(16)]
            parts.slab(finish, circle, soffit - dz, soffit - dz + .012)


def fascia(box, idx, s, n, x, soffit):
    """Blank hanging enclosure, visible short side and independent lower trim."""
    hero = idx == 3
    left, right = s + .145, n - .18
    front = x - (.64 if hero else .49)
    top = soffit - .055
    low = top - (.50 if hero else .31)
    edge = "rim" if hero else "edge"
    for station in (left + .16, right - .16):
        box("frame", front+.08, station, top, front+.18, station+.05, soffit)
    box("frame", front, left, low, front+.29, right, top)
    box("board", front-.018, left+.028, low+.025, front, right-.028, top-.02)
    box(edge, front-.025, left-.004, low+.022, front+.292, right+.004,
        low+(.143 if hero else .056))
    if hero:
        box("rim", front-.019, left-.01, low+.14, front+.29, left+.02, top)
        box("rim", front-.019, right-.02, low+.14, front+.29, right+.01, top)


def shop_window(parts, panel, idx, run, tread, soffit):
    s, n, w, e = run
    box = parts.box
    x = w + panel["recess_m"]
    back = x + panel["depth_m"]
    l, r = panel["piers_m"]
    a, b = s + l, n - r
    mid = (a+b) / 2
    hero = idx == 3
    doors = panel["kind"] == "doors"
    foot = tread + (.045 if doors else panel["sill_m"])
    lintel = soffit - .15
    # Thick ceramic piers, a polished plinth and an opaque depth stop behind
    # genuinely transparent panes. The side wall lines are not flat pictures.
    # Let each outside corner own its lap. Overlapping planes here occlude
    # one another in Cycles and leave wide black seams on the tablet view.
    for lo, hi in ((s+.064, a), (b, n-.051 if idx == 7 else n)):
        box("return", x, lo, tread+.19, x+.20, hi, soffit)
        box("base", x-.02, lo, tread, x+.20, hi, tread+.19)
    box("shadow", x+.20, s+.063, tread, e-.12, s+.088, soffit)
    box("shadow", x+.20, n-.075, tread, e-.12, n-.050, soffit)
    # The reflective upper transom remains dark while the glass below it
    # looks through to a separate shaded bay. Model depth follows the panel.
    box("inside" if not hero else "blue", back, s+.04, tread, back+.038, n-.04, lintel-.46)
    box("shadow", back, s+.04, lintel-.46, back+.038, n-.04, soffit)
    box("lamp", back-.30, a+.08, lintel-.095, back-.23, b-.08, lintel-.057)
    box("porcelain", x, a, lintel, x+.17, b, soffit)
    if not doors:
        box("return", x+.024, a, tread, x+.20, b, foot-.04)
        box("edge", x-.046, a, foot-.04, x+.20, b, foot)
        # Broad deep sill, inner counter, reflected light behind the mullion.
        box("floor", x+.13, a, foot-.03, back, b, foot)
        ledge = foot + .39
        box("glass-rear", x+.28, a, foot, back, b, ledge-.046)
        box("steel", x+.255, a, ledge-.046, back, b, ledge)
        for pos in (a+.12, b-.15):
            box("steel", back-.06, pos, ledge, back, pos+.03, lintel)
        # Shallow stationery display at the bookshop turn. These unmarked
        # sample objects indicate depth, not a survey of what was for sale.
        if idx in (2, 4):
            for z in (ledge+.26, ledge+.62):
                box("joinery", back-.22, a+.14, z, back, b-.14, z+.032)
            for j, color in enumerate(("frame", "paper", "blue", "paper", "rim")):
                y = a+.19 + .09*j
                box(color, back-.195, y, ledge, back-.015, y+.084,
                    ledge + (.21, .24, .18, .23, .15)[j])
            for k, color in enumerate(("frame", "paper", "blue", "paper")):
                y = b-.31-.008*k
                box(color, x+.36, y, ledge+.031*k,
                    x+.57, y+.26, ledge+.031*(k+1))
    # West-facing, single-sided glass. No overlapping transparent back faces.
    parts.face("screen", [(x+.062,b,foot),(x+.062,a,foot),
                          (x+.062,a,lintel),(x+.062,b,lintel)])
    for h in (foot, lintel-.063):
        box("frame", x, a, h, x+.13, b, h+.063)
    for y in (a, b-.057):
        box("frame", x, y, foot, x+.13, y+.057, lintel)
    if doors:
        bar = tread + 2.045
        box("edge", x-.012, a, bar, x+.103, b, bar+.057)
        for y in (mid-.56, mid, mid+.56):
            box("frame", x-.013, y-.027, foot, x+.12, y+.027, bar)
        for y in (mid-.115, mid+.115):
            box("steel", x-.06, y-.016, foot+.75, x+.01, y+.016, foot+1.36)
        if hero:
            # Blue fixed lights flank a darker, narrow central door pair.
            box("shadow", back-.043, mid-.22, tread, back, mid+.22, bar)
            box("joinery", back-.12, mid-.218, tread+.15, back-.048, mid+.218, tread+.52)
            box("paper", back-.12, mid+.12, tread+.52, back-.048, mid+.16, bar)
            for lo, hi in ((a+.025, mid-.32), (mid+.32, b-.025)):
                box("blue", x+.125, lo, foot, x+.19, hi, bar)
            for lo, hi in ((s+.19, a-.04), (b+.04, n-.19)):
                box("blue", x-.024, lo, tread+.14, x, hi, bar+.16)
            for y in (s+.078, n-.16):
                box("rim", x-.064, y, tread+.06, x+.008, y+.085, soffit)
        else:
            box("lining", back-.05, a+.14, tread+.15, back, mid-.03, bar)
    else:
        box("frame", x-.005, mid-.029, foot, x+.11, mid+.029, lintel)
        box("edge", x, a, lintel-.46, x+.11, b, lintel-.421)
        # A low, light-coloured secondary brow under the higher arcade roof.
        box("porcelain", x-.415, s+.012, lintel-.055, x, n-.012, soffit)
        box("edge", x-.426, s+.012, lintel-.083, x, n-.012, lintel-.055)
    if panel["box_sign"]:
        fascia(box, idx, s, n, x, soffit)


def shops(spec, mats):
    row = spec["shopfront"]
    parts = Parts("Meilan", mats)
    parts.frame(0, 0, spec["ground_m"])
    sill = row["section_m"]["base"]
    crown = spec["height_m"]
    ceiling = crown - row["section_m"]["head"]
    deck(parts, row, crown, ceiling, sill)
    runs = row["west_runs_m"]
    panels = row["panels"]
    for i, (panel, run) in enumerate(zip(panels, runs, strict=True)):
        shop_window(parts, panel, i, run, sill, ceiling)
        # Turn the corner at all changes of depth. At the signature fold
        # beside the narrow entry, the glazing continues onto the short face.
        s, n, w, e = run
        front = w + panel["recess_m"]
        previous = runs[i-1][2] + panels[i-1]["recess_m"] if i else e
        if i == 4:
            low = sill + panel["sill_m"]
            parts.box("return", front, s, sill, previous, s+.064, low)
            parts.box("glass-rear", front+.02, s+.004, low, previous, s+.064, ceiling)
            parts.box("porcelain", front-.27, s-.05, ceiling-.21, previous, s+.16, ceiling)
            parts.box("rim", front-.03, s-.025, low, front+.035, s+.036, ceiling-.21)
        else:
            parts.box("return", front, s, sill, previous, s+.064, ceiling)
        if i+1 == len(runs):
            parts.box("return", front, n-.051, sill, e, n, ceiling)
    parts.flush()


def dorm_side(parts, width, floor, levels, top, profile):
    """The profile sets the west and south recesses inside the measured shell."""
    box = parts.box
    n = max(1, round(width / profile["pitch_m"]))
    bay = width / n
    opening = min(bay-.52, profile["bay_width_m"])
    depth = profile["balcony_m"]
    for i in range(levels):
        bottom = i*floor
        z = min(top, bottom+floor)
        # Tile spine, short solid knee and dark aluminium reveal under each slab.
        knee = bottom + .65
        box("return", 0., 0., bottom, width, depth+.15, knee)
        box("return", 0., 0., z-.32, width, depth+.15, z)
        box("edge", 0., -.009, knee, width, .15, knee+.055)
        for j in range(n):
            mid = bay*(j+.5)
            a, b = mid-opening*.5, mid+opening*.5
            piers = [(b, (j+1)*bay)]
            if not j:
                piers.append((0., a))
            else:
                piers.append((j*bay, a))
            for left, right in piers:
                box("return", left, 0., knee, right, depth+.15, z-.32)
            box("glass-rear", a, depth, knee, b, depth+.14, z-.32)
            box("frame", a, depth-.04, z-.85, b, depth, z-.79)
            for y in (a+.07, mid-.025, b-.11):
                box("frame", y, depth-.04, knee, y+.05, depth, z-.32)
            # Narrow bright balustrade and opaque kick panel in the recess.
            box("frame", a, .04, knee+.27, b, .093, knee+.32)
            for y in (a+.11, mid-.022, b-.15):
                box("frame", y, .047, knee, y+.04, .09, knee+.27)


def dorm(spec, mats):
    host = spec["building"]
    name = host["name"]
    folder = ROOT / "twin/buildings"
    profile = json.loads((folder / f"{name}.json").read_text(encoding="utf8"))
    settings = json.loads((folder / "_profiles/residences.json").read_text(encoding="utf8"))
    classic = settings[profile["residence_profile"]]
    if host["id"] != profile["id"] or host["name"] != "梅苑1栋":
        raise ValueError("wrong arcade backdrop")
    p = Parts("Mei1", mats)
    for key, f in sorted(spec["forms"].items()):
        base = f["ground_m"] + f["base_m"]
        height = f["top_m"] - f["base_m"]
        ring, = f["footprint_enu"]
        ring = [(x, y) for x, y, _ in ring]
        if ring[0] == ring[-1]:
            ring.pop()
        if sum(x*v-u*y for (x,y),(u,v) in zip(ring,ring[1:]+ring[:1])) < 0:
            ring.reverse()
        p.frame(0, 0, base)
        if key != spec["shopfront"]["backdrop"]:
            p.slab("roof" if f["base_m"] else "return", ring, 0., height)
            continue
        p.face("base", [(x,y,0.) for x,y in reversed(ring)])
        for (e,n),(x,y) in zip(ring,ring[1:]+ring[:1]):
            length = math.hypot(x-e, y-n)
            c, s = (x-e)/length, (y-n)/length
            p.frame(e, n, base, c, s)
            # Only exposed runs facing the forecourt need balcony sections.
            # North and far end returns keep the exact opaque form.
            if length >= 3.18 and (s < -.97 or c > .97):
                dorm_side(p, length, host["height_m"]/host["levels"],
                          host["levels"], height, classic)
            else:
                p.face("return", [(0,0,0), (length,0,0), (length,0,height), (0,0,height)])
    p.flush()


def build(spec: dict) -> None:
    """Build the site in the empty Blender scene without camera, floor or sky."""
    if spec["site_id"] != "bookshop" or spec["shopfront"]["id"] != ROW:
        raise ValueError("expected the Meilan shopfront truth slice")
    mats = palette(spec["shopfront"])
    shops(spec, mats)
    dorm(spec, mats)
