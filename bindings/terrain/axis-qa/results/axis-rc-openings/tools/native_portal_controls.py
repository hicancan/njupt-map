"""Native real-collider controls in a deliberately fictitious 8 × 4 metre space."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from subprocess import run

from pyproj import Transformer


def receipt(probe, pack, out):
    out.mkdir(parents=True,exist_ok=True)
    m=json.loads((pack/'manifest.json').read_bytes())
    origin=m['origin_easting_northing']
    crs=Transformer.from_crs(32650,4326,always_xy=True)
    def rect(x0,y0,x1,y1):
        points=((x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0))
        return {'type':'Polygon','coordinates':[[crs.transform(x+origin[0],y+origin[1]) for x,y in points]]}
    r=1.96
    def hollow(width):
        return (rect(-.28,-r,.28,-width/2),rect(-.28,width/2,.28,r))
    cases=(('true-open-1.20m',hollow(1.2),0.,True),
           ('wall-adjacent-to-a-real-opening',hollow(1.2),1.15,False),
           ('closed-no-declared-void',(rect(-.28,-r,.28,r),),0.,False),
           ('true-opening-0.46m-smaller-than-body',hollow(.46),0.,False),
           ('dead-end-alcove',(*hollow(1.2),rect(.1,-.61,.28,.61)),0.,False))
    checks=[]
    for name, walls, y, expected in cases:
        site=out/name; site.mkdir(exist_ok=True)
        rows=[{'id':'solid'+str(i),'geometry':geom} for i,geom in enumerate(walls)]
        inputs={'entities':[{'id':'test','kind':'campus'}]+
                [{'kind':'building','id':w['id']} for w in rows],
                'model':{'campus':'test','buildings':rows,'floors':{}},
                'network':{'format':'wayfind-graph/2','flags':{'walk':1},'edges':[], 'nodes':[]}}
        for stem,v in inputs.items():(site/(stem+'.json')).write_text(json.dumps(v))
        for d in (-1,1):
            path=[[-2*d,y],[2*d,y]]
            p=run([str(probe),str(pack),str(site),'--line',json.dumps(path)],capture_output=True,check=True,text=True)
            result=json.loads(p.stdout)
            phase=result['phase']['phase']
            crossed=result['foot_m'][0]*d>0.28
            max_eye_err=max(abs(h-1.6) for h in result['raw_eye_to_actual_foot_range_m'])
            passed=(phase==('arrived' if expected else 'blocked') and crossed==expected
                    and max_eye_err < 1e-5 and result['max_frame_xy_m'] < .02501)
            checks.append({'name':name,'reverse':d==-1,'expected':'arrived' if expected else 'blocked',
                           'actually_crossed':crossed,'pass':passed,'native_result':result})
    return {'probe_sha256':sha256(probe.read_bytes()).hexdigest(),
            'pack_sha256':sha256((pack/'twin.pack').read_bytes()).hexdigest(),
            'all':len(checks),'passed':sum(c['pass'] for c in checks),'cases':checks}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('probe',type=Path)
    p.add_argument('pack',type=Path)
    p.add_argument('out',type=Path)
    a=p.parse_args(); result=receipt(a.probe.resolve(),a.pack.resolve(),a.out)
    print(json.dumps(result,indent=2)); raise SystemExit(result['all']!=result['passed'])
