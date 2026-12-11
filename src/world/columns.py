"""Compile the shared authored layers into a versioned one-metre raster."""
from collections import defaultdict
from pathlib import Path
import json

import numpy as np
from PIL import ImageColor
from scipy.interpolate import griddata
from shapely import buffer
from shapely.geometry import shape
from shapely.ops import unary_union
import zstandard

from src.map.authored import load_layers, origin_of, project_local
from src.map.twin_paving import from_layers as read_paving
from .format import ARRAYS, FORMAT, MISSING, SURFACES, VERSION
from .grid import Grid
from .massing import gallery_finish
from .materials import way_surface, write_materials
from .vegetation import write_vegetation

LAYERS = ("campuses", "terrain", "greens", "surfaces", "sports", "ways", "waters",
          "buildings", "building_forms", "places", "entrances")
ROAD_PRIORITY = ("path", "curated_path", "footway", "track", "steps", "pedestrian",
                 "living_street", "service", "unclassified", "residential", "tertiary", "secondary")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def terrain(layers, grid, local):
    points = [(local(f), f["properties"]) for f in layers["terrain"]]
    (datum,) = (p["height_m"] for _, p in points if p["kind"] == "datum")
    grades = [(g.x, g.y, p["height_m"] - datum) for g, p in points
              if p["kind"] in ("datum", "grade", "relief")]
    xyz = np.asarray(grades)
    X, Z = grid.xs[None, :], grid.zs[:, None]
    g = griddata(xyz[:, :2], xyz[:, 2], (X, Z), method="linear")
    missing = np.isnan(g)
    if missing.any():
        j, i = np.where(missing)
        g[j, i] = griddata(xyz[:, :2], xyz[:, 2], (grid.xs[i], grid.zs[j]), method="nearest")
    levels = {p["water"]: p["water_level_m"] - datum for _, p in points if p.get("water")}
    return g, datum, levels


def surfaces(root, layers, grid, local, ground, levels, origin):
    surf = np.zeros(grid.shape, dtype=np.uint8)
    water = np.full(grid.shape, MISSING, dtype="<i2")
    for layer, material in (("greens", "green"), ("surfaces", "paving"), ("sports", "concrete")):
        for f in layers[layer]:
            surf[grid.mask(local(f))] = SURFACES.index(material)
    ways = read_json(root / "twin/landscape/ground.json")["ways"]
    by_kind = defaultdict(list)
    for f in layers["ways"]:
        kind = f["properties"]["kind"]
        if kind in ways and f["geometry"]:
            by_kind[kind].append(local(f))
    for kind in ROAD_PRIORITY:
        if kind not in by_kind:
            continue
        spec = ways[kind]
        road = unary_union([buffer(g, spec["width_m"] / 2, cap_style="flat") for g in by_kind[kind]])
        surf[grid.mask(road)] = SURFACES.index(way_surface(kind, spec))
    # One geographic footprint, the same one used by the detailed twin. Zone
    # inlays and seams are finish, not another ground level. Keep any existing
    # asphalt / steps etc. if this one-metre grid rounds an edge differently.
    partition = read_paving(root, layers, lambda geom: project_local(geom, origin),
                            local(layers["campuses"][0]))
    hit = grid.mask(partition.footprint)
    replaceable = np.isin(surf, [SURFACES.index(k) for k in ("grass", "path")])
    surf[hit & replaceable] = SURFACES.index("paving")
    for f in layers["waters"]:
        hit = grid.mask(local(f))
        level = levels[f["properties"]["id"]]
        surf[hit] = SURFACES.index("water")
        water[hit] = round(level)
        ground[hit] = np.minimum(ground[hit], level - 2)
    return surf, water


def connected_base(selected, owner, intervals):
    """Base of the top connected authored interval, leaving vertical gaps open."""
    base = selected.copy()
    # Descend in upper-edge order, so any later span cannot bridge an already
    # skipped gap. Only the selected building's own spans can extend its shell.
    for mask, bottom, top in sorted(intervals, key=lambda span: -span[2]):
        hit = mask & owner & (bottom < base) & (top >= base)
        base[hit] = bottom
    return base


