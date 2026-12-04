"""Reconstruct all distinct water levels from real binary triangles, compare with 29
source controls. Explicitly split conflicted observations from ordinary interiors.
"""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
import hashlib,json
import numpy as np
from shapely import STRtree,union_all
from shapely.geometry import Polygon,shape
from shapely.ops import transform
from pyproj import Transformer
from scene_probe import Eager,load_pack
def main(root,pack):
 m,b=load_pack(pack);s=Eager(m,b);transformer=Transformer.from_crs(4326,32650,always_xy=True);o=m['origin_easting_northing']
 def project(x,y):
  xx,yy=transformer.transform(x,y);return np.asarray(xx)-o[0],np.asarray(yy)-o[1]
 get=lambda key:json.loads((root/'map/layers'/f'{key}.geojson').read_bytes())['features']
 h={f['properties']['water']:f['properties']['water_level_m']-m['vertical_datum']['origin_m'] for f in get('terrain') if f['properties']['kind']=='water-level'}
 refs={f['properties']['id']:transform(project,shape(f['geometry'])) for f in get('waters')};assert set(refs)==set(h)
 per_z=defaultdict(list);rangez=[];flat_error=0.;lookup=np.asarray(sorted(set(h.values())))
 for t,mat in zip(s.tris,s.mats):
  if mat!='water':continue
  z=float(t[0,2]);nearest=float(lookup[np.abs(lookup-z).argmin()]);delta=float(np.abs(t[:,2]-nearest).max());flat_error=max(flat_error,delta)
  if delta>.02:rangez.append((nearest,delta))
  per_z[nearest].append(Polygon(t[:,:2]))
 actual={z:union_all(items) for z,items in per_z.items()};dry=[Polygon(t[:,:2]) for t,mat in zip(s.tris,s.mats) if mat!='water'];di=STRtree(dry)
 results={};conflicts={};share=0
 for id,p in refs.items():
  conflict=union_all([q for v,q in refs.items() if id!=v and h[v]!=h[id]]).intersection(p)
  if conflict.area>.001: conflicts[id]=conflict.area
  usable=p.difference(conflict);inside=usable.buffer(-.30);match=actual.get(h[id],Polygon());
  wrong=union_all([poly for z,poly in actual.items() if z!=h[id]]);ii=di.query(inside,predicate='intersects')
  results[id]={'expected_local_m':h[id],'source_area_m2':p.area,'ambiguous_source_m2':conflict.area,'unambiguous_area_m2':usable.area,'covered_at_right_level_ratio':match.intersection(usable).area/usable.area,'wet_inset_0_3m_at_wrong_level_m2':wrong.intersection(inside).area,'dry_inside_wet_inset_0_3m_m2':union_all([dry[i] for i in ii]).intersection(inside).area,'any_wet_in_ambiguous_inset_0_3m_m2':union_all(list(actual.values())).intersection(conflict.buffer(-.30)).area}
 overlap=sum(a.intersection(b).area for z,a in actual.items() for zz,b in actual.items() if z<zz)
 return {'sha256':hashlib.sha256((pack/'twin.pack').read_bytes()).hexdigest(),'control_count':len(h),'distinct_levels_m':sorted(actual),'max_emitted_abs_z_error_m':flat_error,'faces_bad_level_or_not_planar':len(rangez),'different_water_heights_overlap_m2':overlap,'sources_with_conflicting_height':conflicts,'waters':results,'note':'Source geometry has established contour simplification; 0.30 m inset controls numerical fringe only, not a water survey. Dry crossing may represent a real bridge: inspect any reported interior overlap.'}
if __name__=='__main__':
 p=ArgumentParser(description=__doc__);p.add_argument('map',type=Path);p.add_argument('pack',type=Path);a=p.parse_args();print(json.dumps(main(a.map,a.pack),ensure_ascii=False,indent=2))
