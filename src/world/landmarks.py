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
from shapely import coverage_union_all
from shapely.geometry import Point, box, shape
from twinview_compile import building, gateways, lettering, site_furniture
from twinview_compile.academic import mapped_shells
from twinview_compile.components import canopy, pier
from twinview_compile.entry_transitions import resolve
from twinview_compile.landmarks import colonnade
from twinview_compile.mesh import Part, flat, walls

from src.map.authored import load_layers, project_local
from src.map.basin_aprons import BasinApron, aprons
from src.map.gatehouses import Gatehouse, gatehouses
from src.map.entry_porticos import porticos
from src.map.corner_shades import corner_shades
from src.map.gateway_scene import CanopySoffit, basin_walls, canopy_soffit, portal_mesh, portal_specs
from src.map.portal_wings import wing_frames
from src.map.paving_inlays import Panel, panels, turns
from src.map.shopfronts import Shopfront, shopfronts
from src.map.stone_spheres import Sphere, sphere_placements
from .format import MISSING, read_planes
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
    wet_support: object | None = None
    covered_supports: tuple = ()
    original_materials: tuple = ()
    soffit: CanopySoffit | None = None
    site_shell: Gatehouse | Shopfront | None = None
    paving_panel: Panel | None = None
    basin_apron: BasinApron | None = None
    sphere: Sphere | None = None
    entry_attachment: bool = False
    relief_uv: dict | None = None
    upper_attachment: bool = False


def referenced(node, keys):
    if isinstance(node, dict):
        return set().union(*(referenced(v, keys) for v in node.values()))
    if isinstance(node, list):
        return set().union(*(referenced(v, keys) for v in node))
    return {node} if isinstance(node, str) and node in keys else set()


