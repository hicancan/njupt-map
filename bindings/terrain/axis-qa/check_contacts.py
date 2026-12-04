"""Linearly intersect exact packed projected triangles at immovable public path contacts.
Do not move the route to chase neighbouring supported pavement. Native full-route
replay is a separate requirement; mere centre-line cover is necessary, not sufficient.
"""
from argparse import ArgumentParser
from pathlib import Path
import hashlib,json
import numpy as np
from pyproj import Transformer
from shapely.geometry import LineString,Point,Polygon
from scene_probe import Eager,load_pack
CASES={'first_inlay':([58.96714650068758,-827.0988242483203],0),'old_road_lip':([66.08800479377021,-826.9961925916311],1),'material_contact':([67.49113137410123,-777.9592060336439],3),'leg05_gap':([66.91864758285419,-748.110561220024],5),'leg06_gap':([66.82719086842852,-743.2963160451878],6),'leg22_centre':(None,22),'leg23_centre':(None,23)}
def measure(mesh,p,unit,side):
 p=np.asarray(p)+side*np.array([-unit[1],unit[0]]);line=LineString([p-.4*unit,p+.4*unit]);interval=[]
 for i in mesh.index.query(line,predicate='intersects'):
  if mesh.mats[i]=='water':continue
  cut=line.intersection(Polygon(mesh.tris[i][:,:2]));parts=list(cut.geoms) if cut.geom_type.startswith('Multi') or cut.geom_type=='GeometryCollection' else [cut]
  for piece in parts:
   if piece.geom_type not in ('LineString','LinearRing') or piece.is_empty:continue
   lim=[line.project(Point(q)) for q in [piece.coords[0],piece.coords[-1]]];interval.append(sorted(lim))
 holes=[];right=0.
 for a,b in sorted(interval):
  if a-right>1e-7:holes.append([right-.4,a-.4])
  right=max(right,b)
 if line.length-right>1e-7:holes.append([right-.4,line.length-.4])
 return {'lateral_offset_m':side,'missing_intervals_m':holes,'max_gap_mm':round(max((abs(b-a)*1000 for a,b in holes),default=0),6),'centre_heights':[{'z':round(z,6),'material':k} for z,k in mesh.column(Point(p)) if k!='water']}
def run(pack,route):
 m,blob=load_pack(pack);mesh=Eager(m,blob); tr=Transformer.from_crs(4326,32650,always_xy=True).transform;o=np.array(m['origin_easting_northing'])
 j=json.loads(route.read_bytes())['routes'][0]['path'];coords=[np.array(tr(*v['position']))-o for v in j]
 assert len(j)==36 and np.allclose(coords[0],[56.781,-827.138],atol=.003)
 out={}
 for label,(p,i) in CASES.items():
  if p is None:p=coords[i]
  aim=coords[i+1]-coords[i];unit=aim/np.linalg.norm(aim)
  out[label]={'xy_m':list(p),'frozen_route_leg':i,'direction':unit.tolist(),'strips':[measure(mesh,p,unit,side) for side in (0.,-.216,.216)]}
 return {'pack_sha256':hashlib.sha256((pack/'twin.pack').read_bytes()).hexdigest(),'route_sha256':hashlib.sha256(route.read_bytes()).hexdigest(),'contacts':out}
if __name__=='__main__':
 p=ArgumentParser(description=__doc__);p.add_argument('pack',type=Path);p.add_argument('route',type=Path);a=p.parse_args();print(json.dumps(run(a.pack,a.route),ensure_ascii=False,indent=2))
