"""Compile original architectural lettering and mapped site furniture, not billboard labels.

Coordinates stay in twin ENU metres until the OBJ writer. These visual objects never
change the canonical surface/building arrays. Shapes, colours and placement come from
the same versioned vocabulary and attachment rules as the twin compiler.
"""
from collections import defaultdict
from dataclasses import dataclass, replace
import json
import math

import numpy as np
from PIL import Image, ImageColor
from shapely.geometry import Point, shape
from twinview_compile import building, gateways, lettering, site_furniture
from twinview_compile.academic import mapped_shells
from twinview_compile.components import pier
from twinview_compile.entry_transitions import resolve
from twinview_compile.landmarks import colonnade
from twinview_compile.mesh import flat, walls

from src.map.authored import load_layers, project_local
from .format import read_planes
from .grid import Grid
from .interiors import reserve_hosts
from src.map.storey_levels import storey_layout


def read(path):
    return json.loads(path.read_bytes())


@dataclass
class Subject:
    name: str
    # List of (material, n x 3 positions) in east/north/up, wound outwards.
    surfaces: list
    owner: str = ""
    blocks: tuple = ()  # Collidable filled bodies, separate from decorative surfaces.
    supports: tuple = ()


def referenced(node, keys):
    if isinstance(node, dict):
        return set().union(*(referenced(v, keys) for v in node.values()))
    if isinstance(node, list):
        return set().union(*(referenced(v, keys) for v in node))
    return {node} if isinstance(node, str) and node in keys else set()


def gallery_finish(spec, props):
    """An open gallery uses finished forms for the roof and smaller physical parts."""
    return (props.get("category") == "连廊" and props.get("min_height_m", 0) >= 2.5
            and bool(spec.get("mass_finishes")) and not spec.get("facades"))


def gallery_subject(spec, props, form_groups):
    """Preserve sub-metre posts, slats and seats below the voxel roof.

    Every part uses the exact footprint and finish consumed by the twin compiler.
    Only the large top form is already represented adequately in the column layer.
    """
    owner = props["id"]
    canopy = props["min_height_m"]
    faces = building.Built(owner)
    solids = []
    for shape_, low, high in (m for meshes in form_groups.values() for m in meshes):
        if low > canopy:
            continue
        finish = building.volume_finish(spec, low, high)
        if finish is None:
            raise ValueError(f"{owner}: uncovered gallery element [{low},{high}]")
        side = faces.part(finish["wall"])
        walls(side, shape_, low, high, occlude_foot=False)
        if low > 0:
            flat(side, shape_, low, up=False)
        flat(faces.part(finish["top"]), shape_, high)
        # The finished floor/seat and separate uprights are collideable; the
        # overhead battens are visual subdivisions of the broad roof shell.
        if low < 1:
            solids.append((shape_, low, high))
    return Subject(f"gallery/{owner}", [(k, np.array(part.positions))
                                         for k, part in faces.unique.items() if part.positions],
                   owner, supports=tuple(solids))