def building_subjects(root, layers, local, vocabulary):
    signs = lettering.load(root / "twin/vocabulary/glyphs", vocabulary["materials"])
    # Role tags preserve separation even when a facade and a sign use the same paint.
    tagged = {k: replace(s, material="glyph:" + k) for k, s in signs.items()}
    vocab = {**vocabulary, "glyphs": tagged}
    portals=portal_specs(root)
    specs = [(g, referenced(g, signs)) for p in sorted((root / "twin/buildings").glob("*.json"))
             if (g := read(p))]
    components = vocab["components"]

    def suspended(feature):
        model = components.get(feature.get("c"), {})
        return (model.get("generator") == "canopy"
                and feature.get("columns", model["defaults"].get("columns", 2)) == 0)

    specs = [(g, r) for g, r in specs if r or any(suspended(t) for t in g.get("features", []))]
    doors = {f["properties"]["id"]: f for f in layers["entrances"]}
    requested = {g["id"] for g, _ in specs}
    props = {f["properties"]["id"]: f for f in layers["buildings"]}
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
        fp = local(shape(f["geometry"]))
        shells = [m for row in per_id[owner].values() for m in row]
        if g.get("shell_profile") == "mapped-footprint":
            shells = mapped_shells(owner, fp, shells, g.get("courtyard_override"))
        if g.get("map_clearance"):
            from twinview_compile.public_halls import sheltered_masses
            shells = sheltered_masses(shells, float(f["properties"]["min_height_m"]))
        entrances = {}
        for feature in g.get("features", []):
            if suspended(feature):
                key = feature["entrance"]
                if key not in doors or doors[key]["properties"]["parent"] != owner:
                    raise ValueError(f"{owner}: missing or foreign canopy entrance {key}")
                entrances[key] = local(shape(doors[key]["geometry"]))
        built = building.build(g, f["properties"], shells, entrances, [], vocab, per_id[owner],
                               entry_transitions=entries, storey_resolver=storeys)
        if entrances:
            # Keep the twin compiler's nearest wall, outward yaw and 5 cm quantisation.
            # Only overhead pieces: a supported canopy also needs collidable posts.
            rows = []
            for p in built.placements:
                model = components[p.component]
                if model["generator"] != "canopy":
                    continue
                params = building.quantize({**model["defaults"], **p.params})
                if params.get("columns", 2) != 0:
                    continue
                if min(params[k] for k in ("w_m", "d_m", "slab_m")) <= 0:
                    raise ValueError(f"{owner}: invalid suspended canopy size")
                if params["h_m"] - params["slab_m"] < 2.5:
                    raise ValueError(f"{owner}: hanging canopy obstructs headroom")
                a = np.asarray(canopy(params)["slab"].positions)
                cs, sn = math.cos(p.yaw), math.sin(p.yaw)
                xyz = np.column_stack((p.x + a[:, 0]*cs - a[:, 1]*sn,
                                       p.y + a[:, 0]*sn + a[:, 1]*cs, p.z + a[:, 2]))
                rows.append((model["materials"]["slab"], xyz))
            if not rows:
                raise ValueError(f"{owner}: no suspended canopy at mapped entrance")
            yield Subject("canopy/" + owner, rows, owner, entry_attachment=True)
        for key in sorted(refs):
            part = built.unique["glyph:" + key]
            yield Subject("glyph/" + key, [(signs[key].material, np.array(part.positions))], owner,
                          entry_attachment=bool(entrances))
        for n, feature in enumerate(g.get("features", [])):
            if feature.get("kind") == "colonnade" and feature.get("roof_sign"):
                gate = building.Built(owner)
                colonnade(gate, feature, building.occupied_volumes(g, shells, per_id[owner]), tagged)
                # The column model holds only the highest footprint interval. Restore
                # the supporting *mapped* bodies beneath the roof; these may be disjoint
                # even when there are no parametric support stations in the grammar.
                support = []
                group = feature.get("observation_part")
                portal=portals.get((owner,group))
                original_materials=set(k for k,p in gate.unique.items() if p.positions and not k.startswith('glyph:'))
                soffit = feature.get("slab_interval_m", [feature.get("soffit_m", 0)])[0]
                for fid in g.get("observation_parts", {}).get(group, []):
                    for poly, low, high in per_id[owner][fid]:
                        if high > soffit + .005:
                            continue
                        finish = building.volume_finish(g, low, high) or {}
                        side = finish.get("wall", g.get("wall", "concrete-light"))
                        support.append((poly, low, high))
                        original_materials.update((side,finish.get("top",side)))
                        if portal and fid==portal['shafts']:
                            continue  # exact old support retained; original shafts now have circular cladding
                        walls(gate.part(side), poly, low, high)
                        flat(gate.part(finish.get("top", side)), poly, high)
                        if low > 0:
                            flat(gate.part(side), poly, low, up=False)
                covered=tuple(portal_mesh(gate,owner,portal,per_id[owner])) if portal else ()
                yield Subject(f"colonnade/{owner}/{n}", [(k, np.array(p.positions))
                              for k, p in gate.unique.items() if p.positions and not k.startswith("glyph:")],
                              owner, supports=tuple(support), covered_supports=covered,
                              original_materials=tuple(sorted(original_materials)) if portal else ())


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


def canopy_subjects(root, layers, local):
    for (owner, _), spec in portal_specs(root).items():
        if "underside" not in spec:
            continue
        forms = {}
        for row in layers["building_forms"]:
            p = row["properties"]
            if p["building"] != owner or p["id"] not in (spec["shafts"], spec["canopy"]):
                continue
            geom = local(shape(row["geometry"]))
            forms[p["id"]] = [(g, p["base"], p["top"]) for g in getattr(geom, "geoms", (geom,))]
        yield Subject(f"soffit/{spec['id']}", [], owner, soffit=canopy_soffit(spec, forms))