def buildings(root, layers, grid, local, ground):
    bld = np.zeros(grid.shape, dtype="<u2")
    base = np.zeros(grid.shape, dtype="<i2")
    top = np.full(grid.shape, MISSING, dtype="<i2")
    colour = np.zeros(grid.shape, dtype=np.uint8)
    ids, names, palette = [""], [""], {}
    materials = read_json(root / "twin/vocabulary/materials.json")
    parts = defaultdict(list)
    for f in layers["building_forms"]:
        parts[f["properties"]["building"]].append(f)

    for f in layers["buildings"]:
        p = f["properties"]
        ident = p["id"]
        footprint = grid.mask(local(f))
        massing = parts[ident] or [{"geometry": None, "properties": {
            "base": p.get("min_height_m") or 0, "top": p.get("height_m") or 6}}]
        masks = [grid.mask(local(part)) if part["geometry"] else footprint for part in massing]
        supported = footprint | np.logical_or.reduce(masks)
        if not supported.any():
            continue
        ids.append(ident)
        names.append(p.get("name") or ident.split("/")[-1])
        floor = int(np.floor(np.min(ground[supported]))) + 1
        ground[supported] = floor - 1
        grammar = root / "twin/buildings" / (ident.split("/", 1)[-1] + ".json")
        spec = read_json(grammar) if grammar.exists() else {}
        wall = spec.get("wall")
        fallback = materials[wall]["base_color"] if isinstance(wall, str) and wall in materials else None
        gallery = gallery_finish(spec, p)
        intervals = []
        for part, mask in zip(massing, masks):
            q = part["properties"]
            bottom = q["base"] or 0
            if q["top"] <= bottom:
                raise ValueError(f"{ident}: nonpositive authored massing height")
            # Only the spanning roof belongs to the building shell. Authored
            # posts, bench and battens are already emitted by gallery_subject
            # with independent physical supports; joining them to this shell
            # adds floor slabs, facade panels and glass to an open passage.
            if gallery and bottom <= p["min_height_m"]:
                continue
            y0 = floor + int(round(bottom))
            # Half-open voxel intervals cannot represent a positive slab with zero cells.
            y1 = max(y0 + 1, floor + max(3, int(round(q["top"]))))
            intervals.append((mask, y0, y1))
            hit = mask & (top < y1)
            rgb = ImageColor.getrgb(fallback or q.get("color") or "#D8D4CC")
            swatch = tuple(min(255, (c // 24) * 24 + 12) for c in rgb)
            colour_index = palette.setdefault(swatch, len(palette))
            if colour_index > 255 or len(ids) > 65536:
                raise ValueError("column indices exceed the v1 storage contract")
            bld[hit], base[hit], top[hit], colour[hit] = len(ids) - 1, y0, y1, colour_index
        if gallery and not intervals:
            raise ValueError(f"{ident}: no authored roof above the open gallery construction")
        if len(intervals) > 1:
            rows, cols = np.nonzero(supported)
            crop = np.s_[rows.min():rows.max()+1, cols.min():cols.max()+1]
            base[crop] = connected_base(base[crop], bld[crop] == len(ids) - 1,
                                        [(mask[crop], lo, hi) for mask, lo, hi in intervals])
    return bld, base, top, colour, ids, names, palette


def compile_columns(root: Path, mod: Path):
    """Materialize all generated files in a staged campus mod; return the public header."""
    root, mod = Path(root), Path(mod)
    mod.mkdir(parents=True, exist_ok=True)
    layers = load_layers(root, names=LAYERS)
    origin = origin_of(layers)

    def local(f):
        return project_local(shape(f["geometry"]), origin)

    grid = Grid.around(local(layers["campuses"][0]))
    ground, datum, levels = terrain(layers, grid, local)
    surf, water = surfaces(root, layers, grid, local, ground, levels, origin)
    bld, base, top, colour, ids, names, palette = buildings(root, layers, grid, local, ground)
    places, doors = [], []
    for layer, out in (("places", places), ("entrances", doors)):
        for f in layers[layer]:
            if f["geometry"] and f["geometry"]["type"] == "Point":
                pt = local(f)
                if layer == "places":
                    out.append([round(pt.x, 1), round(pt.y, 1), f["properties"].get("name", "")])
                else:
                    out.append([int(np.floor(pt.x)), int(np.floor(pt.y))])
    gate = next(([x, z] for x, z, name in places if name == "南门"), None)
    if gate is None:
        raise ValueError("the authored south gate is missing")
    dry = (surf != SURFACES.index("water")) & (bld == 0)
    if not dry.any():
        raise ValueError("the south gate has no dry spawn column")
    d2 = (grid.xs[None, :] - gate[0]) ** 2 + (grid.zs[:, None] - gate[1]) ** 2
    j, i = np.unravel_index(np.argmin(np.where(dry, d2, np.inf)), grid.shape)
    planes = (np.rint(ground), water, surf, bld, base, top, colour)
    raw = b"".join(plane.astype(dtype, copy=False).tobytes(order="C")
                   for plane, (_, _, dtype) in zip(planes, ARRAYS, strict=True))
    (mod / "campus.bin").write_bytes(zstandard.ZstdCompressor(level=19).compress(raw))
    header = {
        "format": FORMAT, "version": VERSION,
        "x0": grid.x0, "z0": grid.z0, "w": grid.width, "h": grid.height,
        "origin_easting_northing": origin, "crs": "EPSG:32650", "datum_height_m": datum,
        "surfaces": list(SURFACES), "arrays": [f"{n}:{t}" for n, t, _ in ARRAYS],
        "building_ids": ids, "names": names, "palette": ["#%02X%02X%02X" % c for c in palette],
        "spawn": [float(grid.xs[i]), float(grid.zs[j])], "places": places, "doors": doors,
    }
    (mod / "campus.json").write_text(json.dumps(header, ensure_ascii=False, separators=(",", ":")) + "\n",
                                    encoding="utf-8", newline="\n")
    write_materials(root, mod, ids)
    write_vegetation(root, mod, layers, header, planes)
    from .facilities import build_facilities
    build_facilities(root, mod, layers, origin, grid, ground, surf, bld)
    return header
