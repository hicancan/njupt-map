"""Fit optional authored façade bands and glazing to existing metre shell nodes.

The sidecar only colours occupied outer nodes; it cannot create walls, interiors,
or walkable geometry. Form selectors use canonical map IDs, not world coordinates.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from shapely.geometry import shape, Polygon
from twinview_compile import building, components

from src.map.authored import load_layers, project_local
from src.map.storey_levels import storey_layout
from .format import read_planes
from .grid import Grid


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def finite(value, low=0, high=10000):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"invalid facade value {value!r}")
    return value


def encode(grid, mask, row):
    j, i = np.where(mask)
    origin = [int(i.min()+grid.x0), int(j.min()+grid.z0)]
    runs = []
    for z in np.unique(j):
        edge = np.diff(np.r_[False, mask[z, :], False]).nonzero()[0].reshape(-1, 2)
        runs.extend([int(z+grid.z0), int(a+grid.x0), int(b+grid.x0)] for a, b in edge)
    return {**row, "origin": origin, "runs": runs}


def facing_columns(grid, polygon, where):
    """Sample the first metre inside a selected wall, not every cell in its form."""
    if (not isinstance(polygon, Polygon) or set(where) - {"ring", "facing", "min_length_m"}
            or where.get("ring") not in ("outer", "inner")
            or not isinstance(where.get("facing"), list)
            or not where["facing"] or set(where["facing"]) - set("NESW")):
        raise ValueError("expected a ring and cardinal facade selector")
    finite(where.get("min_length_m", 0))
    selected = np.zeros(grid.shape, dtype=bool)
    for kind, ring in building.rings(polygon):
        for run in building.paths(ring):
            _, _, nx, nz, _ = run.face(run.length/2, run.length)
            if building.matches(where, kind, building.facing(nx, nz), run.length):
                a, b = run.points
                selected |= grid.mask(Polygon([a, b, (b[0]-nx, b[1]-nz), (a[0]-nx, a[1]-nz)]))
    return selected


def vent_finish(mod, wall, definition):
    """Bake one opaque repeat from the shared vent generator and both palette tiles."""
    from PIL import Image, ImageDraw
    registry = mod / "materials.json"
    data = read(registry)
    mats = data["materials"]
    recess = definition["materials"]["recess"]
    name = f"vent-{wall}-{recess}"
    if name not in mats:
        mesh = components.GENERATORS[definition["generator"]](
            dict(cols=1, rows=1, w_m=1, h_m=1))["recess"]
        dest = mod / "textures"
        with Image.open(dest / mats[wall]["texture"]) as face, Image.open(dest / mats[recess]["texture"]) as ink:
            if face.mode != "RGB" or ink.mode != "RGB":
                raise ValueError("vent inlay must be opaque")
            stencil = Image.new("1", face.size)
            pen = ImageDraw.Draw(stencil)
            for tri in np.asarray(mesh.positions).reshape(-1,3,3):
                pen.polygon([((x+.5)*face.width, (1-z)*face.height) for x, _, z in tri], fill=1)
            node = "campus:mat_" + name.replace("-", "_")
            texture = node.replace(":", "_") + ".png"
            Image.composite(ink, face, stencil).save(dest / texture)
        mats[name] = dict(node=node, texture=texture, kind=mats[wall]["kind"])
        registry.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True,
                                       separators=(",", ":"))+"\n", encoding="utf-8")
    return name


def insets(root, mod, grid, spec, spans, polygon, mask, row):
    """Project only complete metre-pitch reliefs wholly on the selected solid face."""
    built = building.Built(spec["id"])
    height = sum(h for _, h in spans)
    building.facades(built, spec, polygon, 0, height, spans, len(spans), spec["wall"], [])
    j, i = np.where(mask)
    xs, zs = grid.xs[i], grid.zs[j]
    for placement in built.placements:
        if placement.component != "vent-grid":
            continue
        definition = read(root / "twin/vocabulary/components.json")[placement.component]
        dims = {**definition["defaults"], **placement.params}
        width, height = dims["w_m"], dims["h_m"]
        dx, dz = xs-placement.x, zs-placement.y
        c, s = math.cos(placement.yaw), math.sin(placement.yaw)
        hit = (abs(c*dx+s*dz) < width/2) & (abs(-s*dx+c*dz) < 1)
        if not hit.any():
            continue
        bottom = math.floor(placement.z+.5)
        if (width != dims["cols"] or height != dims["rows"] or hit.sum() != width
                or bottom < row["range"][0] or bottom+height > row["range"][1]):
            raise ValueError("vent needs a complete metre-pitch panel")
        panel = np.zeros(grid.shape, dtype=bool)
        panel[j[hit], i[hit]] = True
        material = vent_finish(mod, row["solid"], definition)
        yield encode(grid, panel, {**row, "range": [bottom, bottom+height], "solid": material})


def compile_plan(root: Path, mod: Path):
    """Emit build-local IDs, run-length column masks and relative storey spans."""
    H = read(mod / "campus.json")
    cells = read_planes(mod / "campus.bin", H["w"], H["h"])
    grid = Grid(H["x0"], H["z0"], H["w"], H["h"])
    layers = load_layers(root, names=("buildings", "building_forms"))
    owner = {f["properties"]["id"]: f for f in layers["buildings"]}
    key = {f["properties"]["id"]: f for f in layers["building_forms"]}
    materials = read(root / "twin/vocabulary/materials.json")
    plans = []
    for f in sorted((root / "twin/buildings").glob("*.json")):
        spec = read(f)
        bid, rules = spec["id"], spec.get("world_facade", [])
        if not rules:
            continue
        props = owner[bid]["properties"]
        k = H["building_ids"].index(bid)
        spans = storey_layout(props["levels"], props["height_m"],
                              authored=props.get("storey_heights_m"), profile=spec.get("storeys"))
        available = cells["building"] == k
        for r in rules:
            if set(r) - {"where", "forms", "range_m", "bay_m", "pier_m", "glass", "pier", "band", "solid", "rim"}:
                raise ValueError(f"{bid}: unknown world facade property")
            forms = r.get("forms", [])
            mask = available.copy()
            if forms:
                m = np.zeros(grid.shape, dtype=bool)
                for sign in forms:
                    feature = key[sign]
                    if feature["properties"]["building"] != bid:
                        raise ValueError(f"{bid}: foreign facade form {sign}")
                    polygon = project_local(shape(feature["geometry"]), H["origin_easting_northing"])
                    m |= grid.mask(polygon)
                mask &= m
            low, high = (finite(x) for x in r.get("range_m", (0, 100)))
            if low >= high or not mask.any():
                raise ValueError(f"{bid}: empty facade rule")
            row = {"id": k, "range": [low, high], "storeys": [round(z, 4) for z, span in spans]}
            for field in ("glass", "pier", "band", "solid", "rim"):
                if field in r:
                    mat = materials[r[field]]
                    if ((field == "glass") != (mat["pattern"]["kind"] == "glass")):
                        raise ValueError(f"{bid}: wrong facade material role {field}")
                    row[field] = r[field]
            if "solid" in row and ("glass" in row or "bay_m" in r or "pier_m" in r):
                raise ValueError(f"{bid}: solid cannot also be glazed")
            if "solid" not in row:
                bay = finite(r["bay_m"], 2)
                pier = finite(r["pier_m"], 0, bay - 1)
                row["bay"] = bay
                row["post"] = pier
            if "where" in r:
                if len(forms) != 1:
                    raise ValueError(f"{bid}: directional facade needs one form")
                mask &= facing_columns(grid, polygon, r["where"])
                if not mask.any():
                    raise ValueError(f"{bid}: empty directional facade")
                if "solid" in row:
                    plans.extend(insets(root, mod, grid, spec, spans, polygon, mask, row))
            plans.append(encode(grid, mask, row))
    (mod / "facades.json").write_text(json.dumps({"version": 1, "plans": plans},
                                                separators=(",", ":"))+"\n", encoding="utf-8")
    return plans
