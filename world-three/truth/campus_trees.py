"""Additional Xianlin vegetation, indexed by the same 128 m grid as terrain.

The startup context owns all of its existing plants. Only new tree instances
are streamed. Rows are [east, north, up, height_m, crown_diameter_m, species_i]
in global metres; the last value indexes the tile-local species array from 0.
Only the tile key and manifest bounds use Three's south-positive Z.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import floor

import numpy as np
import shapely as sh

from campus_land import INNER, campus_bounds
from context import trees


def _seats(data, points):
    """Use only actual ground faces, excluding e.g. stair treads appended to a group."""
    if not points:
        return
    xyz = np.asarray(data["positions_enu"], dtype=float).reshape(-1, 3)
    parts, dry = [], []
    for group in data["groups"]:
        indices = np.asarray(group["indices"], dtype=int).reshape(-1, 3)
        count = group["ground_triangles"]
        if not 0 <= count <= len(indices):
            raise ValueError("bad ground triangle count")
        parts.append(xyz[indices[:count]])
        dry.extend([group["support"] is True and group["id"] == "grass"] * count)
    faces = np.concatenate(parts)
    index = sh.STRtree(sh.polygons(faces[:, :, :2]))
    for e, n in points:
        hits = index.query(sh.Point(e, n), predicate="intersects")
        if not len(hits) or not all(dry[k] for k in hits):
            raise ValueError(f"tree lacks unambiguous grass support at {e}/{n}")
        a, b, c = faces[hits].transpose(1, 0, 2)
        normal = np.cross(b-a, c-a)
        if (normal[:, 2] <= 0).any():
            raise ValueError("invalid ground winding")
        z = a[:, 2] - (normal[:, :2] * ([e, n]-a[:, :2])).sum(axis=1) / normal[:, 2]
        if not np.isfinite(z).all() or np.ptp(z) > 1e-6:
            raise ValueError("conflicting TIN supports at tree anchor")
        yield round(float(z.min()), 6)


def _obstructions(scene, additions, forms):
    """A grass raster cell can still intersect a surveyed overhanging form."""
    points = list(additions)
    trunks = sh.STRtree([sh.Point(p) for p in points])
    blocked = defaultdict(list)
    for f in forms:
        p = f["properties"]
        shape = scene.polygon(f if f["geometry"] else scene.lookup("buildings", p["building"]))
        hits = trunks.query(shape, predicate="intersects")
        if not len(hits):
            continue
        seat = scene.seat(p["building"])
        for k in hits:
            xy = points[k]
            up, height, _, _ = additions[xy]
            if up < seat+p["top"] and up+height > seat+p["base"]:
                blocked[xy].append(p["id"])
    return [dict(position_en=list(pt), intersecting_forms=sorted(ids))
            for pt, ids in sorted(blocked.items())]


def tree_tiles(scene, starter, terrain_iter, *, forms=None, size=128):
    """Produce {(col,row): context} + a build-only audit. Never mutate input tiles."""
    west, north_z, east, south_z = campus_bounds(scene, size)
    box = sh.box(west, -south_z, east, -north_z)
    hedge_points = set()

    def track_hedges(pt, props):
        if props.get("clipped_hedge"):
            hedge_points.add((round(pt.x, 6), round(pt.y, 6)))
        return True

    # Resolve species, unquantized centres and sizes by the existing anchor join.
    # Deliberately ignore the old column elevation: seats come from shipped faces.
    rows, attribution = trees(scene, box, lambda e, n: None, accepts=track_hedges)
    if len(rows) != len(scene.vegetation["anchors"]):
        raise ValueError("campus extent omits accepted vegetation")

    def key(xy):
        return floor(xy[0]/size), floor(-xy[1]/size)

    def inner(cell):
        c, r = cell
        return INNER[0] <= c*size < INNER[2] and -INNER[3] <= r*size < -INNER[1]

    existing = {tuple(rec["position_enu"][:2]): rec for rec in starter["trees"]}
    if len(existing) != len(starter["trees"]) or not hedge_points <= existing.keys():
        raise ValueError("starter plant duplication or unhandled new hedge")
    seen, inside, outer = set(), [], defaultdict(list)
    for rec in rows:
        xy = tuple(rec["position_enu"][:2])
        if xy in seen:
            raise ValueError("ambiguous anchor")
        seen.add(xy)
        if xy in existing:
            if any(existing[xy][k] != rec[k] for k in ("species", "height_m", "crown_m", "source_id", "rule")):
                raise ValueError("starter tree disagrees with source")
            continue
        cell = key(xy)
        (inside if inner(cell) else outer[cell]).append(rec)

    additions = {}

    def resolve(data, records):
        points = [tuple(rec["position_enu"][:2]) for rec in records]
        for rec, xy, up in zip(records, points, _seats(data, points), strict=True):
            if xy in existing:
                if abs(up-existing[xy]["position_enu"][2]) > 1e-6:
                    raise ValueError("starter root not seated on emitted TIN")
            else:
                additions[xy] = (up, rec["height_m"], rec["crown_m"], rec["species"])

    resolve(starter, [*existing.values(), *inside])
    loaded = set()
    for col, row, data in terrain_iter:
        cell = col, row
        if cell in loaded or inner(cell):
            raise ValueError("duplicate terrain ownership")
        loaded.add(cell)
        if cell in outer:
            resolve(data, outer.pop(cell))
    if outer:
        raise ValueError(f"unmatched plant tiles {sorted(outer)}")

    held = _obstructions(scene, additions, scene.layers["building_forms"] if forms is None else forms)
    for item in held:
        del additions[tuple(item["position_en"])]

    groups = defaultdict(list)
    for (e, n), (up, height, crown, species) in additions.items():
        groups[key((e, n))].append((species, e, n, up, height, crown))
    payloads = {}
    for cell, entries in sorted(groups.items()):
        species = sorted({entry[0] for entry in entries})
        rows = [[e, n, up, height, crown, species.index(name)]
                for name, e, n, up, height, crown in sorted(entries)]
        payloads[cell] = dict(schema="world-three-context/v1", positions_enu=[], groups=[],
                              tree_instances=dict(species=species, rows=rows))
    report = dict(pinned_anchors=len(seen), starter_instances=len(existing),
                  starter_hedge_cells=len(hedge_points), matched_starter=len(seen & existing.keys()),
                  starter_only=len(existing.keys()-seen), streamed_instances=len(additions),
                  streamed_inside_starter=sum(len(v) for k, v in groups.items() if inner(k)),
                  streamed_species=dict(sorted(Counter(t[3] for t in additions.values()).items())),
                  tree_tiles=len(payloads), grass_supported=len(existing)+len(additions),
                  water_supported=0, held=held, attribution=attribution)
    return payloads, report


def tree_chunks(scene, starter, ground_refs, out, write, *, forms=None, size=128):
    """Build after writing terrain, supplying the same forms as campus_chunks."""
    def cell_bounds(c, r):
        return [c*size, r*size, (c+1)*size, (r+1)*size]

    def surfaces():
        for ref in ground_refs:
            x, y, _, _ = ref["bounds"]
            c, r = int(x//size), int(y//size)
            if (ref["kind"] != "terrain" or ref["bounds"] != cell_bounds(c, r)
                    or ref["file"] != f"terrain/{c}_{r}.json"):
                raise ValueError("terrain id does not agree with grid")
            source = (out / ref["file"]).read_bytes()
            if len(source) != ref["bytes"] or sha256(source).hexdigest() != ref["sha256"]:
                raise ValueError("terrain changed before vegetation was seated")
            yield c, r, json.loads(source)

    payloads, report = tree_tiles(scene, starter, surfaces(), forms=forms, size=size)
    refs = [{**write(out, f"trees/{col}_{row}.json", data),
             "bounds": cell_bounds(col, row), "kind": "trees"}
            for (col, row), data in payloads.items()]
    report["streamed_bytes"] = sum(r["bytes"] for r in refs)
    return refs, report