def packed_soffit(soffit, grid, building_ids, base, top, owner, level):
    """Seat decorative surfaces just below the same packed roof, not a second roof or collider."""
    mask = grid.mask(soffit.host)
    lower = level+1+round(soffit.low)
    upper = max(lower+1, level+1+max(3, round(soffit.high)))
    matched = mask & (building_ids == owner) & (base == lower) & (top == upper)
    if 2*np.count_nonzero(matched) <= np.count_nonzero(mask):
        raise ValueError("soffit needs a dominant authored packed canopy underneath its framing")
    # A higher span can replace this span in the single-interval raster.
    # Do not hang trim in the lower air where there is no packed bearing.
    rows, cols = np.nonzero(mask & (building_ids == owner) & (base <= lower) & (lower < top))
    bearing = coverage_union_all([box(x, z, x+1, z+1)
                                 for x,z in zip(cols+grid.x0, rows+grid.z0, strict=True)])
    # Packed centre y, minus its half voxel, relative to the mesh's level+.5 origin.
    return soffit.surfaces(seat_adjustment=lower-.5-(level+.5+soffit.low), bearing=bearing)


def shaped_rooms(unit, level, dry_level, clear):
    """Use clipped strips so the high rim does not make the lower roof walkable at rim height."""
    out = defaultdict(list)
    for plan, low, high in unit.volumes:
        west,south,east,north = plan.bounds
        for x in range(math.floor(west),math.ceil(east)):
            for z in range(math.floor(south),math.ceil(north)):
                cell = plan.intersection(box(x,z,x+1,z+1))
                if cell.area < .00001:
                    continue
                if not dry_level(x,z,level):
                    raise ValueError(f"{unit.name} needs a level dry bearing at {(x,z)}")
                x0,z0,x1,z1 = cell.bounds
                for y in range(math.floor(level+1+low), math.ceil(level+1+high)):
                    node = (x,y,z)
                    if not clear(node):
                        raise ValueError(f"{unit.name} intersects an existing packed node at {node}")
                    lo = max(-.5,level+.5+low-y)
                    hi = min(.5,level+.5+high-y)
                    bounds = [x0-x-.5,lo,z0-z-.5,x1-x-.5,hi,z1-z-.5]
                    bounds = [round(t,4) for t in bounds]
                    if all(a<b for a,b in zip(bounds[:3], bounds[3:],strict=True)):
                        out[node].append(bounds)
    return [[list(node), boxes] for node, boxes in sorted(out.items())]


def _obj_point(anchor, vertex):
    e,n,u = vertex
    return tuple(round(float(v),4) for v in (anchor[0]-e,u-anchor[1],n-anchor[2]))

def packed_inlay(panel, level, dry_paving):
    """Read every touched support cell before installing nonblocking stone bands."""
    x0, z0, x1, z1 = panel.footprint.bounds
    if panel.route_finish:
        support = coverage_union_all([box(x,z,x+1,z+1)
            for x in range(math.floor(x0),math.ceil(x1))
            for z in range(math.floor(z0),math.ceil(z1))
            if dry_paving(x,z,level)])
        rows = []
        # Keep the native textured field; only project the stone edges.
        for material, face in panel.faces[1:]:
            part = Part(material)
            supported = face.intersection(support)
            for poly in getattr(supported,"geoms",(supported,)):
                if poly.geom_type == "Polygon" and poly.area > .00001:
                    flat(part, poly, .009)
            if not part.positions or supported.area < .45*face.area:
                raise ValueError(f"{panel.key}: insufficient dry paved bearing for {material}")
            rows.append((material,np.asarray(part.positions)))
        return rows
    for x in range(math.floor(x0), math.ceil(x1)):
        for z in range(math.floor(z0), math.ceil(z1)):
            if (panel.footprint.intersection(box(x, z, x+1, z+1)).area > 1e-9
                    and not dry_paving(x, z, level)):
                raise ValueError(f"{panel.key}: inlay lacks uniform dry packed stone at {(x, z)}")
    rows = []
    # The existing grey field keeps its original texture. Draw only the precisely
    # positioned warm bands and stone crosses, 8 mm above the existing rendered top
    # to avoid depth fighting. This has no effect on support or collision.
    for material, geom in panel.faces[1:]:
        part = Part(material)
        for poly in getattr(geom, "geoms", (geom,)):
            if poly.geom_type == "Polygon" and not poly.is_empty:
                flat(part, poly, .008)
        if part.positions:
            rows.append((material, np.asarray(part.positions)))
    if len(rows) != 2:
        raise ValueError(f"{panel.key}: inlay needs both decorative stone roles")
    return rows