def building_subjects(root, layers, local, vocabulary):
    signs = lettering.load(root / "twin/vocabulary/glyphs", vocabulary["materials"])
    # Role tags preserve separation even when a facade and a sign use the same paint.
    tagged = {k: replace(s, material="glyph:" + k) for k, s in signs.items()}
    vocab = {**vocabulary, "glyphs": tagged}
    specs = [(g, referenced(g, signs)) for p in sorted((root / "twin/buildings").glob("*.json"))
             if (g := read(p))]
    props = {f["properties"]["id"]: f for f in layers["buildings"]}
    specs = [(g, r) for g, r in specs if g["id"] in props and
             (r or gallery_finish(g, props[g["id"]]["properties"]))]
    requested = {g["id"] for g, _ in specs}
    transitions = read(root / "map/terrain-grade.json").get("entry_transitions", [])
    registry = {}
    per_id = defaultdict(lambda: defaultdict(list))
    for f in layers["building_forms"]:
        p = f["properties"]
        if p["building"] not in requested:
            continue
        geom = local(shape(f["geometry"]))
        registry[p["id"]] = p["building"], geom
        for part in getattr(geom, "geoms", (geom,)):
            per_id[p["building"]][p["id"]].append((part, p["base"], p["top"]))
    entries = resolve([r for r in transitions if r["building"] in requested], registry)

    def storeys(g, levels, top, *, authored=None):
        return storey_layout(levels, top, authored=authored, profile=g.get("storeys"))

    for g, refs in specs:
        owner = g["id"]
        f = props[owner]
        if gallery_finish(g, f["properties"]):
            yield gallery_subject(g, f["properties"], per_id[owner])
            if not refs:
                continue
        fp = local(shape(f["geometry"]))
        shells = [m for row in per_id[owner].values() for m in row]
        if g.get("shell_profile") == "mapped-footprint":
            shells = mapped_shells(owner, fp, shells, g.get("courtyard_override"))
        if g.get("map_clearance"):
            from twinview_compile.public_halls import sheltered_masses
            shells = sheltered_masses(shells, float(f["properties"]["min_height_m"]))
        built = building.build(g, f["properties"], shells, {}, [], vocab, per_id[owner],
                               entry_transitions=entries, storey_resolver=storeys)
        for key in sorted(refs):
            part = built.unique["glyph:" + key]
            yield Subject("glyph/" + key, [(signs[key].material, np.array(part.positions))], owner)
        for n, feature in enumerate(g.get("features", [])):
            if feature.get("kind") == "colonnade" and feature.get("roof_sign"):
                gate = building.Built(owner)
                colonnade(gate, feature, building.occupied_volumes(g, shells, per_id[owner]), tagged)
                # The column model holds only the highest footprint interval. Restore
                # the supporting *mapped* bodies beneath the roof; these may be disjoint
                # even when there are no parametric support stations in the grammar.
                support = []
                group = feature.get("observation_part")
                soffit = feature.get("slab_interval_m", [feature.get("soffit_m", 0)])[0]
                for fid in g.get("observation_parts", {}).get(group, []):
                    for poly, low, high in per_id[owner][fid]:
                        if high > soffit + .005:
                            continue
                        finish = building.volume_finish(g, low, high) or {}
                        side = finish.get("wall", g.get("wall", "concrete-light"))
                        walls(gate.part(side), poly, low, high)
                        flat(gate.part(finish.get("top", side)), poly, high)
                        if low > 0:
                            flat(gate.part(side), poly, low, up=False)
                        support.append((poly, low, high))
                yield Subject(f"colonnade/{owner}/{n}", [(k, np.array(p.positions))
                              for k, p in gate.unique.items() if p.positions and not k.startswith("glyph:")],
                              owner, supports=tuple(support))


def landscape_subjects(root, layers, local, vocab):
    comps = vocab["components"]
    alphabet = site_furniture.sign_alphabet(read(root / "twin/vocabulary/site-signs.json"))
    landscape = root / "twin/landscape"
    items = []
    for g in read(landscape / "gates.json"):
        for n, p in enumerate(gateways.layout(layers, local, [g])):
            items.append((f"gate/{g['place']}/{n}", p))
    for e in read(landscape / "site-furniture.json"):
        if "letter_sign" not in e:
            continue
        _, positions = site_furniture.layout(layers, local, read(landscape / "ground.json"),
                                             [], [], [{k: e[k] for k in ("id", "letter_sign")}],
                                             alphabet=alphabet)
        items.extend((f"site/{e['id']}/{n}", p) for n, p in enumerate(positions))
    for key, p in items:
        model = comps[p.component]
        params = {**model["defaults"], **p.params}
        gen = {"pier": pier, "campus_pavilion": gateways.pavilion,
               "campus_letter_sign": lambda q: site_furniture.campus_letter_sign(q, alphabet)}
        parts = gen[model["generator"]](params)
        rows = []
        for role, part in parts.items():
            a = np.asarray(part.positions)
            cs, sn = math.cos(p.yaw), math.sin(p.yaw)
            xyz = np.column_stack((p.x + a[:, 0]*cs - a[:, 1]*sn, p.y + a[:, 0]*sn + a[:, 1]*cs, a[:, 2]))
            mat = model["materials"][role]
            rows.append(("concrete-light" if mat == "@wall" else mat, xyz))
        # Collision covers pavilion buildings and actual piers; never fill their shared opening.
        boxes = []
        if model["generator"] == "pier":
            boxes.append((0, params["depth_m"]/2, params["w_m"], params["depth_m"], params["h_m"]))
        elif model["generator"] == "campus_pavilion":
            for side in (-1, 1):
                boxes.append((side*params["pair_spacing_m"]/2, 0, params["width_m"]*.85,
                              params["depth_m"]*.8, params["height_m"]*.75))
        yield Subject(key, rows, blocks=tuple((p.x, p.y, p.yaw, *b) for b in boxes))


