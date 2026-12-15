"""Read emitted grass/water against the exact physical layout used by this compiler.

Re-run the map's unchanged planning pipeline through its real entry reservations
and paving exclusions, stopping at the first ground tile. Check both sides of
quantization explicitly; DO NOT call a raw edge intersection exactly zero.
Requires the integrated compiler, road, paving and site revisions of the actual
pack (a pre-road map cannot reproduce road ownership).
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
import shapely
from shapely import union_all
from surface_roles import surface_role
from shapely.geometry import shape


def layouts(site):
    sys.path.insert(0, str(site.resolve()))
    import twinview_compile.compiler as c
    from src.twin.__main__ import main as compile_site
    captured = {}
    class Stop(Exception):
        pass
    def wrapper(tag, fn):
        def inner(*args, **kwargs):
            obj = fn(*args, **kwargs)
            captured[tag] = obj
            return obj
        return inner
    def at_tiles(*args, **kwargs):
        # Any room-entry reservations and mutual exclusions are already in the
        # physical objects *that this tiles call actually owns*.
        assert kwargs["exact_paving"] is captured["paving"]
        assert kwargs["road_footprint"].equals(captured["roads"].footprint)
        raise Stop()
    names = {name:getattr(c,name) for name in ("plan_roads","build_paving","tiles")}
    orig = sys.argv
    with TemporaryDirectory(prefix="axis-layout-") as tmp:
        try:
            c.plan_roads = wrapper("roads",names["plan_roads"])
            c.build_paving = wrapper("paving",names["build_paving"])
            c.tiles = at_tiles
            sys.argv = ["compile-site", "--out", tmp]
            try:
                compile_site()
            except Stop:
                pass
            else:
                raise ValueError("site did not pass through the audited tiler")
        finally:
            sys.argv = orig
            for nm,fn in names.items():
                setattr(c,nm,fn)
    return captured["roads"],captured["paving"]


def run(site,pack):
    roads,paved = layouts(site)
    from src.map.authored import project_local,load_layers,origin_of
    from twinview_compile.pack import load_pack,read_packed_section
    layers = load_layers(site)
    origin = origin_of(layers)
    m,blob = load_pack(pack)
    if np.max(np.abs(np.array(origin)-np.array(m["origin_easting_northing"])))>.001:
        raise ValueError("mismatched source and scene origin")
    full = {layer:union_all([project_local(shape(f["geometry"]),origin) for f in layers[layer]])
            for layer in ("waters","greens")}
    measures = {"grass":[],"water":[]}
    mat_idx = {i:v["id"] for i,v in enumerate(m["materials"]) if v["id"] in measures}
    meshes,vs,ix,ins=read_packed_section(blob,m["eager"])
    max_scale = 0.
    for x,y,z,qx,qy,qz,qw,ref,_,_,flags,_ in ins:
        if surface_role(flags,m) != "visual":  # separate non-rendered ground support
            continue
        if (qx,qy,qz,qw)!=(0,0,0,32767) or ref<m["palette"]["count"]:
            raise ValueError("unhandled transform or palette ground")
        o,n,fi,ni,sc,mat,_=meshes[ref-m["palette"]["count"]]
        if mat not in mat_idx:
            continue
        max_scale=max(sc,max_scale)
        co=vs["p"][o:o+n].astype(float)*sc+[x,y,z]
        tris=co[ix[fi:fi+ni].reshape(-1,3)]
        polygons=shapely.polygons(tris[:,:,:2])
        measures[mat_idx[mat]].append(union_all(polygons[shapely.area(polygons)>1e-8]))
    real={name:union_all(gs) for name,gs in measures.items()}
    band=.05
    if max_scale*2**.5>=band:
        raise ValueError("quantization exceeds the fixed 5 cm test band")
    result={}
    for name,g in (("carriageway",roads.carriageway),("walkway",roads.walkway),("paving",paved.footprint)):
        safe=g.buffer(-band)
        result[name]={"planned_m2":g.area,"safe_planned_m2":safe.area,
                      "raw_ownership_overlap_with_author_green_m2":g.intersection(full["greens"]).area,
                      "raw_ownership_overlap_with_author_water_m2":g.intersection(full["waters"]).area,
                      **{f"safe_{k}_m2":safe.intersection(h).area for k,h in real.items()},
                      **{f"raw_{k}_m2":g.intersection(h).area for k,h in real.items()}}
    return {"scope":"matched road/paving planning versus decoded non-coarse eager grass/water",
            "pack_sha256":hashlib.sha256(blob).hexdigest(),"edge_band_m":band,
            "max_m_per_position_unit":max_scale,"owners":result,
            "no_safe_overlap":all(r["safe_grass_m2"]<.001 and r["safe_water_m2"]<.001 for r in result.values())}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pack",type=Path)
    p.add_argument("--site",type=Path,default=Path(__file__).resolve().parents[2])
    a=p.parse_args()
    out=run(a.site.resolve(),a.pack.resolve())
    print(json.dumps(out,indent=2,allow_nan=False))
    raise SystemExit(0 if out["no_safe_overlap"] else 1)
