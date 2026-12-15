"""Emit a scratch grammar for a plan-based roof hypothesis; never changes the active file."""
import argparse
import json
import math

from shapely.geometry import box, shape
from shapely.ops import unary_union

from src.map.authored import ROOT, project_local, load_layers, origin_of

BID='仙林/教4'
PROBES=(('west6','188','6/楼梯1'), ('east6','188','6/楼梯2'), ('east5','187','5/楼梯8'))


def proposals():
    layers=load_layers(ROOT); origin=origin_of(layers)
    local=lambda f:project_local(shape(f['geometry']),origin)
    data=json.loads((ROOT/'map/layers/building_forms.geojson').read_bytes())['features']
    forms={f['properties']['id'].rsplit('/',1)[-1]:local(f) for f in data
           if f['properties'].get('building')==BID and f['properties']['base']==0}
    cores={f['properties']['id']:local(f) for f in layers['cores']}
    cfg=json.loads((ROOT/'twin/buildings/教4.json').read_bytes())
    cx,cy=unary_union(list(forms.values())).centroid.coords[0]
    houses=[h for h in cfg['roof']['equipment'] if h['c']=='roof-headhouse']
    choices={}
    for h,(k,form,core_id) in zip(houses,PROBES,strict=True):
        assert not h.get('yaw_deg')
        roof=forms[form];safe=roof.buffer(-.25)
        stair=cores[f'{BID}/{core_id}'];w,d=h['w_m'],h['d_m'];old=h['offset_m']
        tx,ty=stair.centroid.x-cx,stair.centroid.y-cy
        def valid(a,b):
            fp=box(cx+a-w/2,cy+b-d/2,cx+a+w/2,cy+b+d/2)
            return safe.covers(fp) and (form=='188' or forms['188'].disjoint(fp))
        # Quarter-metre placement is an editing grid, not claimed measurement precision.
        def grid(t):return (n/4 for n in range(math.floor((t-10)*4),math.ceil((t+10)*4)+1))
        options=((math.dist((a,b),(tx,ty)),math.dist((a,b),old),a,b)
                 for a in grid(tx) for b in grid(ty) if valid(a,b))
        _,_,x,y=min(options);choices[k]=[x,y]
    return cfg,choices


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--case',choices=['west6','east6','east5','both-east','list'],default='list')
    args=p.parse_args();cfg,choices=proposals()
    if args.case=='list':print(json.dumps(choices,indent=2));raise SystemExit()
    items=[h for h in cfg['roof']['equipment'] if h['c']=='roof-headhouse']
    for h,(k,_,_) in zip(items,PROBES,strict=True):
        if args.case==k or args.case=='both-east' and k.startswith('east'):h['offset_m']=choices[k]
    print(json.dumps(cfg,ensure_ascii=False,indent=2))