def write_obj(path, rows, anchor, palette):
    """Twin RH east/north/up -> OBJ RH (-east,up,north). Irrlicht flips OBJ X on load."""
    lines = [f"vt {(i+.5)/len(palette):.8f} .5" for i in range(len(palette))]
    vertices = {}
    faces = []
    for mat, triangles in rows.items():
        uv = palette.index(mat) + 1
        for triangle in triangles:
            indices = []
            for e, n, u in triangle:
                point = tuple(round(float(v), 4) for v in (anchor[0]-e, u-anchor[1], n-anchor[2]))
                if point not in vertices:
                    vertices[point] = len(vertices) + 1
                    lines.append("v %.4f %.4f %.4f" % point)
                indices.append(vertices[point])
            if len(set(indices)) == 3:
                faces.append("f " + " ".join(f"{i}/{uv}" for i in indices))
    path.write_text("\n".join(lines + faces) + "\n", encoding="ascii")
    return len(faces)


def anchors(e, n, u):
    x, y, z = round(e), round(u), round(n)
    # Resolve attachment to an empty nearby node; do not replace floors, walls or doors.
    for _, dx, dy, dz in sorted((dx*dx + dy*dy + dz*dz, dx, dy, dz)
                                for dx in range(-4, 5) for dy in range(-4, 6) for dz in range(-4, 5)):
        yield (x + dx, y + dy, z + dz)


def build_landmarks(root, mod, header, interior):
    grid = Grid(header["x0"], header["z0"], header["w"], header["h"])
    planes = read_planes(mod/"campus.bin", grid.width, grid.height)
    layers = load_layers(root, names=("buildings", "building_forms", "ways", "places", "entrances", "greens"))
    bases, reserved = reserve_hosts(mod, interior, grid, planes["base"])
    return write_landmarks(root, mod, layers, header, grid, planes, bases, reserved)


