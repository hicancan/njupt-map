"""Fixed south-gate water/003 wet/retaining/dry contact, projected in millimetres.
Includes steep faces: inability to stand is not automatically an optical hole.
"""
from argparse import ArgumentParser
from pathlib import Path
import hashlib,json
import numpy as np
from shapely.geometry import Point,LineString,Polygon
from twinview_compile.pack import load_pack,read_packed_section,COARSE
P=np.array([65.44692605789453,-802.029289769724]); U=np.array([.9997458040544958,.022546114419779606]);A=P-.08*U;B=P+.08*U
def run(path):
 m,b=load_pack(path);ms,vertices,indices,inst=read_packed_section(b,m['eager']);L=LineString([A,B]);rows=[]
 for x,y,z,_,_,_,_,ref,_,_,flags,_ in inst:
  if flags&(COARSE|4) or ref<m['palette']['count']:continue
  start,n,ib,ic,scale,mat,_=ms[ref-m['palette']['count']];v=vertices['p'][start:start+n].astype(float)*scale+[x,y,z]
  if np.any(v[:,:2].max(axis=0)<np.minimum(A,B)) or np.any(v[:,:2].min(axis=0)>np.maximum(A,B)):continue
  for t in v[indices[ib:ib+ic].reshape(-1,3)]:
   if np.any(t[:,:2].max(axis=0)<np.minimum(A,B)) or np.any(t[:,:2].min(axis=0)>np.maximum(A,B)):continue
   p=Polygon(t[:,:2]); normal=np.cross(t[1]-t[0],t[2]-t[0]); incline='vertical_or_steep' if abs(normal[2])<1e-8 or np.linalg.norm(normal[:2])>abs(normal[2])*2.5 else 'face'
   if p.area<1e-10:
    a,c=max(((a,c)for i,a in enumerate(t[:,:2]) for c in t[i+1:,:2]),key=lambda t:np.linalg.norm(t[0]-t[1]))
    cross=L.intersection(LineString([a,c]))
   else:cross=L.intersection(p)
   if cross.is_empty:continue
   for g in getattr(cross,'geoms',[cross]):
    if g.geom_type not in ('LineString','Point'):continue
    vals=[L.project(Point(pt))-.08 for pt in g.coords]
    rows.append({'from_mm':min(vals)*1000,'to_mm':max(vals)*1000,'material':m['materials'][mat]['id'],'kind':incline,'z_minmax_m':[float(t[:,2].min()),float(t[:,2].max())]})
 def gaps(items):
  right=-80.;holes=[]
  for r in sorted(items,key=lambda r:r['from_mm']):
   if r['from_mm']-right>1e-4:holes.append([right,r['from_mm']])
   right=max(right,r['to_mm'])
  if 80.-right>1e-4:holes.append([right,80.])
  return holes
 return {'pack_sha256':hashlib.sha256((path/'twin.pack').read_bytes()).hexdigest(),'centre':P.tolist(),'normal':U.tolist(),'actual_projected_gaps_mm':gaps(rows),'gentle_face_only_gaps_mm':gaps([r for r in rows if r['kind']=='face']),'materials':rows}
if __name__=='__main__':
 p=ArgumentParser(description=__doc__);p.add_argument('pack',type=Path);a=p.parse_args();print(json.dumps(run(a.pack),ensure_ascii=False,indent=2))