def packed_basin_apron(apron, level, dry_grass):
    """Reskin only existing dry grass cells without adding ground or a rim."""
    x0,z0,x1,z1 = apron.footprint.bounds
    cells = [box(x,z,x+1,z+1) for x in range(math.floor(x0),math.ceil(x1))
             for z in range(math.floor(z0),math.ceil(z1)) if dry_grass(x,z,level)]
    support = coverage_union_all(cells)
    parts = {}
    for material, contour in apron.faces:
        placed = contour.intersection(support)
        if placed.area <= 0.5:
            raise ValueError(f"{apron.key}: no supported area for {material}")
        part = parts[material] = Part(material)
        # Bound each visible piece to a small span for mapblock-local meshes.
        for ex in range(math.floor(x0/4)*4,math.ceil(x1/4)*4,4):
            for nz in range(math.floor(z0/4)*4,math.ceil(z1/4)*4,4):
                tile = placed.intersection(box(ex,nz,ex+4,nz+4))
                for poly in getattr(tile,"geoms",(tile,)):
                    if poly.geom_type == "Polygon" and poly.area > 0.00001:
                        flat(part,poly,.008)
    return parts


def write_obj(path, rows, anchor, palette):
    """Twin RH east/north/up -> OBJ RH (-east,up,north). Irrlicht flips OBJ X on load."""
    lines = [f"vt {(i+.5)/len(palette):.8f} .5" for i in range(len(palette))]
    vertices = {}
    faces = []
    for mat, triangles in rows.items():
        uv = palette.index(mat) + 1
        for triangle in triangles:
            indices = []
            for vertex in triangle:
                point = _obj_point(anchor,vertex)
                if point not in vertices:
                    vertices[point] = len(vertices) + 1
                    lines.append("v %.4f %.4f %.4f" % point)
                indices.append(vertices[point])
            if len(set(indices)) == 3:
                faces.append("f " + " ".join(f"{i}/{uv}" for i in indices))
    path.write_text("\n".join(lines + faces) + "\n", encoding="ascii")
    return len(faces)


def write_tiled_obj(path, rows, anchor, uv_m):
    """One material buffer per shared tile. Face normals keep voxel-like hard edges."""
    vertices, uvs, normals = {}, {}, {}
    faces, count = [], 0

    def index(table, value):
        return table.setdefault(value,len(table)+1)

    # Luanti assigns tiles in first OBJ group order (no MTL file is needed).
    tiles = []
    for mat, triangles in rows.items():
        first = True
        for tri, tex in zip(triangles,uv_m[mat],strict=True):
            a,b,c = xyz = np.array([_obj_point(anchor,p) for p in tri])
            normal = np.cross(b-a,c-a)
            length = np.linalg.norm(normal)
            if not length:
                continue
            if first:
                faces.append(f"g {mat}")
                tiles.append(mat)
                first = False
            ni = index(normals,tuple(np.round(normal/length,6)))
            faces.append("f " + " ".join(
                f"{index(vertices,tuple(p))}/{index(uvs,tuple(np.round(uv,5)))}/{ni}"
                for p,uv in zip(xyz,tex,strict=True)))
            count += 1
    if not 1 <= len(tiles) <= 6:
        raise ValueError("a Luanti mesh node requires one to six populated material groups")
    header = [*("v %.4f %.4f %.4f" % p for p in vertices),
              *("vt %.5f %.5f" % p for p in uvs), *("vn %.6f %.6f %.6f" % p for p in normals)]
    path.write_text("\n".join(header+faces)+"\n",encoding="ascii")
    return count,tiles


def anchors(e, n, u):
    x, y, z = round(e), round(u), round(n)
    # Resolve attachment to an empty nearby node; do not replace floors, walls or doors.
    for _, dx, dy, dz in sorted((dx*dx + dy*dy + dz*dz, dx, dy, dz)
                                for dx in range(-4, 5) for dy in range(-4, 6) for dz in range(-4, 5)):
        yield (x + dx, y + dy, z + dz)


