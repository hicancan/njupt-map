"""Decode physical support faces on a short signed slice along the frozen native guide."""
import argparse,json,math
from pathlib import Path
from shapely.geometry import Point
from scene_probe import Eager,load_pack
p=argparse.ArgumentParser(description=__doc__);p.add_argument('pack',type=Path);p.add_argument('x',type=float);p.add_argument('y',type=float);p.add_argument('dx',type=float);p.add_argument('dy',type=float);a=p.parse_args()
w=math.hypot(a.dx,a.dy);e=Eager(*load_pack(a.pack))
for t in [-.24,-.20,-.10,-.03,-.01,-.004,-.001,-.0002,0,.0002,.001,.004,.01,.03,.10,.20,.24,.50,1.0]:
 x=a.x+t*a.dx/w;y=a.y+t*a.dy/w
 print(json.dumps({'s_m':t,'xy_m':[x,y],'faces':[(round(z,7),mat) for z,mat in e.column(Point(x,y))]}))
