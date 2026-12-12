"""Keep authored dry passage ground separate from the building's seating datum."""
from collections import defaultdict
from pathlib import Path

import numpy as np
from shapely.affinity import translate
from shapely.geometry import shape as geometry
from shapely.ops import unary_union

from src.map.authored import WGS_TO_M, project_local
from src.map.passage_routes import load_structures
from .format import MISSING, SURFACES
from .grade_seams import DRY_FINISHES, envelope, neighbours


def passage_columns(root: Path, layers, origin, grid, fields, grades, solids, anchors):
    """Return eighth-metre finished tops in validated declared through apertures.

    Building forms and the immutable column planes still decide wall and roof
    elevations. Only the exposed floor of a declared covered route is restored
    from the same authored terrain used by the map. A shallow shoulder tapers
    towards the original grade *under the same roof* rather than leave a trench
    along the edge of the opening; no unrelated building or wet cell is touched.
    """
    openings = load_structures(root / "map/layers/structure_openings.geojson",
                               layers["buildings"] + layers["building_forms"], WGS_TO_M)
    models = {f["properties"]["id"]:f["properties"].get("building", f["properties"]["id"])
              for k in ("buildings","building_forms") for f in layers[k]}
    sports = grid.mask(unary_union([project_local(geometry(f["geometry"]), origin)
                                  for f in layers["sports"]]))
    collidable = defaultdict(list)
    for x,y,z in solids:
        collidable[x,z].append(y)
    result = {}
    for s in openings:
        if not any(o.role == "through" for o in s.openings):
            continue
        op = translate(s.footprint, xoff=-origin[0], yoff=-origin[1])
        owner = fields["ids"].index(models[s.id])
        owned = grid.mask(op) & (fields["building"] == owner)
        dry = owned & (fields["water"] == MISSING) & ~sports
        material = fields["surf"]
        routes = np.isin(material, [SURFACES.index(k) for k in DRY_FINISHES | {'grass', 'green'}])
        cover_materials = DRY_FINISHES | {"grass", "green"}
        shoulder = dry & np.isin(material, [SURFACES.index(k) for k in cover_materials])
        J,I = np.where(shoulder)
        mount = defaultdict(list)
        for x,y,z in anchors:
            j,i = z-grid.z0, x-grid.x0
            if 0 <= j < grid.height and 0 <= i < grid.width and shoulder[j,i]:
                mount[x,z].append(y)
        def cell(j,i):
            return int(i+grid.x0),int(j+grid.z0)
        def ix(q):
            return q[1]-grid.z0,q[0]-grid.x0
        for aperture in s.openings:
            if aperture.role != "through":
                continue
            shape = translate(aperture.polygon, xoff=-origin[0], yoff=-origin[1]).intersection(op)
            required = grid.mask(shape)
            if not required.any() or np.any(required & (~dry | ~routes)):
                raise ValueError(f"{aperture.id}: opening is missing continuous dry authored surface")
            # Bounds are on grade in the map plane; +.5 converts node centre
            # grade to its actual walking surface in Luanti.
            hi = aperture.ground_m if aperture.ground_max_m is None else aperture.ground_max_m
            ideal = np.rint((grades.clip(aperture.ground_m, hi)+.5)*8)
            protected = np.minimum(ideal, fields["base"]*8-20) # 2 m free below the shell underside
            seeds = []
            for j,i in zip(*np.nonzero(required),strict=True):
                q=cell(j,i)
                top=int(ideal[j,i])
                old=int(fields["ground"][j,i])*8+4
                if (protected[j,i] != top or any(y*8+4 > top and y*8-4 < top+16 for y in collidable[q])
                        or any(old <= y*8-4 < top for y in mount[q])):
                    raise ValueError(f"{aperture.id}: declared route has blocked headroom at {q}")
                if top < old-3:
                    raise ValueError(f"{aperture.id}: lowering ground through an authored sill is unverified at {q}")
                seeds.append((q,top,q))
            family={}
            for j,i in zip(J,I,strict=True):
                q=cell(j,i)
                target=int(protected[j,i])
                old=int(fields["ground"][j,i])*8+4
                if (fields["base"][j,i] - fields["ground"][j,i] >= 3
                        and not any(old <= y*8-4 < target for y in mount[q])
                        and not any(y*8+4>old and y*8-4<target+16 for y in collidable[q])):
                    family[q]=0
                elif required[j,i]:
                    family[q]=0
            if any(q not in family for q,_,_ in seeds):
                raise ValueError(f"{aperture.id}: incomplete covered grade domain")
            extended,_ = envelope(family,seeds,-1,3)
            for q,top in extended.items():
                ji=ix(q)
                old=int(fields["ground"][ji])*8+4
                top=min(top,int(protected[ji]))
                if top <= old:
                    # An already-flat passage needs no cap; never lower a curb.
                    continue
                srf=int(material[ji])
                prior = result.get(q)
                if prior and prior != [top,srf]:
                    raise ValueError(f"{aperture.id}: overlapping passage ground at {q}")
                result[q]=[top,srf]
    # No new walkable-to-walkable cliff. Steep edges at an existing pier are
    # not crossings and must not be "solved" by burying the pier or its mesh.
    surface = fields["ground"].astype(np.int32)*8+4
    def index(q):
        return q[1]-grid.z0,q[0]-grid.x0
    def dry_clear(q, top):
        j,i=index(q)
        return (fields["water"][j,i]==MISSING and SURFACES[fields["surf"][j,i]]!="steps"
                and not (fields["building"][j,i] and int(fields["base"][j,i])*8-4<top+16
                         and int(fields["top"][j,i])*8-4>top)
                and not any(y*8+4>top and y*8-4<top+16 for y in collidable[q]))
    for q,(y,_) in result.items():
        for n in neighbours(*q):
            j,i=index(n)
            if not (0<=j<grid.height and 0<=i<grid.width):
                raise ValueError("unanchored passage ground at packed boundary")
            ny=result.get(n,(surface[j,i],0))[0]
            if abs(ny-y)>max(3,abs(surface[index(q)]-surface[j,i])) and dry_clear(q,y) and dry_clear(n,ny):
                raise ValueError(f"new walkable passage seam exceeds 3/8 m at {q} and {n}")
    return result


