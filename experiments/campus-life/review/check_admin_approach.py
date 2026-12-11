"""Fail closed on the public dry connection; never infer a route through grass or the building."""
import argparse,json,math,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from inspect_routes import Scene
from shapely.geometry import Point
LOCK='daf3c5494477fbb2194d32a276a5da5a85150b1b66d49c94c4603249374b703e'
def guard(s):
 assert s.sha==LOCK
 turns=[(49,-811),(49,-783.35),(-9,-783.35),(-55,-783.35),(-55,-809),(-57.9,-809)]
 surface={'asphalt','path','paving'};maximum=0;samples=0;lasth=None
 for a,b in zip(turns,turns[1:]):
  dx,dz=b[0]-a[0],b[1]-a[1];length=math.hypot(dx,dz);n=math.ceil(length/.2)
  for i in range(n+1):
   t=i/n;x,z=a[0]+t*dx,a[1]+t*dz;hs=[]
   for ox in [-.32,.32]:
    for oz in [-.32,.32]:
     h,cls,bad=s.cell(math.floor(x+ox+.5),math.floor(z+oz+.5));assert not bad and cls in surface,(x,z,ox,oz,h,cls,bad)
     hs.append(h)
   assert max(hs)-min(hs)<=.126
   if lasth is not None:maximum=max(maximum,abs(hs[0]-lasth))
   lasth=hs[0];samples+=1
 assert maximum<=.126
 p,l=s.geo['ways']['仙林/way/3233'];building=s.geo['buildings']['仙林/行政楼'][1];entr=s.geo['entrances']['仙林/行政楼/entrance-03'][1]
 ex,ez=entr.x-.5,entr.y-.5;assert s.cell(-67,-809)[1]=='grass' and s.cell(-67,-811)[2]
 return {'sha':s.sha,'turns':turns,'samples':samples,'max_support_change':maximum,'door03':[ex,ez],'road3233_length':l.length,'road3233_inside_admin_polygon':l.intersection(building).length,'closest_supported_target_sample':turns[-1],'target_to_door_m':math.dist(turns[-1],(ex,ez)),'door_cell':s.cell(-67,-809),'unacceptable_centerline_cell':s.cell(-67,-811)}
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('pack');a=ap.parse_args();print(json.dumps(guard(Scene(a.pack)),ensure_ascii=False))