def write_landmarks(root, mod, layers, header, grid, planes, shell_bases, reserved):
    origin, ids = header["origin_easting_northing"], header["building_ids"]
    ground, water, building_ids, base, top = (planes[k] for k in ("ground","water","building","base","top"))
    local = lambda geom: project_local(geom, origin)
    vocab = {key: read(root / f"twin/vocabulary/{key}.json") for key in ("materials", "components")}
    subjects = [*building_subjects(root, layers, local, vocab), *landscape_subjects(root, layers, local, vocab)]
    palette = sorted({mat for s in subjects for mat, _ in s.surfaces})
    path = mod / "textures/campus_landmark_palette.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    # Each colour gets 16 texels to survive filtering and mip selection.
    atlas = Image.new("RGB", (16*len(palette), 16))
    for i, mat in enumerate(palette):
        atlas.paste(ImageColor.getrgb(vocab["materials"][mat]["base_color"]), (16*i, 0, 16*i+16, 16))
    atlas.save(path)
    (mod / "models").mkdir(exist_ok=True)
    records, occupied, solid = [], set(), set()

    def ij(x, z):
        a, b = z-grid.z0, x-grid.x0
        if not (0 <= a < grid.height and 0 <= b < grid.width):
            raise ValueError(f"landmark outside the campus raster: {x}, {z}")
        return a, b

    def clear(pos):
        x, y, z = pos
        j, i = ij(x, z)
        return (y > max(ground[j, i], water[j, i])
                and not (building_ids[j, i] and shell_bases[j, i] <= y < top[j, i])
                and not reserved(pos))

    for subject in subjects:
        means = np.concatenate([a for _, a in subject.surfaces])
        x, z = np.floor(means[:, :2].mean(axis=0)).astype(int)
        j, i = ij(x, z)
        if subject.owner:
            ground_sample = np.rint(ground[building_ids == ids.index(subject.owner)]).astype(int)
            elev, frequency = np.unique(ground_sample, return_counts=True)
            if not len(elev):
                raise ValueError("no world columns for " + subject.owner)
            level = int(elev[frequency.argmax()])
        else:
            level = int(round(ground[j, i]))
        offset = np.zeros(3)
        if subject.name.startswith("glyph/"):
            # The first face of lettering.extrude is the readable front. Push only along
            # that normal to clear the actual stair-stepped voxel facade (not through it).
            a, b, c = means[:3]
            normal = np.cross(b-a, c-a)
            normal = normal / np.linalg.norm(normal)
            probes = np.vstack((means, means.reshape(-1, 3, 3).mean(axis=1)))
            for depth in np.arange(0, 3.01, .125):
                blocked = False
                for extra in (0., .25, .5, .75):
                    q = probes + normal * (depth + extra)
                    i = np.floor(q[:,0]).astype(int) - grid.x0
                    j = np.floor(q[:,1]).astype(int) - grid.z0
                    y = np.floor(q[:,2] + level + 1)
                    blocked |= bool(np.any((building_ids[j,i] != 0) & (base[j,i] <= y) & (y < top[j,i])))
                if not blocked:
                    offset = normal * depth
                    break
            else:
                raise ValueError("sign cannot clear its voxel facade within 3 m: " + subject.name)
        groups = defaultdict(lambda: defaultdict(list))
        for mat, a in subject.surfaces:
            for tri in (a + offset + np.array([-.5, -.5, level+.5])).reshape((-1, 3, 3)):
                # Each small source is mapblock-local so distant mapblocks cannot cull a sign.
                e, n, u = tri.mean(axis=0)
                groups[math.floor(e/8), math.floor(n/8), math.floor(u/8)][mat].append(tri)
        parts = []
        for key, rows in sorted(groups.items()):
            points = np.concatenate([t for seq in rows.values() for t in seq])
            pos = next((p for p in anchors(*points.mean(axis=0)) if p not in occupied and clear(p)), None)
            if pos is None:
                # A decorative support may be inside a solid authored voxel body; its mesh
                # can be anchored outside it without replacing the original node.
                px, pz, pu = points.mean(axis=0)
                px, pz = round(px), round(pz)
                j, i = ij(px, pz)
                pos = next((p for p in anchors(px, pz, max(float(top[j, i]), pu))
                            if p not in occupied and clear(p)), None)
            if pos is None:
                raise ValueError("no empty anchor for " + subject.name)
            occupied.add(pos)
            model = f"campus_landmark_{len(occupied):03d}"
            faces = write_obj(mod / "models" / (model+".obj"), rows, pos, palette)
            parts.append({"model": model, "pos": list(pos), "triangles": faces})
        for ex, no, angle, dx, dz, w, d, h in subject.blocks:
            c, s = math.cos(angle), math.sin(angle)
            ex, no = ex+dx*c-dz*s, no+dx*s+dz*c
            limit = math.hypot(w, d)/2
            cells = []
            for x in range(math.floor(ex-limit), math.ceil(ex+limit)):
                for z in range(math.floor(no-limit), math.ceil(no+limit)):
                    de, dn = x+.5-ex, z+.5-no
                    if abs(c*de+s*dn) <= w/2 and abs(-s*de+c*dn) <= d/2:
                        cells.append((x, z))
            # A mapped post thinner than the sampling grid still has a physical body.
            for x, z in cells or [(math.floor(ex), math.floor(no))]:
                j, i = ij(x, z)
                solid.update((x, y, z) for y in range(int(round(ground[j, i]))+1, level+1+round(h)))
        for poly, low, high in subject.supports:
            xmin, zmin, xmax, zmax = poly.bounds
            cells = [(x, z) for x in range(math.floor(xmin), math.ceil(xmax))
                     for z in range(math.floor(zmin), math.ceil(zmax)) if poly.covers(Point(x+.5,z+.5))]
            if not cells:
                rep = poly.representative_point()
                cells = [(math.floor(rep.x), math.floor(rep.y))]
            for x, z in cells:
                for y in range(math.ceil(level+.5+low), math.ceil(level+.5+high)):
                    pos = x, y, z
                    if clear(pos):
                        solid.add(pos)
        record = {"subject": subject.name, "parts": parts,
                  "face_offset_m": round(float(np.linalg.norm(offset)), 3)}
        if subject.name.startswith("glyph/"):
            record["front"] = normal[:2].tolist()
        records.append(record)
    # A visual anchor may itself be in the collision volume; retain both there.
    body = {"schema": 1, "subjects": records, "solid": sorted(solid)}
    (mod / "landmarks.json").write_text(json.dumps(body, separators=(",", ":"), ensure_ascii=False)+"\n",
                                        encoding="utf8")
    return body
