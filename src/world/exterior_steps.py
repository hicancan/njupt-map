"""Compile the shared exterior entry flight into Luanti mesh and node-box support.

The local adapter changes neither the campus column contract nor the
registered grade. The original walk profile and atrium paint supply both views.
"""
from collections import defaultdict
import json
import math

import numpy as np
from PIL import Image, ImageColor
from shapely.geometry import Point, shape
from shapely.ops import unary_union
from twinview_compile import atrium, building, lettering
from twinview_compile.entry_transitions import resolve

from src.map.authored import load_layers, project_local
from .format import MISSING, read_planes
from .grid import Grid
from .interiors import reserve_hosts
from .landmarks import write_obj


def read(path):
    return json.loads(path.read_bytes())


def painted_risers(root, owner, spec, forms, entry, materials):
    """Use the very same material faces as the twinview entry, not traced pixels."""
    out = building.Built(owner)
    signs = lettering.load(root / "twin/vocabulary/glyphs", materials)
    atrium.assemble(out, spec, forms, [], read(root / "twin/buildings" / (owner.split("/", 1)[1] + ".json"))["wall"],
                    signs, transition=entry)
    risers = defaultdict(list)
    vdir = np.array(entry.frame.u)
    for mat, part in out.unique.items():
        for face in np.array(part.positions).reshape(-1, 3, 3):
            u = face[:, :2] @ vdir
            if np.ptp(u) > 1e-6:
                continue
            # Shared compiler's paint projects slightly forwards of the
            # structural plane and remains strictly on each vertical riser.
            index = math.ceil((u[0] - entry.toe) / entry.run)
            depth = entry.toe + index*entry.run - u[0]
            if (0 <= index < entry.tiers and .01 < depth < .075 and
                    index*entry.rise < face[:, 2].min() < face[:, 2].max() < (index+1)*entry.rise):
                risers[index].append((mat, face))
    if "riser_paint" in spec and (
            len(risers) != entry.tiers or
            any(not any(mat == spec["riser_paint"] for mat, _ in tris) for tris in risers.values())):
        raise ValueError(f"{entry.id}: shared paint does not cover its registered risers")
    return risers


def boxes_for_strip(bounds, top, floor, column_x, column_z):
    """Clip a constant-elevation shared tread to each occupied Luanti cell."""
    a, b, c, d = bounds
    x0, x1 = max(a-column_x, -.5), min(c-column_x, .5)
    z0, z1 = max(b-column_z, -.5), min(d-column_z, .5)
    if min(x1-x0, z1-z0, top-floor) <= 1e-7:
        return
    for y in range(math.floor(floor+.5), math.ceil(top+.5)):
        y0, y1 = max(floor-y, -.5), min(top-y, .5)
        if y1-y0 > 1e-7:
            yield y, tuple(round(p, 5) for p in (x0, y0, z0, x1, y1, z1))


