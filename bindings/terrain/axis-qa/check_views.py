"""Independent terrain-only radial sightlines using original GLO-30 public DSM samples.
A discrete three-observer/every-two-degrees countercheck of the full GDAL viewshed,
not a guarantee of every possible campus camera, physical visibility, or GPU FPS.
"""
from pathlib import Path
from argparse import ArgumentParser
from collections import Counter
import hashlib,json,math
import numpy as np
from pyproj import Transformer
from shapely.geometry import Point
from PIL import Image
from scene_probe import Eager,load_pack,quantiles
class Mosaic:
 def __init__(self,tiles):
  self.files=[];self.sha={}
  for f in sorted(tiles):
   im=Image.open(f); dx,dy,_=im.tag_v2[33550]; _,_,_,lo,la,_=im.tag_v2[33922]
   assert im.size==(3600,3600) and abs(dx-1/3600)<1e-12 and abs(dy-dx)<1e-12 and (1025,0,1,2) in list(zip(*[iter(im.tag_v2[34735][4:])]*4))
   self.files.append((round(lo*3600),round(la*3600),np.asarray(im)));self.sha[f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
 def heights(self,lon,lat):
  X=np.asarray(lon)*3600;Y=np.asarray(lat)*3600
  i=np.floor(X).astype(int);j=np.floor(Y).astype(int);u=X-i;v=Y-j
  out=np.zeros(X.shape)
  for dx,dy,w in [(0,0,(1-u)*(1-v)),(0,1,(1-u)*v),(1,0,u*(1-v)),(1,1,u*v)]:
   xx=i+dx;yy=j+dy;found=np.zeros(out.shape,bool)
   for x0,y0,h in self.files:
    ins=(xx>=x0)&(xx<x0+3600)&(yy<=y0)&(yy>y0-3600)
    if np.any(ins):
     out[ins]+=w[ins]*h[y0-yy[ins],xx[ins]-x0];found|=ins
   assert found.all(),'DSM tile missing for rays'
  return out

def run(pack,route,raw):
 m,data=load_pack(pack);mesh=Eager(m,data);mos=Mosaic(raw);tr=Transformer.from_crs(4326,32650,always_xy=True).transform;inv=Transformer.from_crs(32650,4326,always_xy=True).transform;offset=np.asarray(m['origin_easting_northing'])
 guide=json.loads(route.read_bytes())['routes'][0]['path']; row={};limits=13137.711;dist=np.arange(32.,limits,32.)[None,:];az=np.deg2rad(np.arange(0.,360.,2))[:,None]
 for tag,index in [('gate',0),('avenue',12),('library',35)]:
  lon,lat=guide[index]['position'];obs=np.asarray(tr(lon,lat))-offset
  physical=[z+m['vertical_datum']['origin_m'] for z,mat in mesh.column(Point(*obs)) if mat!='water']
  if not physical: raise ValueError('missing camera support for '+tag)
  z=max(max(physical),mos.heights(np.asarray([lon]),np.asarray([lat]))[0])+1.60
  x=obs[0]+dist*np.sin(az);y=obs[1]+dist*np.cos(az);lo,la=inv(x+offset[0],y+offset[1]);height=mos.heights(lo,la);angles=(height-z)/dist
  prev=np.concatenate([np.full((len(az),1),-np.inf),np.maximum.accumulate(angles,axis=1)[:,:-1]],axis=1);visible=angles>prev+1e-8
  vv=np.argwhere(visible&(dist>=64));missing=[]; wateronly=0
  for ia,ir in vv:
   xy=Point(float(x[ia,ir]),float(y[ia,ir]));hits=mesh.column(xy)
   if not hits:missing.append([round(xy.x,3),round(xy.y,3),int(ia*2),round(float(dist[0,ir]),3)])
   elif all(k=='water' for v,k in hits):wateronly+=1
  row[tag]={'route_index':index,'eye_height_convention':'EPSG:3855 orthometric; larger of emitted surface or DSM plus 1.6 m for conservative radial sample','eye_egm2008_m':round(float(z),3),'visible_samples':len(vv),'no_eager_face':len(missing),'water_only_samples':wateronly,'visible_uncovered_samples':missing,'max_visible_range_m':float(np.max(np.broadcast_to(dist,visible.shape)[visible]))}
 sizes={};ranges={'0-1km':(0,1000),'1-2km':(1000,2000),'2-5km':(2000,5000),'over5km':(5000,1e20)}
 for band,(d0,d1) in ranges.items():
  values=[];areas=[]
  for t,mat in zip(mesh.tris,mesh.mats):
   if mat not in ('grass','earth','terrain'):continue
   loc=t[:,:2];ctr=loc.mean(axis=0);d=np.linalg.norm(ctr)
   if not d0<=d<d1:continue
   a=np.linalg.det(np.array([loc[1]-loc[0],loc[2]-loc[0]]))*.5
   if abs(a)<1e-8:continue
   values.append(float(np.linalg.norm(loc-np.roll(loc,1,axis=0),axis=1).max()));areas.append(abs(a))
  if values:
   ids=np.argsort(values);cdf=np.cumsum(np.array(areas)[ids]);vals=np.array(values)[ids]
   sizes[band]={'faces':len(vals),'area_weighted_max_edge_p50_m':round(float(vals[np.searchsorted(cdf,.50*cdf[-1])]),3),'area_weighted_max_edge_p95_m':round(float(vals[np.searchsorted(cdf,.95*cdf[-1])]),3)}
 return {'pack_sha256':hashlib.sha256((pack/'twin.pack').read_bytes()).hexdigest(),'dsm_inputs':mos.sha,'spacing_m':32,'azimuth_deg':2,'corner_reach_m':limits,'samples':row,'lod_measured':sizes}
if __name__=='__main__':
 p=ArgumentParser(description=__doc__);p.add_argument('pack',type=Path);p.add_argument('route',type=Path);p.add_argument('tiles',nargs='+',type=Path);a=p.parse_args();print(json.dumps(run(a.pack,a.route,a.tiles),ensure_ascii=False,indent=2))
