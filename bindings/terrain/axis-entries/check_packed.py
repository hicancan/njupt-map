"""Report actual upward exterior triangles at mapped tread stations (not a survey)."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from shapely.geometry import shape

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
from src.map.authored import project_local,load_layers,origin_of
from src.twin.ground import mapped_terrain
from twinview_compile.pack import COARSE, load_pack, read_packed_section


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('product',type=Path)
    p.add_argument('--require',action='store_true',help='fail if a physical authored tread or landing is missing')
    p.add_argument('--require-joins',action='store_true',help='also require the paved approach to expose the authored first riser')
    args=p.parse_args()
    m,blob=load_pack(args.product)
    meshes,verts,I,instances=read_packed_section(blob,m['eager'])
    soil=[]; bases={}
    for x,y,z,qx,qy,qz,qw,ref,bid,_,flags,_ in instances:
        # Display check only. The separate authoritative walking-domain
        # package check must never let hidden support fix a visible defect.
        if flags & (1<<2):
            continue
        if flags & COARSE:
            bases[m['buildings'][bid]]=z
            continue
        if (qx,qy,qz,qw)!=(0,0,0,32767): raise ValueError('unsupported eager rotation')
        start,nv,ind,ni,scale,mat,_=meshes[ref-m['palette']['count']]
        pos=verts['p'][start:start+nv].astype(float)*scale+np.array([x,y,z])
        tri=pos[I[ind:ind+ni].reshape(-1,3)]
        n=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
        allow=(n[:,2]>1e-8)&(np.linalg.norm(n[:,:2],axis=1)<=n[:,2]*.78)
        if m['materials'][mat]['id'] != 'water':
            soil.extend(tri[allow])
    soil=np.array(soil)
    def column(point):
        p=np.asarray(point); a=soil[:,0,:2]; v=soil[:,1,:2]-a; w=soil[:,2,:2]-a; d=p-a
        det=v[:,0]*w[:,1]-v[:,1]*w[:,0]
        q=(d[:,0]*w[:,1]-d[:,1]*w[:,0])/det
        r=(v[:,0]*d[:,1]-v[:,1]*d[:,0])/det
        mask=(q>=-1e-7)&(r>=-1e-7)&(q+r<=1.0000001)
        z=soil[:,0,2]+q*(soil[:,1,2]-soil[:,0,2])+r*(soil[:,2,2]-soil[:,0,2])
        return sorted(set(round(float(a),5) for a in z[mask]),reverse=True)
    def high(point):
        v=column(point)
        return v[0] if v else None
    L=load_layers(ROOT); orig=origin_of(L); local=lambda g:project_local(g,orig)
    c=local(shape(L['campuses'][0]['geometry']));rules=json.loads((ROOT/'twin/landscape/ground.json').read_bytes())
    T,_=mapped_terrain(ROOT/'map',L,local,c.buffer(250),water_styles=rules['lake_relief'])
    results={}; ok=True
    for key,e in T.entry_transitions.items():
        if e.kind!='steps': continue
        base=bases[e.owner]; center=(e.left+e.right)/2
        lines=[]
        for v in (center-(e.right-e.left)*.20, center, center+(e.right-e.left)*.20):
            # Sample each flat tread away from its seam; landing is a separate check.
            col=[column(e.frame.xy(e.toe+(i+.5)*e.run,v)) for i in range(e.tiers)]
            vals=[zs[0] if zs else None for zs in col]
            doubled=sum(len(zs)>1 and zs[0]-zs[-1]>.001 for zs in col)
            err=[None if z is None else z-(base+e.rise*(i+1)) for i,z in enumerate(vals)]
            landing=high(e.frame.xy(e.upper-e.landing/2,v))
            toe=high(e.frame.xy(e.toe-.05,v)); expected_top=base+e.floor
            holds=doubled==0 and all(t is not None and abs(t)<=.02 for t in err) and landing is not None and abs(landing-expected_top)<=.02
            joins=(toe is not None and vals[0] is not None and abs(vals[0]-toe-e.rise)<=.02
                   and vals[-1] is not None and landing is not None and abs(landing-vals[-1])<=.02)
            lines.append(dict(v_m=v,stations=len(err),treads_with_another_dry_level=doubled,within_2cm=sum(t is not None and abs(t)<=.02 for t in err),
                              max_abs_tread_error_m=max((abs(t) for t in err if t is not None),default=None),
                              approach_m=toe,first_m=vals[0],last_m=vals[-1],landing_m=landing,
                              target_landing_m=expected_top,eager_support_matches=holds,first_and_last_join_match=joins))
            ok&=holds and (joins or not args.require_joins)
        results[key]=dict(basis='projected metres, origin=manifest.origin_easting_northing',toe_center=e.frame.xy(e.toe,center),
                          threshold_center=e.frame.xy(e.upper,center),lines=lines)
    print(json.dumps(dict(eager_bytes=m['eager']['length'],passed=ok,profiles=results),ensure_ascii=False,indent=2))
    return int((args.require or args.require_joins) and not ok)
if __name__=='__main__': raise SystemExit(main())