def compile_steps(root, mod, header):
    rows = read(root / "map/terrain-grade.json").get("entry_transitions", [])
    if not rows:
        return
    layers = load_layers(root, names=("building_forms",))
    origin = header["origin_easting_northing"]
    registry, forms = {}, defaultdict(dict)
    for f in layers["building_forms"]:
        p = f["properties"]
        poly = project_local(shape(f["geometry"]), origin)
        registry[p["id"]] = p["building"], poly
        forms[p["building"]][p["id"]] = [(g, p["base"], p["top"]) for g in getattr(poly, "geoms", [poly])]
    entries = resolve(rows, registry)
    grid = Grid(header["x0"], header["z0"], header["w"], header["h"])
    planes = read_planes(mod / "campus.bin", grid.width, grid.height)
    _, reserved = reserve_hosts(mod, read(mod/"interiors.json"), grid, planes["base"])
    materials = read(root / "twin/vocabulary/materials.json")
    model_batches, columns, kinds, cuts = [], [], {}, []
    measures = {}
    for entry in entries.values():
        if entry.kind != "steps":
            continue
        if all(entry.frame.u):
            raise ValueError(f"{entry.id}: oblique node-box tessellation is not supported")
        grammar = read(root / "twin/buildings" / (entry.owner.split("/", 1)[1] + ".json"))
        profile = grammar.get("terraced_atrium")
        if not profile or profile["entry_transition"] != entry.id:
            raise ValueError(f"{entry.id}: flight lacks a shared clearance envelope")
        ident = header["building_ids"].index(entry.owner)
        ground = planes["ground"]
        # Same library datum as the shared site's lowest owning building
        # base, quantized through the existing world's metre terrain datum.
        floor = float(ground[planes["building"] == ident].min()) + .5
        physics = entry.support_profile(floor)
        protected = unary_union([g for g, *_ in atrium.occupied_front(profile, forms[entry.owner], entry)])
        _, canopy_top = atrium.front_role_bounds(profile, forms[entry.owner], entry.frame, "canopy")
        # The real canopy is a precisely authored thin component, not its
        # enclosing survey column from ground to roof.
        soffit = floor + canopy_top - .30
        subtract = physics["hole"].difference(protected)
        stair_faces = [(entry.material, np.asarray(entry.pieces(floor).positions)-[.5, .5, 0.])]
        risers = painted_risers(root, entry.owner, profile, forms[entry.owner], entry, materials)
        for r in risers.values():
            stair_faces.extend((mat, tri + [-.5, -.5, floor]) for mat, tri in r)
        batches = defaultdict(lambda: defaultdict(list))
        for mat, points in stair_faces:
            for t in points.reshape(-1, 3, 3):
                x, z, _ = t.mean(axis=0)
                batches[math.floor(x/8), math.floor(z/8)][mat].append(t)
        for pts in batches.values():
            x, z, _ = np.concatenate([tri for group in pts.values() for tri in group]).mean(axis=0)
            # Decorative anchors are air under the lowest registered canopy
            # plane; mesh culling cannot hide the floor in adjacent mapblocks.
            anchor = (int(round(x)), math.floor(soffit)-1, int(round(z)))
            model_batches.append((pts, anchor))
        x0, z0, x1, z1 = subtract.bounds
        xs, zs = range(math.floor(x0), math.ceil(x1)), range(math.floor(z0), math.ceil(z1))
        strips = [(tuple(np.array(g.bounds)-.5), p[2]) for g, p in physics["faces"]]
        altered = 0
        for x in xs:
            for z in zs:
                place = Point(x+.5, z+.5)
                if not subtract.contains(place):
                    continue
                j, i = z-grid.z0, x-grid.x0
                owner_here = int(planes["building"][j, i])
                if owner_here not in (0, ident) or planes["water"][j, i] != MISSING:
                    raise ValueError(f"{entry.id}: extent touches another building or water")
                # Plane cuts aren't replacements for the full authored
                # canopy/crown, only clearance in the existing stair domain.
                remove_from = min(math.floor(floor+.5), int(ground[j, i]))
                remove_to = math.floor(soffit-.5)
                cuts.append([x, z, remove_from, remove_to])
                altered += 1
                bands = defaultdict(list)
                for interval, top in strips:
                    for y, bounds in boxes_for_strip(interval, top, floor, x, z):
                        bands[y].append(bounds)
                for y, geometry in sorted(bands.items()):
                    token = tuple(sorted(geometry))
                    columns.append([x, y, z, kinds.setdefault(token, len(kinds)+1)])
        measures[entry.id] = {
            "count": entry.tiers, "rise_m": entry.rise, "run_m": entry.run, "width_m": entry.right-entry.left,
            "base_m": floor, "top_m": floor+entry.floor, "toe": entry.frame.xy(entry.toe, (entry.left+entry.right)/2),
            "threshold": entry.frame.xy(entry.upper, (entry.left+entry.right)/2), "cleared_columns": altered,
            "painted_risers": len(risers), "soffit_m": soffit,
        }
    if not columns:
        return
    mats = sorted({mat for pts, _ in model_batches for mat in pts})
    atlas = Image.new("RGB", (16*len(mats), 16))
    for i, mat in enumerate(mats):
        atlas.paste(ImageColor.getrgb(materials[mat]["base_color"]), (16*i, 0, 16*i+16, 16))
    atlas.save(mod / "textures/campus_exterior_steps.png")
    meshes, taken = [], set()
    for n, (pts, anchor) in enumerate(model_batches):
        if anchor in taken:
            raise ValueError("conflicting attached entry meshes")
        taken.add(anchor)
        name = f"campus_entry_steps_{n+1}"
        write_obj(mod / "models" / f"{name}.obj", pts, anchor, mats)
        meshes.append([*anchor, name])
    changed = {(x, y, z) for x, z, low, high in cuts for y in range(low, high+1)}
    solids = {(x, y, z) for x, y, z, _ in columns}
    devices = read(mod/"landmarks.json")
    uses = {tuple(pos) for pos in devices["solid"]}
    uses.update(tuple(p["pos"]) for subject in devices["subjects"] for p in subject["parts"])
    uses.update(tuple(p) for p in devices.get("covered", ()))
    uses.update(tuple(p) for p,_ in devices.get("shaped", ()))
    screen = read(mod/"curtain.json")
    uses.update(tuple(p) for p in screen["veil"])
    uses.update(tuple(part["pos"]) for part in screen["parts"])
    vegetation = read(mod/"vegetation.json")
    uses.update((x,y+1,z) for x,y,z,*_ in vegetation["anchors"])
    if taken & solids or not (taken | solids) <= changed:
        raise ValueError("entry support or mesh would escape the intended cleared stair prism")
    if changed & uses or any(reserved(node) for node in changed):
        raise ValueError("entry would erase a building interior, landmark, curtain or tree")
    recipe = {"schema": 1, "boxes": list(kinds), "solids": columns, "clearance": cuts,
              "models": meshes, "sources": measures}
    (mod / "entry_steps.json").write_text(json.dumps(recipe, separators=(",", ":"), ensure_ascii=False)+"\n",
                                        encoding="utf-8", newline="\n")
    return recipe
