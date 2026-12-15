"""Intersect actual quantized vertical cheeks at 300 stations on each outer side."""
import argparse,json,pathlib,sys

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[3]))
import numpy as np
from shapely.geometry import shape,Point
from src.map.authored import project_local,origin_of,load_layers
from src.twin.ground import mapped_terrain
from twinview_compile.pack import load_pack,read_packed_section
def main():
 p=argparse.ArgumentParser();p.add_argument('map',type=pathlib.Path);p.add_argument('pack',type=pathlib.Path);p.add_argument('--entry',default='仙林/图书馆/西入口台阶');p.add_argument('--require',action='store_true');args=p.parse_args()
 l=load_layers(args.map);o=origin_of(l);loc=lambda g:project_local(g,o);a=loc(shape(l['campuses'][0]['geometry'])).buffer(250)
 t,_=mapped_terrain(args.map/'map',l,loc,a,water_styles=json.loads((args.map/'twin/landscape/ground.json').read_bytes())['lake_relief'])
 e=t.entry_transitions[args.entry];m,b=load_pack(args.pack);M,V,I,A=read_packed_section(b,m['eager'])
 xy=e.frame.xy(e.toe,(e.left+e.right)/2)
 matches=[r for r in A if not(r[10] & (1<<2)) and (r[0]-xy[0])**2+(r[1]-xy[1])**2<.00001]
 if len(matches)!=1: raise ValueError('cannot unambiguously identify the authored structural mesh')
 x,y,z,*_=matches[0];i=matches[0][7]-m['palette']['count'];v0,n,i0,c,q,mat,_=M[i]
 verts=V['p'][v0:v0+n].astype(float)*q+np.array([x,y,z]);tris=verts[I[i0:i0+c].reshape(-1,3)]
 uvw=np.stack((tris[:,:,:2]@np.array(e.frame.u),tris[:,:,:2]@np.array(e.frame.v),tris[:,:,2]),axis=2)
 normals = np.cross(uvw[:,1]-uvw[:,0],uvw[:,2]-uvw[:,0])
 sides=[]; nxy=len({tuple(np.round(x,6)) for x in verts[:,:2]})
 for v in (e.left,e.right):
  wall=uvw[np.max(np.abs(uvw[:,:,1]-v),axis=1)<.0015]
  if not len(wall):raise ValueError('no side wall')
  low=[]
  for u in np.linspace(e.toe+.01,e.upper-.01,300):
   line=[]
   for tri in wall:
    for a,b in zip(tri,np.roll(tri,-1,axis=0)):
     dx=b[0]-a[0]
     if abs(dx)<1e-9 or (u-a[0])*(u-b[0])>0:continue
     line.append(a[2]+(b[2]-a[2])*(u-a[0])/dx)
   if not line:raise ValueError('side wall missing at station')
   low.append((min(line)-t.ground(*e.frame.xy(u,v)),u,min(line),t.ground(*e.frame.xy(u,v))))
  z,u,raw,terr=max(low)
  sides.append({'v':v,'samples':len(low),'measured_gap_m':max(z,0),'where_u_m':u,'vertical_lower_edge_m':raw,'ground_m':terr})
 print(json.dumps({'triangles':int(len(tris)),'upward_triangles':int(np.sum(normals[:,2]>1.e-9)),'xy_min':verts[:,:2].min(axis=0).tolist(),'xy_max':verts[:,:2].max(axis=0).tolist(),'mesh_quantum_m':q,'sides':sides},indent=2))
 return int(args.require and max(s['measured_gap_m'] for s in sides)>q+.00001)
if __name__=='__main__':raise SystemExit(main())