def portico_subjects(root, layers, local, materials):
    """Fit the relief as a unit to the same voxel face, leaving physics intact."""
    for screen in porticos(root, layers, local, materials):
        axis = np.array([*screen.frame.u, 0.])
        def seated(part):
            points = np.asarray(part.positions)
            if 0 in screen.frame.u:
                return points + axis * (round(screen.wall) - screen.wall)
            # The furthest corner of a metre cell in this direction sets the
            # safe facing plane. Extend only the buried edge of backing panels
            # into the sawtooth shell; all visible reveals keep their depth.
            radius = .5 * np.abs(axis).sum() + .01
            buried = (points @ axis) > screen.wall + .001
            return points + np.where(buried, radius, -radius)[:, None] * axis

        yield Subject("portico/" + screen.key,
                      [(mat, seated(part)) for mat, part in screen.parts.items()], screen.owner,
                      relief_uv={mat: part.uvs for mat, part in screen.parts.items()},
                      upper_attachment=screen.upper_attachment)


def build_landmarks(root, mod, header, interior):
    grid = Grid(header["x0"], header["z0"], header["w"], header["h"])
    planes = read_planes(mod/"campus.bin", grid.width, grid.height)
    layers = load_layers(root, names=("buildings", "building_forms", "ways", "places", "entrances", "greens", "waters", "surfaces", "terrain"))
    bases, reserved = reserve_hosts(mod, interior, grid, planes["base"])
    return write_landmarks(root, mod, layers, header, grid, planes, bases, reserved)


