"""Audit the shipped Luanti column model against its authors' spatial layers.

The reference rasterizer intersects polygon edges with horizontal scan lines.
It neither imports the generator nor trusts its advertised extent, palette,
building numbering or masks. Rows are exported with geographic north on top.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import tarfile

import numpy as np
from PIL import Image
from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator
from shapely.geometry import Polygon, MultiPolygon, shape
from shapely import buffer, contains_xy
import zstandard

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.map.twin_paving import from_layers as read_paving
from .massing import gallery_finish

MEMBER = "luanti/games/njupt/mods/campus/"
SURF = ("grass", "green", "paving", "concrete", "asphalt", "path", "steps", "water")
COLORS = ((112, 154, 83), (77, 132, 66), (190, 186, 174), (193, 194, 188),
          (60, 63, 64), (172, 155, 126), (138, 138, 135), (62, 121, 181))
ROADS = ("path", "curated_path", "footway", "track", "steps", "pedestrian",
         "living_street", "service", "unclassified", "residential", "tertiary", "secondary")
KINDS = ("campuses", "greens", "surfaces", "sports", "waters", "ways", "buildings",
         "building_forms", "terrain", "places", "entrances")
DTYPES = {"i16": "<i2", "u16": "<u2", "u8": "u1", "i8": "i1", "i32": "<i4", "u32": "<u4"}


def read_columns(path, is_pack):
    path = Path(path)
    if is_pack:
        pieces = {}
        with path.open("rb") as src, zstandard.ZstdDecompressor().stream_reader(src) as decoded:
            with tarfile.open(fileobj=decoded, mode="r|") as archive:
                for m in archive:
                    if m.name not in (MEMBER + "campus.json", MEMBER + "campus.bin"):
                        continue
                    if not m.isfile() or m.name in pieces:
                        raise ValueError("invalid or duplicate campus member: " + m.name)
                    pieces[m.name] = archive.extractfile(m).read()
        header, compressed = (pieces[MEMBER + name] for name in ("campus.json", "campus.bin"))
    else:
        header, compressed = ((path / name).read_bytes() for name in ("campus.json", "campus.bin"))
    h = json.loads(header)
    if h.get("format") != "njupt-campus-columns" or h.get("version") != 1:
        raise ValueError("unsupported campus column format/version")
    height, width = h["h"], h["w"]
    if min(height, width) < 1 or width * height > 16_000_000:
        raise ValueError("invalid world dimensions")
    n = height * width
    names, fields = [], []
    for spec in h["arrays"]:
        name, kind = spec.split(":")
        if name in names or kind not in DTYPES:
            raise ValueError("invalid array declaration: " + spec)
        names.append(name)
        fields.append(np.dtype(DTYPES[kind]))
    if ("surf" not in names or fields[names.index("surf")] != np.dtype("u1") or
            "building" not in names or fields[names.index("building")] != np.dtype("<u2")):
        raise ValueError("invalid semantic array types")
    size = n * sum(dt.itemsize for dt in fields)
    # Limit the decoder to the declared layout, including frames without a size hint.
    import io
    with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(compressed)) as reader:
        blob = reader.read(size + 1)
    if len(blob) != size:
        raise ValueError(f"column payload length {len(blob)} != {size}")
    offset, arrays = 0, {}
    for name, dt in zip(names, fields):
        arrays[name] = np.frombuffer(blob, dtype=dt, count=n, offset=offset).reshape(height, width)
        offset += n * dt.itemsize
    return h, arrays


def spans(poly, extent):
    """Yield strictly-interior cells as (south-first row, inclusive col, exclusive col).

    Crossing parity handles holes; disjoint MultiPolygon parts paint independently.
    Only rows exactly coincident with a vertex use a strict point predicate, to
    exclude horizontal boundaries and vertices without an arbitrary epsilon.
    """
    x0, z0, width, height = extent
    if poly.is_empty:
        return
    if isinstance(poly, MultiPolygon):
        for part in poly.geoms:
            yield from spans(part, extent)
        return
    if not isinstance(poly, Polygon):
        raise ValueError(f"expected polygon, got {poly.geom_type}")
    crossings = defaultdict(list)
    exceptional = set()
    for ring in (poly.exterior, *poly.interiors):
        coords = list(ring.coords)
        for (x1, y1), (x2, y2) in zip(coords, coords[1:]):
            row = y1 - z0 - 0.5
            if row.is_integer() and 0 <= row < height:
                exceptional.add(int(row))
            if y2 == y1:
                continue
            start = max(0, math.ceil(min(y1, y2) - z0 - 0.5))
            stop = min(height, math.ceil(max(y1, y2) - z0 - 0.5))
            for j in range(start, stop):
                x = x1 + (z0 + j + 0.5 - y1) * (x2 - x1) / (y2 - y1)
                crossings[j].append(x)
    for j in exceptional:
        crossings.pop(j, None)
        lo = max(0, math.ceil(poly.bounds[0] - x0 - 0.5))
        hi = min(width, math.floor(poly.bounds[2] - x0 - 0.5) + 1)
        if lo < hi:
            mask = contains_xy(poly, np.arange(lo, hi) + x0 + 0.5, z0 + j + 0.5)
            edges = np.flatnonzero(np.diff(mask.astype(np.int8), prepend=0, append=0))
            for a, b in edges.reshape(-1, 2):
                yield j, lo + a, lo + b
    for j, cuts in crossings.items():
        ordered = sorted(cuts)
        if len(ordered) % 2:
            raise ValueError("unpaired scanline intersection")
        for left, right in zip(ordered[::2], ordered[1::2]):
            a = max(0, math.floor(left - x0 - 0.5) + 1)
            b = min(width, math.ceil(right - x0 - 0.5))
            if a < b:
                yield j, a, b


def source_reference(root, *, with_massing=False):
    root = Path(root)
    layers = load_layers(root, names=KINDS)
    origin = origin_of(layers)

    def local(f):
        return project_local(shape(f["geometry"]), origin)

    bounds = local(layers["campuses"][0]).bounds
    x0, z0 = (math.floor(v) - 40 for v in bounds[:2])
    width, height = (math.ceil(v) + 40 - low for v, low in zip(bounds[2:], (x0, z0)))
    extent = (x0, z0, width, height)
    size = (height, width)
    surface = np.zeros(size, np.uint8)

    def paint(g, target, val):
        for j, a, b in spans(g, extent):
            target[j, a:b] = val

    for layer, kind in (("greens", "green"), ("surfaces", "paving"), ("sports", "concrete")):
        for f in layers[layer]:
            if f["geometry"]:
                paint(local(f), surface, SURF.index(kind))
    ways = json.loads((root / "twin/landscape/ground.json").read_text(encoding="utf-8"))["ways"]
    # Deliberately paint independent feature buffers, never the generator's dissolved geometry.
    for kind in ROADS:
        spec = ways.get(kind)
        if not spec:
            continue
        mat = {"asphalt": "asphalt", "granite-grey": "steps",
               "concrete-light": "concrete"}.get(spec["material"], "path")
        for f in layers["ways"]:
            if f["geometry"] and f["properties"]["kind"] == kind:
                paint(buffer(local(f), spec["width_m"] / 2, cap_style="flat"), surface, SURF.index(mat))
    # Independently scan-convert each disjoint selected material face, not the
    # generator's footprint, centre predicate or raster. The source owns the dry
    # partition; exact field/inlay boundaries intentionally share a surface class.
    paving = read_paving(root, layers, lambda geom: project_local(geom, origin),
                         local(layers["campuses"][0]))
    dry_mask = np.zeros(size, dtype=bool)
    for _, face, _ in paving.faces:
        paint(face, dry_mask, True)
    surface[dry_mask & np.isin(surface, [SURF.index("grass"), SURF.index("path")])] = SURF.index("paving")
    # Surface precedence and building heights are separate: water also lowers the bed.
    terrain = [(local(f), f["properties"]) for f in layers["terrain"]]
    datum = next(p["height_m"] for _, p in terrain if p["kind"] == "datum")
    ctrl = [(pt, p) for pt, p in terrain if p["kind"] in ("datum", "grade", "relief")]
    xy = [(pt.x, pt.y) for pt, _ in ctrl]
    elev = [p["height_m"] - datum for _, p in ctrl]
    linear, nearest = LinearNDInterpolator(xy, elev), NearestNDInterpolator(xy, elev)
    # Query only building ground pixels and only once. Overlapping footprints must
    # resolve by absolute roof height; compare all IDs, not just occupied/not occupied.
    flattened = np.full(size, np.nan)
    water_bed = np.full(size, np.inf)
    by_water = {p["water"]: p["water_level_m"] - datum - 2 for _, p in terrain if p.get("water")}
    for f in layers["waters"]:
        poly = local(f)
        paint(poly, surface, SURF.index("water"))
        paint(poly, water_bed, by_water[f["properties"]["id"]])

    forms = defaultdict(list)
    for f in layers["building_forms"]:
        forms[f["properties"]["building"]].append(f)
    identities = [""]
    building, roofs = np.zeros(size, "<u2"), np.full(size, -32768, "<i2")
    if with_massing:
        starts = np.zeros(size, "<i2")
        form_starts = np.zeros(size, "<i2")
        form_roofs = np.full(size, -32768, "<i2")
    for f in sorted(layers["buildings"], key=lambda f: f["properties"]["id"]):
        p = f["properties"]
        bid = p["id"]
        foot = list(spans(local(f), extent))
        if forms[bid]:
            parts = [(list(spans(local(seg), extent)), seg["properties"]["base"] or 0, seg["properties"]["top"])
                     for seg in forms[bid]]
        else:
            parts = [(foot, p.get("min_height_m") or 0, p.get("height_m") or 6)]
        footprint = foot + [span for rows, _, _ in parts for span in rows]
        if not footprint:
            continue
        indices = np.unique(np.concatenate([np.arange(j*width + a, j*width + b)
                                            for j, a, b in footprint]))
        vals = flattened.flat[indices]
        raw = np.isnan(vals)
        if raw.any():
            j, i = np.divmod(indices[raw], width)
            xy = np.column_stack((i + x0 + 0.5, j + z0 + 0.5))
            terrain_z = linear(xy)
            outside = np.isnan(terrain_z)
            if outside.any():
                terrain_z[outside] = nearest(xy[outside])
            vals[raw] = np.minimum(terrain_z, water_bed.flat[indices[raw]])
        base = math.floor(float(vals.min()))
        flattened.flat[indices] = base
        # The footprint above still locates the common construction datum.
        # Independently rasterize only the upper shell for an open gallery;
        # finished components under its clearance live in the landmark mesh.
        if p.get("category") == "连廊":
            grammar = root / "twin/buildings" / (bid.split("/", 1)[-1] + ".json")
            spec = json.loads(grammar.read_bytes()) if grammar.exists() else {}
            if gallery_finish(spec, p):
                parts = [(rows, low, high) for rows, low, high in parts if low > p["min_height_m"]]
                if not parts:
                    raise ValueError(f"{bid}: no authored roof above the open gallery construction")
        k = len(identities)
        identities.append(bid)
        if with_massing:
            # Independent ascending sweep: fuse touching authored intervals
            # from the lowest covered volume; start a new component only at
            # a gap documented by the authored vertical sections.
            form_roofs.flat[indices] = -32768
            for rows, bottom, top in sorted(parts, key=lambda span: round(span[1])):
                lo = base + 1 + round(bottom)
                hi = base + 1 + max(3, round(top), round(bottom) + 1)
                for j, a, b in rows:
                    high = form_roofs[j, a:b]
                    split = high < lo
                    form_starts[j, a:b][split] = lo
                    np.maximum(high, hi, out=high)
            winner = indices[form_roofs.flat[indices] > roofs.flat[indices]]
            building.flat[winner] = k
            roofs.flat[winner] = form_roofs.flat[winner]
            starts.flat[winner] = form_starts.flat[winner]
            continue
        for rows, bottom, top in parts:
            # A positive thin slab still has one solid voxel at its rounded base.
            limit = base + 1 + max(3, round(top), round(bottom) + 1)
            for j, a, b in rows:
                high = roofs[j, a:b]
                win = high < limit
                building[j, a:b][win] = k
                high[win] = limit
    ref = (origin, extent, identities, surface, building)
    return (*ref, starts, roofs) if with_massing else ref


def massing_delta(columns, starts, roofs):
    if columns["base"].dtype != np.dtype("<i2") or columns["top"].dtype != np.dtype("<i2"):
        raise ValueError("world massing requires signed 16 bit base and top")
    return columns["base"] != starts, columns["top"] != roofs


def require_massing(root, path):
    """Fail closed before stamping or packing any generated world."""
    h, columns = read_columns(path, False)
    origin, extent, ids, _, bld, starts, roofs = source_reference(root, with_massing=True)
    if (tuple(h[k] for k in ("x0", "z0", "w", "h")) != extent or
            h["origin_easting_northing"] != list(origin) or h["building_ids"] != ids or
            (columns["building"] != bld).any()):
        raise ValueError("massing grid or building ownership differs from the authored forms")
    bad_base, bad_top = massing_delta(columns, starts, roofs)
    if (bad_base | bad_top).any():
        j, i = np.argwhere(bad_base | bad_top)[0]
        ident = ids[bld[j, i]]
        raise ValueError(f"world massing differs from the covered authored spans: "
                         f"{bad_base.sum()} bases, {bad_top.sum()} tops; first at {ident} "
                         f"({h['x0']+i},{h['z0']+j}) expected [{starts[j,i]},{roofs[j,i]}), "
                         f"got [{columns['base'][j,i]},{columns['top'][j,i]})")


def audit(root, path, output, *, is_pack=True, check_massing=False):
    h, columns = read_columns(path, is_pack)
    if check_massing:
        origin, extent, ids, ref_s, ref_b, starts, roofs = source_reference(root, with_massing=True)
        bad_base, bad_top = massing_delta(columns, starts, roofs)
    else:
        origin, extent, ids, ref_s, ref_b = source_reference(root)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    if tuple(h[k] for k in ("x0", "z0", "w", "h")) != extent or h["origin_easting_northing"] != list(origin):
        raise ValueError("grid extent/origin does not match map/layers")
    if h["surfaces"] != list(SURF):
        raise ValueError("incorrect surface codebook")
    s, b = columns["surf"], columns["building"]
    err_s, err_b = s != ref_s, b != ref_b
    id_match = ids == h["building_ids"]
    # Swapping id-table entries changes world semantics even when binary plane is intact.
    for k, expected in enumerate(ids):
        if k >= len(h["building_ids"]) or h["building_ids"][k] != expected:
            err_b |= b == k
    failures = err_s | err_b
    samples = []
    for j, i in zip(*np.nonzero(failures)):
        samples.append({"x": int(i + extent[0]), "z": int(j + extent[1]),
                        "expected": [int(ref_s[j, i]), int(ref_b[j, i])],
                        "actual": [int(s[j, i]), int(b[j, i])]})
        if len(samples) == 16:
            break
    # The semantic projection ignores canopy/decals deliberately: they are not
    # replacements for the ground or a different building ID.
    palette = np.full((256, 3), (255, 0, 255), dtype=np.uint8)
    palette[:len(COLORS)] = COLORS
    image = palette[s]
    image[b != 0] = (208, 205, 195)
    Image.fromarray(image[::-1]).save(output / "top.png")
    # These single-channel PNGs preserve all codes (building IDs are 16-bit, not RGB bins).
    Image.fromarray(s[::-1]).save(output / "surfaces.png")
    Image.fromarray(b[::-1].astype(np.uint16)).save(output / "buildings.png")
    diff = np.zeros_like(image)
    diff[err_s] = (255, 100, 0)
    diff[err_b] = (0, 160, 255)
    diff[err_s & err_b] = (255, 0, 255)
    Image.fromarray(diff[::-1]).save(output / "diff.png")
    report = dict(passed=id_match and not bool(failures.any()), grid=list(extent), cells=int(b.size),
                  pack_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest() if is_pack else None,
                  buildings=len(ids) - 1, building_ids_match=id_match, building_cells=int((b != 0).sum()),
                  surface_mismatches=int(err_s.sum()), building_mismatches=int(err_b.sum()),
                  examples=samples, surfaces={name:int((s==i).sum()) for i,name in enumerate(SURF)},
                  images=["top.png", "surfaces.png", "buildings.png", "diff.png"])
    if check_massing:
        report.update(massing_base_mismatches=int(bad_base.sum()),
                      massing_top_mismatches=int(bad_top.sum()))
        report["passed"] = report["passed"] and not bool((bad_base | bad_top).any())
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--pack", type=Path)
    group.add_argument("--columns", type=Path, help="directory containing generated campus.json and campus.bin")
    parser.add_argument("--output", type=Path, default=Path("build/world/audit"))
    parser.add_argument("--require-massing", action="store_true", help="also check every authored solid's base/top span")
    args = parser.parse_args(argv)
    report = audit(args.root, args.columns or args.pack or Path("build/world/world.pack"), args.output,
                   is_pack=args.columns is None, check_massing=args.require_massing)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
