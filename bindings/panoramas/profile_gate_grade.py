"""Compare the continuous source triangulation and shipped terrain under the zebra.

python -m bindings.panoramas.profile_gate_grade --pack build/world/world.pack
"""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator
from shapely.geometry import shape

from src.map.authored import ROOT, load_layers, origin_of, project_local
from src.world.audit import read_columns


def profile(root=ROOT, pack=None):
    layers = load_layers(root, names=("campuses","places","terrain"))
    origin = origin_of(layers)
    def point(feature):
        return np.asarray(project_local(shape(feature["geometry"]),origin).coords[0])
    terrain = [(point(f),f["properties"]) for f in layers["terrain"]
               if f["properties"]["kind"] in {"datum","relief","grade"}]
    datum, = [p["height_m"] for _,p in terrain if p["kind"]=="datum"]
    xy = np.array([q for q,_ in terrain])
    z = np.array([p["height_m"]-datum for _,p in terrain])
    linear, nearest = LinearNDInterpolator(xy,z), NearestNDInterpolator(xy,z)
    c, = json.loads((Path(root)/"twin/landscape/road-markings.json").read_bytes())["crossings"]
    anchor = point(next(f for f in layers["places"] if f["properties"]["id"]==c["anchor"]))
    first,last = np.asarray(c["ends_m"])+anchor
    delta = last-first; length = np.linalg.norm(delta); tangent = delta/length
    distances = np.arange(0., length, .1)
    # Inspect the precise same cell-centre locations as the shipped one-metre raster.
    cells = np.floor(first+distances[:,None]*tangent).astype(int)
    indices = np.flatnonzero(np.r_[True, np.any(np.diff(cells,axis=0)!=0,axis=1)])
    cells = cells[indices]; distances = distances[indices]; centres = cells+.5
    g = linear(centres); outside = ~np.isfinite(g)
    if outside.any(): g[outside] = nearest(centres[outside])
    rounded = np.rint(g).astype(int)
    idx = np.flatnonzero(np.diff(rounded)!=0)
    def row(i):
        ds = np.linalg.norm(xy-centres[i],axis=1); j=int(np.argmin(ds))
        return dict(station_m=round(float(distances[i]),2), cell_xz=cells[i].tolist(),
                    source_height_m=float(g[i]), rounded_v1=int(rounded[i]),
                    interpolation='nearest' if outside[i] else 'linear',
                    nearest_control=terrain[j][1]['id'], nearest_control_m=round(float(ds[j]),2))
    jumps = [dict(before=row(i),after=row(i+1),
                  delta_continuous_m=float(g[i+1]-g[i]),delta_v1_m=int(rounded[i+1]-rounded[i])) for i in idx]
    result = dict(schema='dry-road-height-profile/1',crossing_anchor=c['anchor'],datum_m=datum,
                 source='authored terrain points, local Delaunay linear; nearest only beyond convex hull',
                 axis_length_m=round(float(length),3),distinct_cells=len(cells),outside_convex_hull=int(sum(outside)),
                 continuous_range_m=[float(min(g)),float(max(g))],
                 max_adjacent_continuous_delta_m=float(np.max(abs(np.diff(g)))),rounding_jumps=jumps)
    if pack is not None:
        header,planes=read_columns(pack,True)
        # Reference formula does not consult pack. This detects other overrides (e.g. inundation).
        jj,ii=cells[:,1]-header['z0'], cells[:,0]-header['x0']
        result.update(pack_v1_ground_mismatches=int(sum(planes['ground'][jj,ii]!=rounded)),
                      pack_water_cells=int(sum(planes['water'][jj,ii]!=-32768)),
                      pack_building_cells=int(sum(planes['building'][jj,ii]!=0)))
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--pack',type=Path)
    print(json.dumps(profile(pack=ap.parse_args().pack),indent=2,ensure_ascii=False))
