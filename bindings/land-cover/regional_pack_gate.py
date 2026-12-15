"""Check actual regional water/land triangles, not the declared grid footprint.

Uses projected physical source contours as the expected shape; calculates
separate diagnostics against bank level in the real encoded mesh. A different
LOD delivery scheme must be decoded explicitly before reusing this eager test.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from math import ceil, hypot
from pathlib import Path
import sys

import numpy as np
import shapely
from shapely import STRtree, get_parts, union_all
from shapely.geometry import Point, Polygon, shape
from shapely.geometry.polygon import orient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.map.authored import project_local, load_layers, origin_of
from src.twin.pack import load_pack, read_packed_section
from surface_roles import is_authoritative, surface_role
from twinview_compile.regional_water import Body, partition, water_contour

# Up to 16 mm/encoded position unit in the candidate's 1024 m terrain tiles.
# The interior test ignores a 5 cm strip at boundaries; original footprint
# coverage and per-old-face comparison separately guard against missing holes.
BAND = .05
SHORE_OUT = .20
SHORE_SPACING = 12.


def polygon_parts(g):
    if g.geom_type == "Polygon":
        yield g
    elif g.geom_type in ("MultiPolygon", "GeometryCollection"):
        for part in get_parts(g):
            yield from polygon_parts(part)


def physical_refs():
    layers = load_layers(ROOT)
    origin = origin_of(layers)
    retaining = json.loads((ROOT / "map/terrain-grade.json").read_bytes())["lake_relief"]
    controls = [f["properties"] for f in json.loads((ROOT / "map/layers/terrain.geojson").read_bytes())["features"]]
    datum, = [p["height_m"] for p in controls if p["kind"] == "datum"]
    by_id = {p["water"]: p for p in controls if p["kind"] == "water-level"}
    bodies, crest, original = [], {}, {}
    for f in layers["waters"]:
        key = f["properties"]["id"]
        original[key] = project_local(shape(f["geometry"]), origin)
        geo = water_contour(original[key], retaining=key in retaining)
        row = by_id[key]
        z = row["water_level_m"] - datum
        bodies.append(Body(key, geo, z))
        crest[key] = z + row.get("bank_height_m", 0.)
    return bodies, crest, original


def decode(pack, *, physical=False):
    m, b = load_pack(pack)
    declared = is_authoritative(m)
    if physical and not declared:
        raise ValueError("no authoritative heightfield-walk/1 ground in this pack")
    meshes, vertices, ix, instances = read_packed_section(b, m["eager"])
    tris, masks, mats = [], [], []
    max_scale = 0.
    for x, y, z, qx, qy, qz, qw, ref, _, _, flags, _ in instances:
        if surface_role(flags,m) != ("physical" if physical else "visual"):
            continue
        if (qx, qy, qz, qw) != (0, 0, 0, 32767) or ref < m["palette"]["count"]:
            raise ValueError("this test needs a transform decoder for a new eager terrain format")
        start, n, fi, ni, scale, mi, _ = meshes[ref-m["palette"]["count"]]
        max_scale = max(max_scale, scale)
        xyz = vertices["p"][start:start+n].astype(float) * scale + [x,y,z]
        block = xyz[ix[fi:fi+ni].reshape(-1,3)]
        all_polys = shapely.polygons(block[:,:,:2])
        sel = shapely.area(all_polys) > 1e-8  # exclude true vertical faces, not steep hillsides
        tris.extend(block[sel])
        masks.extend(all_polys[sel])
        mats.extend([m["materials"][mi]["id"]] * int(sel.sum()))
    if max_scale * 2**.5 >= BAND:
        raise ValueError(f"inconclusive quantization band: {max_scale} m / encoded unit")
    return tris, masks, mats, hashlib.sha256(b).hexdigest(), max_scale


def bank_samples(body, wet):
    # Rings are oriented to keep polygon interior to the left, so the
    # right-hand normal points to dry land or into the middle of an island.
    for part in polygon_parts(body.polygon):
        p = orient(part, sign=1)
        for ring in (p.exterior, *p.interiors):
            for a,b in zip(ring.coords, list(ring.coords)[1:]):
                dx,dy = b[0]-a[0],b[1]-a[1]
                length = hypot(dx,dy)
                if length < .001:
                    continue
                n = max(1, ceil(length / SHORE_SPACING))
                for i in range(n):
                    t = (i+.5)/n
                    q = Point(a[0]+t*dx+dy*SHORE_OUT/length, a[1]+t*dy-dx*SHORE_OUT/length)
                    if not wet.covers(q):
                        yield q


def height(t, p):
    a, u, v = t[0], t[1]-t[0], t[2]-t[0]
    x,y = p.x-a[0],p.y-a[1]
    det = u[0]*v[1]-v[0]*u[1]
    if abs(det) < 1e-8:
        return None
    l,r = (x*v[1]-v[0]*y)/det, (u[0]*y-x*u[1])/det
    if min(l,r,1-l-r) < -1e-7:
        return None
    return float(a[2]+l*u[2]+r*v[2])


def signature(t):
    # Identical world triangles up to a micron; order of storage is immaterial.
    return tuple(sorted(tuple(p) for p in np.round(t,6).tolist()))


def near_water_delta(old_scene, new_scene, bodies):
    """Compare wet outline and physical elevation independently of facet identities.

    Assign every non-zero water face clipped to the *same old campus+250m*
    area to its nearest mapped wet footprint. No snap, geometry reconstruction
    or tolerance operation is used when calculating the actual overlap areas.
    This is meaningful even when the dry mesh adopts a new int16 encoding.
    """
    layers=load_layers(ROOT)
    origin=origin_of(layers)
    clip=project_local(shape(layers["campuses"][0]["geometry"]),origin).buffer(250)
    keys, refs = [], []
    for b in bodies:
        g=b.polygon.intersection(clip)
        if g.area>1e-6:
            keys.append(b.key); refs.append(g)
    index=STRtree(refs)
    packed=[]
    for ts,gs,ms in (old_scene,new_scene):
        cut=defaultdict(list); zs=defaultdict(list)
        for tri,g,mat in zip(ts,gs,ms):
            if mat!="water" or not g.intersects(clip):
                continue
            for piece in polygon_parts(g.intersection(clip)):
                if piece.area<=1e-7:continue
                key=keys[int(index.nearest(piece.representative_point()))]
                cut[key].append(piece)
                zs[key].extend(float(z) for z in tri[:,2])
        packed.append(({k:union_all(v) for k,v in cut.items()},zs))
    out={}
    for key in keys:
        a,b=[groups.get(key, Polygon()) for groups,zs in packed]
        if a.is_empty or b.is_empty:
            out[key]={"covered_in_both":False}
            continue
        r0,r1=[(min(zs[key]),max(zs[key])) for groups,zs in packed]
        out[key]={"covered_in_both":True,
                  "iou":round(a.intersection(b).area/a.union(b).area,8),
                  "symmetric_difference_m2":round(a.symmetric_difference(b).area,7),
                  "xy_hausdorff_m":round(a.hausdorff_distance(b),7),
                  "z_envelope_delta_m":round(max(abs(x-y) for x,y in zip(r0,r1)),7),
                  "within_quantization_band":bool(a.difference(b.buffer(BAND)).area<1e-6
                      and b.difference(a.buffer(BAND)).area<1e-6)}
    return out


def stats(s):
    if not s:
        return {"n": 0}
    return dict(n=len(s), **{k:round(float(v),5) for k,v in zip(
        ("min", "median", "p95", "max"), np.percentile(s,[0,50,95,100]))})


def main(pack, old):
    bodies, crest, original = physical_refs()
    mask = partition(bodies)
    raw = partition([Body(b.key, original[b.key], b.level_m) for b in bodies])
    triangles, geoms, mats, sha, max_scale = decode(pack)
    water_idx = [i for i,m in enumerate(mats) if m == "water"]
    dry_idx = [i for i,m in enumerate(mats) if m != "water"]
    dry = [geoms[i] for i in dry_idx]
    dry_tree = STRtree(dry)
    by_level, packed_signatures = defaultdict(list), Counter()
    all_zerr = []
    for i in water_idx:
        t = triangles[i]
        z = min(mask.by_level, key=lambda z: max(abs(t[:,2]-z)))
        err = float(max(abs(t[:,2]-z)))
        if err > .02:
            raise ValueError(f"unmatched packed water elevation: error {err}, XYZ {t}")
        by_level[z].append(geoms[i])
        all_zerr.append(err)
        packed_signatures[signature(t)] += 1
    merged = {z:union_all(gs) for z,gs in by_level.items()}
    water_union = union_all(list(merged.values()))
    if old:
        ts,old_geoms,ms,oldhash,_ = decode(old)
        old_sigs = Counter(signature(t) for t, mat in zip(ts,ms) if mat == "water")
        near = {"baseline_pack":oldhash, "old_triangles":sum(old_sigs.values()),
                "unchanged_triangles":sum((old_sigs & packed_signatures).values()),
                "same_facet_identity":old_sigs <= packed_signatures,
                "near_water_surface_delta":near_water_delta((ts,old_geoms,ms),(triangles,geoms,mats),bodies)}
        near["same_physical_water_within_quantization"] = all(v.get("covered_in_both") and
            v["within_quantization_band"] and v["z_envelope_delta_m"]<.02 and v["iou"]>=.99
            for v in near["near_water_surface_delta"].values())
    else:
        near = None
    def dry_overlap(zone):
        if zone.is_empty:
            return 0.
        hits = dry_tree.query(zone,predicate="intersects")
        return union_all([dry[i].intersection(zone) for i in hits]).area

    uncertain_core = mask.uncertain.buffer(-BAND)
    wet_core = mask.wet.buffer(-BAND)
    pos = {}
    for body in bodies:
        expected = body.polygon.difference(mask.uncertain)
        actual = merged.get(body.level_m, Polygon())
        covered = actual.intersection(expected).area
        # Avoid other eligible same-level bodies changing a per-body IoU. The
        # level-wide area difference and duplicate tests below also catch extras.
        other = body.polygon.difference(expected).area
        raw_known = original[body.key].difference(raw.uncertain)
        errors = []
        worst = None
        missing = total = 0
        for q in bank_samples(body,mask.wet):
            total+=1
            hit = dry_tree.query(q,predicate="intersects")
            elevations = [(h,mats[dry_idx[i]]) for i in hit
                          if (h:=height(triangles[dry_idx[i]],q)) is not None]
            if not elevations:
                missing+=1
                continue
            # Match the actual visible dry support (including authored pavement).
            # Retaining crest is evaluated at +0.2m landward, not on the water face.
            h,mat = max(elevations)
            err = h-crest[body.key]
            errors.append(err)
            if worst is None or abs(err) > abs(worst["signed_m"]):
                worst={"signed_m":err,"xy":[round(q.x,3),round(q.y,3)],"material":mat}
        pos[body.key] = {"local_level_m":body.level_m,"known_area_m2":round(expected.area,4),
             "cross_level_excluded_m2":round(other,4), "covered_by_correct_level":round(covered/expected.area,7) if expected.area else None,
             "source_known_covered_by_correct_level":round(actual.intersection(raw_known).area/raw_known.area,7) if raw_known.area else None,
             "original_vs_physical_contour_iou":round(original[body.key].intersection(body.polygon).area /
                 original[body.key].union(body.polygon).area,7),
             "exposed_bank_samples":total,"no_land_face":missing,"signed_bank_minus_crest_m":stats(errors),
             "worst_bank":{"signed_m":round(worst["signed_m"],5),"xy":worst["xy"],"material":worst["material"]} if worst else None}
    totals={}
    for z,g in mask.by_level.items():
        h=merged.get(z,Polygon())
        totals[str(z)]={"expected_m2":round(g.area,4),"packed_m2":round(h.area,4),
                        "intersection_over_union":round(h.intersection(g).area/h.union(g).area,7) if h.union(g).area else 1}
    dup_area=max(0.,sum(geoms[i].area for i in water_idx)-water_union.area)
    interiors = [g.buffer(-BAND) for g in merged.values()]
    cross = sum(a.intersection(b).area for i,a in enumerate(interiors) for b in interiors[i+1:])
    core_dry, unknown_dry, unknown_wet = dry_overlap(wet_core), dry_overlap(uncertain_core), uncertain_core.intersection(water_union).area
    mask_pass = (min(r["covered_by_correct_level"] for r in pos.values() if r["known_area_m2"]) >= .99
                 and max(core_dry,unknown_dry,unknown_wet,cross) < .001
                 and (near is None or near["same_physical_water_within_quantization"]))
    return {"scope":"decoded non-coarse visible eager water/land triangles in twin.pack, excluding flag-4 walk support; not a native walking test", "pack_sha256":sha,
            "bodies":pos,"at_levels":totals,"unchanged_near":near,"quant_max_m_per_unit":round(max_scale,9),
            "water_triangles":len(water_idx),"maximum_water_z_error_m":round(max(all_zerr,default=0),7),
            "duplicate_xy_wet_m2_including_quantization":round(dup_area,5),
            "mask_pass_not_shore_pass":bool(mask_pass),"cross_level_safe_overlap_m2":round(cross,5),
            "uncertain_physical_m2":round(mask.uncertain.area,5),"uncertain_safe_dry_m2":round(unknown_dry,5),
            "uncertain_safe_wet_m2":round(unknown_wet,5),
            "all_wet_safe_dry_m2":round(core_dry,5),"shore_spacing_max_m":SHORE_SPACING,
            "shore_probe_landward_offset_m":SHORE_OUT,"safe_inset_m":BAND}


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pack",type=Path)
    p.add_argument("--near-baseline",type=Path)
    args=p.parse_args()
    print(json.dumps(main(args.pack,args.near_baseline),ensure_ascii=False,indent=2,allow_nan=False))