def write_landmarks(root, mod, layers, header, grid, planes, shell_bases, reserved):
    origin, ids = header["origin_easting_northing"], header["building_ids"]
    ground, water, building_ids, base, top = (planes[k] for k in ("ground","water","building","base","top"))
    local = lambda geom: project_local(geom, origin)
    vocab = {key: read(root / f"twin/vocabulary/{key}.json") for key in ("materials", "components")}
    # Keep the existing mesh and palette indices stable. A new portico in
    # a building sorting before the gates must not rename their packed assets.
    buildings = list(building_subjects(root, layers, local, vocab))
    subjects = [s for s in buildings if not s.entry_attachment]
    subjects.extend(landscape_subjects(root, layers, local, vocab))
    subjects.extend(Subject(w.name, [(m,np.asarray(a)) for m,a in w.surfaces.items()],
                            wet_support=w) for w in basin_walls(root,layers,local))
    subjects.extend(canopy_subjects(root, layers, local))
    subjects.extend(Subject(f"gatehouse/{g.name}", [(m,np.asarray(a)) for m,a in g.surfaces.items()],
                            site_shell=g) for g in gatehouses(root,layers,local))
    subjects.extend(Subject(f"paving/{p.key}", [], paving_panel=p)
                    for p in panels(root, layers, local, vocab["materials"]))
    subjects.extend(Subject(f"apron/{a.key}", [], basin_apron=a)
                    for a in aprons(root,layers,local,vocab["materials"]))
    subjects.extend(Subject(f"sphere/{q.key}", [(q.material, np.asarray(q.mesh().positions))],
                            sphere=q)
                    for q in sphere_placements(root, layers, local, vocab["materials"]))
    subjects.extend(s for s in buildings if s.entry_attachment)
    porticos_at_site = list(portico_subjects(root, layers, local, vocab["materials"]))
    subjects.extend(s for s in porticos_at_site if not s.upper_attachment)
    subjects.extend(Subject(f"shopfront/{g.name}", [(m, np.asarray(a)) for m,a in g.surfaces.items()],
                            site_shell=g) for g in shopfronts(root, layers, local, vocab["materials"]))
    # Append high returns and tapered paths: existing meshes and water-wall indices stay fixed.
    subjects.extend(Subject("upper-eaves/" + wing.name,
                            [(k, np.asarray(p.positions)) for k, p in wing.parts.items()],
                            owner=wing.owner, supports=tuple(wing.bodies),
                            relief_uv={k: p.uvs for k, p in wing.parts.items()})
                    for wing in wing_frames(root, layers, local, quantized=True))
    subjects.extend(Subject(f"turn/{p.key}", [], paving_panel=p)
                    for p in turns(root,layers,local,vocab["materials"]))
    subjects.extend(Subject("corner-shade/" + shade.key,
                            [(k, np.asarray(p.positions)) for k, p in shade.parts.items()],
                            owner=shade.owner, relief_uv={k: p.uvs for k, p in shade.parts.items()})
                    for shade in corner_shades(root, layers, local, vocab["materials"], quantized=True))
    # Upper-wall relief is not an entry attachment. Append it after existing
    # entry, paving and canopy slots so that it cannot rename their atlases.
    subjects.extend(s for s in porticos_at_site if s.upper_attachment)
    material_tiles = (read(mod/"materials.json")["materials"]
                      if any(s.site_shell or s.basin_apron or s.relief_uv for s in subjects) else {})
    path = mod / "textures/campus_landmark_palette.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    def atlas_for(materials, path):
        palette=sorted(materials)
        # Each colour gets 16 texels to survive filtering and mip selection.
        atlas = Image.new("RGB", (16*len(palette), 16))
        for i, mat in enumerate(palette):
            atlas.paste(ImageColor.getrgb(vocab["materials"][mat]["base_color"]), (16*i, 0, 16*i+16, 16))
        atlas.save(path)
        return palette
    palette=atlas_for({mat for s in subjects if not (s.wet_support or s.site_shell or s.paving_panel or s.relief_uv)
                      for mat in (s.original_materials or tuple(k for k,_ in s.surfaces))}, path)
    (mod / "models").mkdir(exist_ok=True)
    records, occupied, solid, shaped, covered = [], set(), set(), [], set()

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

    def dry_level(x, z, level):
        j,i = ij(x,z)
        return ground[j,i] == level and water[j,i] == MISSING and building_ids[j,i] == 0

    # Partial floors may be drawn over the base arrays; never add a second finish
    # to those columns even when the original support was classified as paving.
    finished = mod / "finished.json"
    overlay = {(x, z) for x, z, *_ in read(finished)["columns"]} if finished.is_file() else set()

    def dry_paving(x, z, level):
        j, i = ij(x, z)
        return ((x, z) not in overlay and dry_level(x, z, level)
                and header["surfaces"][int(planes["surf"][j, i])] == "paving")

    def dry_turn(x,z,level):
        j,i = ij(x,z)
        return ((x,z) not in overlay and dry_level(x,z,level)
                and header["surfaces"][int(planes["surf"][j,i])] in {"path","paving","concrete"})

    def dry_grass(x,z,level):
        j,i = ij(x,z)
        return ((x,z) not in overlay and dry_level(x,z,level)
                and header["surfaces"][int(planes["surf"][j,i])] == "grass")

    for number, subject in enumerate(subjects):
        override=None
        deferred = subject.soffit or subject.paving_panel or subject.basin_apron
        means = np.concatenate([a for _, a in subject.surfaces]) if not deferred else None
        if subject.owner:
            ground_sample = np.rint(ground[building_ids == ids.index(subject.owner)]).astype(int)
            elev, frequency = np.unique(ground_sample, return_counts=True)
            if not len(elev):
                raise ValueError("no world columns for " + subject.owner)
            level = int(elev[frequency.argmax()])
        else:
            if subject.paving_panel or subject.basin_apron:
                panel = subject.paving_panel or subject.basin_apron
                spot = panel.footprint.representative_point()
                x, z = math.floor(spot.x), math.floor(spot.y)
            else:
                x, z = np.floor(means[:, :2].mean(axis=0)).astype(int)
            j, i = ij(x, z)
            if subject.wet_support:
                level=int(round(subject.wet_support.water_level))
                if water[j,i] != level:
                    raise ValueError(f"landmark is not on the packed basin datum: {subject.name}")
            else:
                level = int(round(ground[j, i]))
        if subject.soffit:
            roof = packed_soffit(subject.soffit, grid, building_ids, base, top,
                                 ids.index(subject.owner), level)
            subject = replace(subject, surfaces=[(m, np.asarray(a)) for m, a in roof.items()])
            means = np.concatenate([a for _, a in subject.surfaces])
        if subject.paving_panel:
            panel = subject.paving_panel
            subject = replace(subject, surfaces=packed_inlay(panel, level,
                              dry_turn if panel.route_finish else dry_paving))
        tiled_uv = subject.site_shell.uv_m if subject.site_shell else (subject.relief_uv or {})
        if subject.basin_apron:
            parts = packed_basin_apron(subject.basin_apron,level,dry_grass)
            subject = replace(subject,surfaces=[(m,np.asarray(p.positions)) for m,p in parts.items()])
            tiled_uv = {m:p.uvs for m,p in parts.items()}
        if (subject.wet_support or subject.covered_supports or subject.soffit
                or subject.paving_panel):
            # Keep local material projections from touching every other attachment's UVs.
            override=f"campus_landmark_palette_{number+1}.png"
            subject_palette=atlas_for({mat for mat,_ in subject.surfaces},path.with_name(override))
        else:
            subject_palette=palette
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
        texcoords = defaultdict(lambda: defaultdict(list))
        # Alpha and light emission are node-wide in the engine. Keep the
        # transparent pane separate from the six opaque shell finishes and
        # from the warm lamp, so neither the trim nor the roof becomes lit.
        passes = {}
        if isinstance(subject.site_shell, Shopfront):
            shop = subject.site_shell
            passes = {shop.glazing: "glass", shop.lamp: "lamp", shop.lining: "lining"}
        for mat, a in subject.surfaces:
            triangles = (a + offset + np.array([-.5, -.5, level+.5])).reshape((-1, 3, 3))
            uv_m = (np.asarray(tiled_uv[mat]).reshape((-1,3,2))
                    if tiled_uv else (None for _ in triangles))
            for tri, uv in zip(triangles,uv_m,strict=True):
                # Each small source is mapblock-local so distant mapblocks cannot cull a sign.
                e, n, u = tri.mean(axis=0)
                key = math.floor(e/8),math.floor(n/8),math.floor(u/8),passes.get(mat, "")
                groups[key][mat].append(tri)
                if uv is not None:
                    texcoords[key][mat].append(uv)
        # Visual-only stone must not inherit a shape or reserve a collision cube.
        blocked = ((solid | covered | {tuple(p[0]) for p in shaped})
                   if subject.paving_panel or subject.basin_apron else ())
        def free(pos):
            # Keep all facade hosts above the walkable landing, even when it
            # is later filled to a fractional grade by the physical stair pass.
            return (pos not in occupied and pos not in blocked and clear(pos)
                    and (not subject.relief_uv or pos[1] >= level + 5)
                    and (not subject.basin_apron or dry_grass(pos[0],pos[2],level))
                    and (not subject.sphere or dry_paving(pos[0],pos[2],level)))

        parts = []
        for key, rows in sorted(groups.items()):
            points = np.concatenate([t for seq in rows.values() for t in seq])
            pos = next((p for p in anchors(*points.mean(axis=0)) if free(p)), None)
            if pos is None:
                # A decorative support may be inside a solid authored voxel body; its mesh
                # can be anchored outside it without replacing the original node.
                px, pz, pu = points.mean(axis=0)
                px, pz = round(px), round(pz)
                j, i = ij(px, pz)
                pos = next((p for p in anchors(px, pz, max(float(top[j, i]), pu))
                            if free(p)), None)
            if pos is None:
                raise ValueError("no empty anchor for " + subject.name)
            occupied.add(pos)
            model = f"campus_landmark_{len(occupied):03d}"
            destination = mod/"models"/(model+".obj")
            if tiled_uv:
                faces,mats = write_tiled_obj(destination,rows,pos,texcoords[key])
                # All previously opaque glazing stays opaque. The shop glass
                # has an actual closed display behind it, not an empty shell.
                options = {}
                if key[-1] == "glass":
                    tiles = [material_tiles[k]["texture"] + "^[opacity:115" for k in mats]
                    options["blend"] = True
                else:
                    tiles = [material_tiles[k]["texture"] +
                             ("^[noalpha" if material_tiles[k]["kind"]=="glass" else "") for k in mats]
                    if key[-1] == "lamp":
                        options["light"] = 13
                parts.append({"model":model,"pos":list(pos),"triangles":faces,"tiles":tiles,**options})
            else:
                faces = write_obj(destination,rows,pos,subject_palette)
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
                    elif (poly,low,high) in subject.covered_supports:
                        j,i=ij(x,z)
                        if (building_ids[j,i] == ids.index(subject.owner)
                                and shell_bases[j,i] <= y < top[j,i]
                                and y > max(ground[j,i],water[j,i])):
                            covered.add(pos)
        if (wall := subject.wet_support) is not None:
            xmin,zmin,xmax,zmax=wall.plan.bounds
            for x in range(math.floor(xmin),math.ceil(xmax)):
                for z in range(math.floor(zmin),math.ceil(zmax)):
                    hit=wall.plan.intersection(box(x,z,x+1,z+1))
                    if hit.area<.005:
                        continue
                    j,i=ij(x,z)
                    # Never turn a dry footway into part of an estimated basin wall.
                    if water[j,i] != level:
                        continue
                    left,front,right,back=hit.bounds
                    for y in range(level+1,math.ceil(level+1+wall.height)):
                        if not clear((x,y,z)):
                            raise ValueError(f"basin relief intersects a packed structure: {subject.name}")
                        hi=min(.5,level+.5+wall.height-y)
                        bounds=[left-x-.5,-.5,front-z-.5,right-x-.5,hi,back-z-.5]
                        shaped.append([[x,y,z],[round(t,4) for t in bounds]])
        if (unit := subject.site_shell) is not None:
            known = solid | covered | {tuple(row[0]) for row in shaped}
            support = dry_grass if isinstance(unit, Shopfront) else dry_level
            new_shapes = shaped_rooms(unit, level, support, clear)
            if any(tuple(node) in known for node,_ in new_shapes):
                raise ValueError(f"{unit.name} overlaps another placed landmark")
            shaped.extend(new_shapes)
        if (sphere := subject.sphere) is not None:
            r = sphere.radius
            cx, cz, half = sphere.x, sphere.z, sphere.half_collision
            known = solid | covered | {tuple(row[0]) for row in shaped}
            for x in range(math.floor(cx-r), math.ceil(cx+r)):
                for z in range(math.floor(cz-r), math.ceil(cz+r)):
                    if not dry_paving(x,z,level):
                        raise ValueError(f"stone sphere requires continuous dry paving: {sphere.key}")
                    left, bottom = max(x,cx-half), max(z,cz-half)
                    right, upper = min(x+1,cx+half), min(z+1,cz+half)
                    if min(right-left,upper-bottom) <= .001:
                        continue
                    node = (x,level+1,z)
                    if node in known or not clear(node):
                        raise ValueError(f"stone sphere collision overlap: {sphere.key}")
                    shape_bounds = [left-x-.5, -.5, bottom-z-.5, right-x-.5,
                                    min(.5,sphere.height-.5), upper-z-.5]
                    shaped.append([list(node),[round(t,4) for t in shape_bounds]])
        record = {"subject": subject.name, "parts": parts,
                  "face_offset_m": round(float(np.linalg.norm(offset)), 3)}
        if override:
            record["texture"]=override
        if subject.name.startswith("glyph/"):
            record["front"] = normal[:2].tolist()
        records.append(record)
    # A visual anchor may itself be in the collision volume; retain both there.
    body = {"schema": 1, "subjects": records, "solid": sorted(solid)}
    if shaped:
        body["shaped"]=shaped
    if covered:
        body["covered"]=sorted(covered)
    (mod / "landmarks.json").write_text(json.dumps(body, separators=(",", ":"), ensure_ascii=False)+"\n",
                                        encoding="utf8")
    return body
