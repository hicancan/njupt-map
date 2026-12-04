"""Check the library's real retained canopy and skirts in the transmitted model.
Slicing the delivered vertical cheek, not the author's ideal TIN, reveals real
gaps. Outside ground is sampled 30 mm from the side, so crossfall is reported.
"""
import argparse,json
from pathlib import Path
import numpy as np
from shapely.geometry import Point,Polygon,shape
from shapely.ops import transform
from shapely import STRtree
from pyproj import Transformer
from scene_probe import Eager,load_pack,read_packed_section,triangle_height,quantiles,COARSE

def inspect(root,pack):
 m,blob=load_pack(pack);s=Eager(m,blob);meshes,verts,idx,ins=read_packed_section(blob,m['eager']); cap=[]; step=None
 shift=m['origin_easting_northing'];tr=Transformer.from_crs(4326,32650,always_xy=True).transform
 def loc(x,y):
  a,b=tr(x,y);return np.asarray(a)-shift[0],np.asarray(b)-shift[1]
 forms={int(f['properties']['id'].split('/')[-1]):transform(loc,shape(f['geometry'])) for f in json.loads((root/'map/layers/building_forms.geojson').read_bytes())['features'] if f['properties']['building']=='仙林/图书馆'}
 for x,y,z,_,_,_,_,ref,bid,_,flags,_ in ins:
  if flags&4:continue
  if ref<m['palette']['count']:continue
  first,n,o,num,q,mi,_=meshes[ref-m['palette']['count']]; tri=(verts['p'][first:first+n].astype(float)*q+np.asarray([x,y,z]))[idx[o:o+num].reshape(-1,3)]
  if (flags&COARSE) and m['buildings'][bid]=='仙林/图书馆':
   cap.extend(t for t in tri if abs(np.linalg.det(np.array([t[1,:2]-t[0,:2],t[2,:2]-t[0,:2]])))>1e-6)
  if abs(x-50.959)<.004 and abs(y+193.471397)<.004 and m['materials'][mi]['id']=='granite-grey':
   assert step is None;step=tri
 tree=STRtree([Polygon(t[:,:2]) for t in cap]); covers={}
 # Exclude footprint boundaries. Sample retained real canopy (45/62) and the
 # part of 44/61 outside it, rather than comparing whole-building height extrema.
 removed=forms[44].difference(forms[45]).buffer(-.10)
 for name,g in [('retained_canopy',forms[45].intersection(forms[62]).buffer(-.10)),('retired_step_mass',removed)]:
  x0,y0,x1,y1=g.bounds; points=[Point(x,y) for x in np.arange(np.ceil(x0),x1,.75) for y in np.arange(np.ceil(y0),y1,.75) if g.contains(Point(x,y))]
  tops=[]
  for p in points:
   vals=[v for i in tree.query(p) if (v:=triangle_height(cap[i],p.coords[0])) is not None];tops.append(None if not vals else round(max(vals),4))
  covers[name]={'yes_runtime_cap':sum(v is not None for v in tops),'sample_count':len(tops),'top_heights_m':quantiles([v for v in tops if v is not None])}
 sides=[]
 if step is not None:
  xs=step[:,:,0];ys=step[:,:,1];xmin,xmax=xs.min(),xs.max()
  for y,sign in [(ys.min(),-1.),(ys.max(),1.)]:
   candidates=[t for t in step if np.max(np.abs(t[:,1]-y))<.001 and np.ptp(t[:,0])>1e-6 and np.ptp(t[:,2])>1e-4]
   differences=[];missing_ground=missing_side=0; missing_positions=[]
   for x in np.linspace(xmin+.015,xmax-.015,400):
    vals=[]
    for t in candidates:
     for a,b in zip(t,np.roll(t,1,axis=0)):
      if min(a[0],b[0])-1e-8<x<max(a[0],b[0])+1e-8 and abs(b[0]-a[0])>1e-8:
       u=(x-a[0])/(b[0]-a[0]);vals.append((1.-u)*a[2]+u*b[2])
    if not vals:missing_side+=1;continue
    top=[z for z,k in s.column(Point(x,y+sign*.030)) if k!='water']
    if not top:missing_ground+=1;missing_positions.append([float(x),float(y+sign*.030)]);continue
    differences.append(min(vals)-max(top))
   sides.append({'side_y_m':float(y),'outside_probe_m':.030,'samples':400,'no_vertical_facet':missing_side,'no_packed_dry_outside':missing_ground,'no_packed_dry_xy_m':missing_positions,'signed_skirt_z_minus_outside_packed_ground_m':quantiles(differences)})
 return {'caps':covers,'packed_flight_cheeks':sides}
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('pack',type=Path);a=p.parse_args();print(json.dumps(inspect(a.root,a.pack),ensure_ascii=False,indent=2))
