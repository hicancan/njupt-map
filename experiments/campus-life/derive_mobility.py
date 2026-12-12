"""Regenerate views of existing projected ways; no hand-drawn X/Z or terrain."""
import argparse, json, math
from shapely.geometry import LineString, Point
from inspect_routes import ROOT, Scene

# Presentation only: select a short stretch of each original way, avoid junctions.
# Bicycles remain north of the gate, on service asphalt, never in the gate line.
CHOICES=[
 ('walker','2473',1.8,2.0,0,.79,1.15), ('walker','2638',1.8,2.4,0,.29,1.28),
 ('walker','2625',2.3,3.0,0,.54,.99), ('walker','1047',4.8,2.4,0,.14,1.07),
 ('cycle','0838',2.6,3.0,-1.02,.37,2.75), ('cycle','0841',3.0,3.1,-1.02,.82,2.98),
 ('walker','0536',2.0,31.0,0,.41,1.09)]
DATA=ROOT/'world/mods/campus_life/tracks.json'
def require_bridge_clear(footprint, route, kind):
    if footprint is None:  # Read-only replay of archived packs before bridge support.
        return
    margin = 1.0 if kind == "cycle" else .42
    # Round swept body bounds contain the cycle half-length/radius .88/.36.
    if LineString(route).distance(footprint) <= margin:
        raise ValueError("ambient route conflicts with bridge collision envelope")

def build(s):
    h=s.h
    gate=[math.floor(v) for v in h['spawn']]
    _,end=s.geo['entrances']['仙林/行政楼/entrance-03']
    class_for={'walker':{'paving','path'},'cycle':{'asphalt'}}
    tracks=[]
    for kind,way,start,trim,offset,phase,speed in CHOICES:
        p,line=s.geo['ways']['仙林/way/'+way];assert p['kind'] in ({'path','pedestrian'} if kind=='walker' else {'service'})
        samples=[];nodes=set();length=line.length-start-trim
        for n in range(math.ceil(length/.25)+1):
            d=start+min(length,n*.25)
            pt=line.interpolate(d);before=line.interpolate(d-.15);after=line.interpolate(d+.15)
            dx,dz=after.x-before.x,after.y-before.y;norm=math.hypot(dx,dz)
            # Voxel x,z represent authored coordinate (x+.5,z+.5), from World v1.
            x,z=pt.x-.5-offset*dz/norm,pt.y-.5+offset*dx/norm
            top=None
            radius=.28 if kind=='walker' else .36
            for along in ((0,) if kind=='walker' else (-.88,0,.88)):
                for cross in (-radius,radius):
                    ix=math.floor(.5+x+(along*dx-cross*dz)/norm)
                    iz=math.floor(.5+z+(along*dz+cross*dx)/norm)
                    y,cls,excluded=s.cell(ix,iz)
                    assert not excluded and cls in class_for[kind],(way,n,ix,iz,cls)
                    assert top is None or abs(y-top)<=.126,(way,n,'width elevation change')
                    nodes.add(s.finished_node.get((ix,iz),s.materials[cls]));top=y
            assert not samples or abs(top-samples[-1][2])<=.126,(way,n,'step')
            samples.append((x,z,top))
        # Preserve bends: simplify the already sampled centreline by at most 1 cm.
        pts=LineString([(x,z) for x,z,_ in samples]).simplify(.01)
        serialized=[[round(x,3),round(z,3)] for x,z in pts.coords]
        require_bridge_clear(s.bridge_footprint, serialized, kind)
        tracks.append(dict(kind=kind,way=p['id'],nodes=sorted(nodes),search_y=[math.floor(min(y for _,_,y in samples)),math.ceil(max(y for _,_,y in samples))],xz=serialized,phase=phase,speed=speed))
        if way=='0536':
            # Only apply this building's class-change band on its local, separately verified path.
            d,ref=min((pts.distance(g),key) for key,(_,g) in s.geo['entrances'].items())
            assert ref=='仙林/教1/entrance/03' and d<23 and all(Point(q).distance(s.geo['entrances'][ref][1])<26 for q in pts.coords)
            tracks[-1]['building']='仙林/教1'
    return dict(fingerprint=s.hashes,spawn=gate,target=[round(end.x-.5,3),round(end.y-.5,3)],tracks=tracks)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('pack');p.add_argument('--check',action='store_true');a=p.parse_args()
 scene=Scene(a.pack)
 assert scene.sha=='daf3c5494477fbb2194d32a276a5da5a85150b1b66d49c94c4603249374b703e','review another locked world before changing this gate'
 out=json.dumps(build(scene),ensure_ascii=False,indent=2)+'\n'
 if a.check: assert DATA.read_text()==out
 else: DATA.write_text(out)
 print('source',scene.sha,'validated',len(CHOICES),'tracks')
