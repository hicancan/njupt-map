"""Independent wet-to-dry measurements on actual decoded contour normals.
Deliberate conflicts are NOT treated as dry banks, and no land height is invented.
"""
import argparse,hashlib,json,math
from pathlib import Path
from collections import defaultdict
import numpy as np
from pyproj import Transformer
from shapely import STRtree,union_all,set_precision
from shapely.geometry import Point,Polygon,shape
from shapely.ops import transform
from scene_probe import Eager,load_pack,quantiles
def inspect(root,pack):
 m,blob=load_pack(pack);scene=Eager(m,blob); tr=Transformer.from_crs(4326,32650,always_xy=True).transform; ox,oy=m['origin_easting_northing']
 def loc(x,y):
  e,n=tr(x,y);return np.asarray(e)-ox,np.asarray(n)-oy
 fs=lambda k:json.loads((root/'map/layers'/f'{k}.geojson').read_bytes())['features']
 water={r['properties']['id']:transform(loc,shape(r['geometry'])) for r in fs('waters')}
 heights={r['properties']['water']:r['properties']['water_level_m']-m['vertical_datum']['origin_m']for r in fs('terrain') if r['properties']['kind']=='water-level'}
 levels=np.asarray(sorted(set(heights.values())));wet=defaultdict(list)
 for face,mat in zip(scene.tris,scene.mats):
  if mat=='water':
   z=levels[np.abs(levels-np.mean(face[:,2])).argmin()];wet[z].append(set_precision(Polygon(face[:,:2]),.008))
 unions={z:union_all(polys)for z,polys in wet.items()}; loopids={}; loops={}
 for z,wet1 in unions.items():
  rings=[ln for p in getattr(wet1,'geoms',[wet1]) if p.geom_type=='Polygon' for ln in [p.exterior,*p.interiors]];loops[z]=rings;loopids[z]=STRtree(rings)
 rows={}
 for key,body in water.items():
  z=heights[key];others=union_all([b for k,b in water.items() if k!=key and heights[k]!=z]); usable=body.difference(others)
  recorded=[];miss=[];errors=[];n=skipped=0; without_wet=0
  for poly in getattr(usable,'geoms',[usable]):
   if poly.geom_type!='Polygon':continue
   for ring in [poly.exterior,*poly.interiors]:
    for t in np.linspace(0,ring.length,num=max(6,math.ceil(ring.length/11)),endpoint=False):
     source=ring.interpolate(t)
     if others.distance(source)<1.2:skipped+=1;continue
     n+=1; lid=loopids[z].nearest(source);rr=loops[z][lid]
     if rr.distance(source)>1.2:without_wet+=1;continue
     along=rr.project(source);q=rr.interpolate(along);a=rr.interpolate((along-.12)%rr.length);b=rr.interpolate((along+.12)%rr.length);d=np.asarray([b.x-a.x,b.y-a.y]);ln=np.linalg.norm(d)
     if ln<1e-7:without_wet+=1;continue
     normal=np.array([-d[1],d[0]])/ln; found=False
     for step in [.030,.060,.120,.250,.500]:
      for sign in (-1,1):
       u=Point(q.x+sign*step*normal[0],q.y+sign*step*normal[1]);inn=Point(q.x-sign*step*normal[0],q.y-sign*step*normal[1])
       if not unions[z].covers(inn) or unions[z].covers(u):continue
       hits=scene.column(u);dry=[zz for zz,k in hits if k!='water']
       if dry and all(k!='water' for zz,k in hits):
        zz=max(dry); errors.append(zz-z);recorded.append(step);found=True;break
      if found:break
     if not found:miss.append([round(q.x,3),round(q.y,3)])
  rows[key]={'expected_local_z_m':z,'tested_stations':n,'skipped_close_to_other_datum':skipped,'no_near_emitted_wet_boundary':without_wet,'paired_wet_dry':len(errors),'no_visible_dry_within_0_5m':miss,'distance_to_first_dry_probe_m':quantiles(recorded),'outside_dry_minus_constant_wet_m':quantiles(errors)}
 return {'pack_sha256':hashlib.sha256((pack/'twin.pack').read_bytes()).hexdigest(),'sample_every_m':11,'rows':rows,'note':'Uses a 0.008 m working grid to find the dominant shoreline tangent; actual dry/wet heights then come from unrounded transmitted triangles. Exterior bank offsets may be nonzero when authored.'}
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('pack',type=Path);a=p.parse_args();print(json.dumps(inspect(a.root,a.pack),ensure_ascii=False,indent=2))
