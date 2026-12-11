"""Report actual runtime support, packed masks, and *every* changed domain seam."""
from collections import Counter
from argparse import ArgumentParser
import json
from pathlib import Path
import numpy as np
from src.world.audit import read_columns


def analyze(base_pack, finished_file, receipt=None):
    source, fields=read_columns(base_pack,True)
    data=json.loads(finished_file.read_bytes())
    x0,z0=source['x0'],source['z0']
    def f(k,x,z):return int(fields[k][z-z0,x-x0])
    def legacy(x,z):return f('ground',x,z)+.5
    caps={(x,z):(y-.5+data['nodes'][k][1]/8,k) for x,z,y,k in data['columns']}
    def top(x,z):return caps.get((x,z),(legacy(x,z),None))[0]
    core=[];seams=[];edges=[]
    sigmas={'xyz':[],'phenotypes':Counter()}
    for (x,z),(height,k) in caps.items():
        for i,j in ((x-1,z),(x+1,z),(x,z-1),(x,z+1)):
            if (i,j) in caps and (i,j)<(x,z):continue
            r=dict(a=[x,z],b=[i,j],old=abs(legacy(x,z)-legacy(i,j)),
                   new=abs(height-top(i,j)),b_class=source['surfaces'][f('surf',i,j)],
                   protected_neighbor=f('building',i,j)>0 or f('water',i,j)!=-32768)
            if (i,j) in caps: core.append(r)
            else:seams.append(r)
            edges.append(r)
    def s(e):
        new_big=[r for r in e if r['new']>.4 and r['new']>r['old']]
        return dict(count=len(e),old_max_m=max(r['old'] for r in e),new_max_m=max(r['new'] for r in e),
                    old_ge_1m=sum(r['old']>=1 for r in e),new_ge_1m=sum(r['new']>=1 for r in e),
                    introduced_gt_0p4m=len(new_big),largest=sorted(e,key=lambda r:-r['new'])[:5])
    result=dict(cap_columns=len(caps),submetre_caps=sum(t%1!=.5 for t,_ in caps.values()),
                ineligible_columns=sum(f('surf',x,z)!=4 or f('building',x,z)!=0 or f('water',x,z)!=-32768 for x,z in caps),
                ink_columns=sum(k.split('_')[-1]!='0000' for _,k in caps.values()),inside=s(core),seam=s(seams))
    if receipt:
        b,c=(json.loads((receipt/f'{tag}.json').read_bytes()) for tag in ('base','candidate'))
        no_change=0;box_errors=[];texture_errors=[];actual_paint=0
        for a,v in zip(b['nodes'],c['nodes'],strict=True):
            assert [a['x'],a['z']]==[v['x'],v['z']]
            q=(v['x'],v['z'])
            if q not in caps:
                if a!=v: box_errors.append(['protected/standard changed',q])
                else:no_change+=1
                continue
            y,k=caps[q]
            hits=[n for n in v['stack'] if n['node']=='campus:'+k]
            if len(hits)!=1: box_errors.append(['cap node absent',q]);continue
            n=hits[0]
            collision=n.get('collision',[]); render=n.get('render',[])
            if (len(collision)!=1 or len(render)!=1 or collision!=render or not n['walkable']
                or abs(collision[0][4]+n['y']-y)>1e-8 or abs(v['query']-y)>1e-8
                or [collision[0][i] for i in [0,1,2,3,5]]!=[-.5,-.5,-.5,.5,.5]):
                box_errors.append(['local box not identical to query',q,collision,render])
            if n['texture']!=data['nodes'][k][3]:
                texture_errors.append(['cap texture not registered',q,n['texture']])
            if k[-4:]!='0000' and n['texture']==data['nodes'][k][3]:actual_paint+=1
        result['native']=dict(engine=c['engine'],protected_samples_same=no_change,geometry_errors=box_errors[:8],
                n_geometry_errors=len(box_errors),appearance_errors=texture_errors[:8],n_appearance_errors=len(texture_errors),
                live_painted_caps=actual_paint,baseline_sweeps=b['sweeps'],candidate_sweeps=c['sweeps'])
    return result


if __name__=='__main__':
    p=ArgumentParser();p.add_argument('base',type=Path);p.add_argument('finished',type=Path);p.add_argument('--receipts',type=Path)
    ns=p.parse_args()
    print(json.dumps(analyze(ns.base,ns.finished,ns.receipts),ensure_ascii=False,indent=2))
