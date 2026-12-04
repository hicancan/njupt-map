"""Intersect every transmitted physical face with all authored water interiors.
Only the independently mapped bridge can carry physical pedestrian support above water.
The bridge XY screen tests its source width, not a fit to the rendered face outlines.
"""
from argparse import ArgumentParser
from pathlib import Path
import json,math,hashlib
import numpy as np
from pyproj import Transformer
from shapely.geometry import shape,Polygon
from shapely.ops import transform
from shapely import union_all
from check_ground_strips import footprint
def run(site,pack):
 m=json.loads((pack/'manifest.json').read_bytes());o=m['origin_easting_northing'];tour=Transformer.from_crs(4326,32650,always_xy=True).transform
 def local(x,y):a,b=tour(x,y);return np.array(a)-o[0],np.array(b)-o[1]
 def features(layer):return json.loads((site/'map/layers'/f'{layer}.geojson').read_bytes())['features']
 def geom(f):return transform(local,shape(f['geometry']))
 waters={f['properties']['id']:geom(f) for f in features('waters')};raw_waters=waters.copy();levels={f['properties']['water']:f['properties']['water_level_m']-m['vertical_datum']['origin_m'] for f in features('terrain') if f['properties'].get('kind')=='water-level'}
 bridge=json.loads((site/'twin/landscape/world-context.json').read_bytes())['bridge']; way=geom(next(f for f in features('ways') if f['properties']['id']==bridge['way']))
 width=bridge['deck_m']; halfdiag=(math.sqrt(2)/2)/128; # 1/128 m observed global physical lattice site, applied as a horizontal survey allowance not a vertical one.
 wetdeck=way.buffer(width/2+halfdiag,cap_style='flat',join_style='mitre')
 def audit(waters,inset):
  payload={};bad=0.;unknowns=[];seen=set()
  for name,w in waters.items():
   dry_bridge=name==bridge['water'];badlevels=[]
   for other,q in waters.items():
    if other==name or levels[name]==levels[other]:continue
    g=q.intersection(w)
    if g.area>.01:
     badlevels.append(g)
     if tuple(sorted((other,name))) not in seen:unknowns.append(g);seen.add(tuple(sorted((other,name))))
   disputed=union_all(badlevels);inside=w.difference(disputed).buffer(-inset)
   ids=idx.query(inside,predicate='intersects');faces=[inside.intersection(Polygon(tris[k,:,:2])) for k in ids]
   covered=union_all(faces);outside=covered.difference(wetdeck).area if dry_bridge else covered.area; bad+=outside
   z_ranges=[(float(tris[k,:,2].min()-levels[name]), float(tris[k,:,2].max()-levels[name])) for k,g in zip(ids,faces) if g.area>1e-6]
   payload[name]={'physical_support_inside_known_wet_inset_m2':covered.area,'outside_registered_bridge_m2':outside,'bridge_z_range_of_intersecting_faces_relative_to_water_m': [min(z[0] for z in z_ranges),max(z[1] for z in z_ranges)] if z_ranges else None}
  unknown=union_all(unknowns); core=unknown.buffer(-inset); cross=union_all([core.intersection(Polygon(tris[k,:,:2])) for k in idx.query(core,predicate='intersects')]);raw=union_all([unknown.intersection(Polygon(tris[k,:,:2])) for k in idx.query(unknown,predicate='intersects')])
  report={'pack_sha256':hashlib.sha256((pack/'twin.pack').read_bytes()).hexdigest(),'n_water':len(waters),'different_level_conflicts':len(unknowns),'authoritative_disputed_raw_area_m2':unknown.area,'support_inside_unknown_5cm_inset_m2':cross.area,'support_in_raw_boundary_band_m2':raw.area,'confirmed_wet_support_all_m2':sum(v['physical_support_inside_known_wet_inset_m2'] for v in payload.values()),'support_elsewhere_or_outside_deck_all_m2':bad,'bridge_source':{'way':bridge['way'],'water':bridge['water'],'full_width_m':width,'xy_quantization_half_diagonal_m':halfdiag},'per_water':payload}
  report['gate']=len(waters)==len(levels)==29 and cross.area<1e-6 and bad<1e-6 and payload[bridge['water']]['physical_support_inside_known_wet_inset_m2']>100
  return report
 tris,idx=footprint(pack);bounds=json.loads((site/'map/terrain-grade.json').read_bytes())['lake_relief']
 # Independent reconstruction of the reviewed cartographic contour definition:
 # retain topological holes; sample original vector separately at multiple insets.
 rule={key:geom.simplify(.25 if key in bounds else .36,preserve_topology=True) for key,geom in raw_waters.items()}
 compiled=audit(rule,.05);raw05=audit(raw_waters,.05);raw36=audit(raw_waters,.36)
 return {'pack_sha256':compiled['pack_sha256'],'source_confidence':'Raw survey outline and normalized authoring contour differ. Do not report the compiled gate as raw identity.','compiled_contour_inset_0_05m':compiled,'raw_survey_inset_0_05m':raw05,'raw_survey_inset_0_36m':raw36,'gate':compiled['gate'],'raw_0_05m_identical':raw05['gate']}

if __name__=='__main__':
 p=ArgumentParser(description=__doc__);p.add_argument('site',type=Path);p.add_argument('pack',type=Path);a=p.parse_args();d=run(a.site,a.pack);print(json.dumps(d,indent=2,ensure_ascii=False));raise SystemExit(not d['gate'])