def write_passages(root, mod, header):
    """Write dry passage tops and the mapped exterior stair approaches."""
    from .entry_approach import entrance_columns
    from .grade_mesh import mesh_shape, write_mesh
    import json
    from src.map.authored import load_layers, origin_of
    from .columns import terrain
    from .format import read_planes
    from .grid import Grid

    layers = load_layers(root, names=("campuses", "terrain", "sports", "buildings", "building_forms"))
    origin = origin_of(layers)
    grid = Grid(header["x0"], header["z0"], header["w"], header["h"])
    fields = read_planes(mod / "campus.bin", grid.width, grid.height)
    landmark = json.loads((mod / "landmarks.json").read_bytes())
    mounts = [part["pos"] for subject in landmark["subjects"] for part in subject["parts"]]
    shell = fields["base"].copy()
    for z, x0, x1, y in json.loads((mod / "interiors.json").read_bytes())["bases"]:
        shell[z-grid.z0, x0-grid.x0:x1-grid.x0+1] = y
    raw, _, _ = terrain(layers, grid, lambda f:project_local(geometry(f["geometry"]), origin))
    cells = passage_columns(root, layers, origin, grid, {**fields, "base": shell, "ids": header["building_ids"]},
                            raw, landmark["solid"], mounts)
    trees = json.loads((mod / "vegetation.json").read_bytes())["anchors"]
    if any((x, z) in cells for x, _, z, *_ in trees):
        raise ValueError("declared passage overlaps tree support")
    frozen = {(x,z) for x,_,z,*_ in trees + mounts + landmark["solid"]}
    approaches, ramps = entrance_columns(root, mod, layers, origin, grid, fields, raw, frozen)
    if approaches.keys() & cells.keys():
        raise ValueError("covered passage overlaps an exterior stair approach")
    cells.update(approaches)
    mats = json.loads((mod / "materials.json").read_bytes())
    entries, nodes = [], {}
    for (x, z), (top, s) in sorted(cells.items()):
        texture = mats["materials"][mats["ground"][SURFACES[s]]]["texture"]
        ramp = ramps.get((x,z))
        if ramp:
            values, sides = ramp
            if len(set(values)) == 1 and values[0] % 4 == 0:
                top, ramp = values[0] // 4, None
        if ramp:
            y, rel, mesh = mesh_shape(values, sides)
            key = f"fgrm_{s}_{mesh.removeprefix('campus_grade_')}"
            if key not in nodes:
                write_mesh(mod/"models"/f"{mesh}.obj", rel, sides)
                nodes[key] = [s, 8, texture, texture, mesh, rel]
        else:
            y = (top - 5) // 8 + 1
            height = (top - 5) % 8 + 1
            key = f"fgr_{s}_{height}_0000"
            ji = z-grid.z0, x-grid.x0
            if y == fields["ground"][ji] and height == 8 and s == fields["surf"][ji]:
                continue
            nodes[key] = [s, height, texture, texture]
        entries.append([x, z, y, key])
    data = dict(schema="finished-grade-feasibility/1", units_per_m=8, nodes=nodes, columns=entries)
    with (mod / "finished.json").open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, separators=(",", ":")) + "\n")
    return data
