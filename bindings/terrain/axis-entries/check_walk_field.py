"""Verify the library west public steps in the delivered physical field, not the display.

Use the native default-body walk-replay.rs from the independent axis-QA protocol,
compiled against the same twinview revision as the supplied pack.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from shapely.geometry import Point, Polygon, shape

ROOT = Path(__file__).resolve().parents[3]
from twinview_compile.pack import load_pack, read_packed_section

ENTRY = '仙林/图书馆/西入口台阶'
SUPPORT = 1 << 2
# Same 400 stations on each side as the independently frozen visual check,
# independent of any *candidate* material, paint boundary, origin or stair mesh.
X_ENDS = (50.9589729309082,67.09897382557392)
Y_OUT = (-207.66248555714265-.030,-179.28029398387298+.030)
Y_WALK = (-199.471397,-193.471397,-187.471397)
SIDES = ((-209.55,-205.50),(-177.45,-181.50))


def physical_triangles(manifest,blob,bounds):
    """Only true support; fail closed instead of using old visual ground."""
    if (manifest.get('ground_support') or {}).get('format')!='heightfield-walk/1':
        raise ValueError('missing authoritative heightfield-walk/1; visible faces are not a substitute')
    meshes,verts,indices,instances=read_packed_section(blob,manifest['eager'])
    triangles=[]
    for x,y,z,qx,qy,qz,qw,ref,_,_,flags,_ in instances:
        if not flags&SUPPORT:
            continue
        if flags!=SUPPORT or (qx,qy,qz,qw)!=(0,0,0,32767) or ref<manifest['palette']['count']:
            raise ValueError('unexpected physical support flags, transform or owner')
        start,num,off,n,step,*_=meshes[ref-manifest['palette']['count']]
        p=verts['p'][start:start+num].astype(float)*step+np.array([x,y,z])
        if not num or np.any(p[:,:2].max(axis=0)<bounds[0]) or np.any(p[:,:2].min(axis=0)>bounds[1]):
            continue
        fs=p[indices[off:off+n].reshape(-1,3)]
        near=(fs[:,:,:2].min(axis=1)<=bounds[1]).all(axis=1)&(fs[:,:,:2].max(axis=1)>=bounds[0]).all(axis=1)
        triangles.extend(fs[near])
    if not triangles:raise ValueError('no physical terrain near the fixed test domain')
    tris=np.array(triangles);norm=np.cross(tris[:,1]-tris[:,0],tris[:,2]-tris[:,0])
    return tris[norm[:,2]>1e-12]


def columns(tris,x,y):
    a=tris[:,0,:2];b=tris[:,1,:2]-a;c=tris[:,2,:2]-a;d=np.array([x,y])-a
    det=b[:,0]*c[:,1]-b[:,1]*c[:,0]
    u=(d[:,0]*c[:,1]-d[:,1]*c[:,0])/det;v=(b[:,0]*d[:,1]-b[:,1]*d[:,0])/det
    mask=(u>=-1e-9)&(v>=-1e-9)&(u+v<=1.+1e-9)
    return tris[mask,0,2]+(tris[mask,1,2]-tris[mask,0,2])*u[mask]+(tris[mask,2,2]-tris[mask,0,2])*v[mask]


def front_walls(root,row,local):
    # Independent derivation from the original detailed atrium assembly:
    # the glazed entrance has two solid side bookends extending to its base.
    # A canopy/roof plan alone never constitutes such a wall.
    recipe=json.loads((root/'twin/buildings'/f"{row.owner.rsplit('/',1)[-1]}.json").read_bytes())['terraced_atrium']
    wanted={recipe['atrium'],recipe['crown']}
    forms={f['properties']['id']:row.frame.bounds(local(shape(f['geometry'])))
        for f in json.loads((root/'map/layers/building_forms.geojson').read_bytes())['features']
        if f['properties']['id'] in wanted}
    glass=forms[recipe['atrium']];rim=forms[recipe['crown']]
    start=rim[0]+1.
    return start,[row.frame.poly(start,lo,rim[2],hi) for lo,hi in ((rim[1],glass[1]),(glass[3],rim[3]))]


def transmitted_walls(m,blob,row,front_u,base):
    # Check the streamed building itself, not the coarse cap and not the
    # invisible physical instances. No material ID/name is used as evidence.
    bid=m['buildings'].index(row.owner);count=m['palette']['count'];polys=[];x_values=[]
    for chunk in m['chunks']:
        if bid not in chunk['buildings']:continue
        meshes,V,I,instances=read_packed_section(blob,chunk)
        for x,y,z,qx,qy,qz,qw,ref,owner,_,flags,_ in instances:
            if owner!=bid or ref<count or flags!=0 or (qx,qy,qz,qw)!=(0,0,0,32767):continue
            v,n,i,c,q,*_=meshes[ref-count]
            faces=(V['p'][v:v+n].astype(float)*q+np.array([x,y,z]))[I[i:i+c].reshape(-1,3)]
            u=faces[:,:,:2]@np.array(row.frame.u);v=faces[:,:,:2]@np.array(row.frame.v)
            for us,vs,zs in zip(u,v,faces[:,:,2]):
                if np.ptp(us)>.004 or np.max(np.abs(us-front_u))>.02:continue
                poly=Polygon(np.column_stack((vs,zs)))
                if poly.area>1e-8:polys.append(poly);x_values.append(float(us.mean()))
    hits=[]
    for y in Y_OUT:
        for h in (.07,.30,1.20,2.05):
            here=[u for p,u in zip(polys,x_values) if p.covers(Point(y,base+h))]
            hits.append({'y_m':y,'height_above_base_m':h,'wall_present':bool(here),
                         'min_abs_front_error_m':min((abs(v-front_u) for v in here),default=None)})
    return hits


def check(root,pack,native,world):
    # A check of a separate candidate tree must also use *that* tree's site
    # terrain adapter, not the installation in which this frozen test lives.
    sys.path.insert(0,str(root.resolve()))
    from src.map.authored import project_local, load_layers, origin_of
    from src.twin.ground import mapped_terrain
    m,blob=load_pack(pack)
    layers=load_layers(root);origin=origin_of(layers);local=lambda g:project_local(g,origin)
    campus=local(shape(layers['campuses'][0]['geometry'])).buffer(250)
    styles=json.loads((root/'twin/landscape/ground.json').read_bytes())
    terrain,_=mapped_terrain(root/'map',layers,local,campus,water_styles=styles['lake_relief'])
    row=terrain.entry_transitions[ENTRY]; tris=physical_triangles(m,blob,((48,-211),(69,-176)))
    footprint=next(local(shape(f['geometry'])) for f in layers['buildings'] if f['properties']['id']==row.owner)
    base=terrain.grade_range(footprint)[0]

    def counter(points):
        errors=[];bad=[];duplicate=0
        for x,y,expected in points:
            hs=columns(tris,x,y)
            if len(hs) and np.ptp(hs)>.001:duplicate+=1
            if not len(hs) or np.max(np.abs(hs-expected))>.020:
                bad.append([float(x),float(y),expected,list(hs)])
            if len(hs):errors.append(float(np.max(np.abs(hs-expected))))
        return {'stations':len(points),'matched':len(points)-len(bad),'multi_level':duplicate,
                'max_abs_error_m':max(errors,default=None),'failures':bad}
    front,walls=front_walls(root,row,local)
    stations=[(x,y) for y in Y_OUT for x in np.linspace(X_ENDS[0]+.015,X_ENDS[1]-.015,400)]
    dry=[];occupied=[]
    for x,y in stations:
        if any(w.covers(Point(x,y)) for w in walls):
            occupied.append((x,y))
        else:dry.append((x,y,terrain.ground(x,y)))
    outside=counter(dry)
    illegal=[[float(x),float(y),list(h)] for x,y in occupied if len(h:=columns(tris,x,y))]
    wall_samples=transmitted_walls(m,blob,row,front,base)
    # Independent equation from the authored count/rise/run, not from the
    # compiler's support_profile() or from a material's triangles.
    flats=counter([(*row.frame.xy(row.toe+(i+.5)*row.run,v),base+row.rise*(i+1))
                   for i in range(row.tiers) for v in Y_WALK])
    landing=counter([(*row.frame.xy(row.upper-row.landing/2,v),base+row.floor) for v in Y_WALK])
    samples={'outside':outside,'treads':flats,'upper_landing':landing}
    def move(line):
        out=subprocess.check_output([str(native),str(pack),str(world),'--line',json.dumps(line)])
        return json.loads(out)
    cases=[]
    for y in Y_WALK:
        for inbound in (True,False):
            a,b=(49.959,66.859) if inbound else (66.859,49.959)
            d=move([[a,y],[b,y]]);phase=d['phase']
            endz=base+row.floor if inbound else terrain.ground(b,y)
            ok=(phase=={'phase':'arrived'} and abs(d['foot_m'][2]-endz)<.020
                and d['max_frame_dz_m']<=.180 and d['terminal_xy_error_m']<.30
                and d['support']=={'kind':'outdoors'} and d['start']['offsetM']<.01)
            cases.append({'kind':'ascend' if inbound else 'descend','y_m':y,'pass':bool(ok),'result':d})
    for outer,inner in SIDES:
        for inbound in (True,False):
            a,b=(outer,inner) if inbound else (inner,outer)
            d=move([[61.5,a],[61.5,b]])
            # Cannot cross a several-metre structural side horizontally in
            # either direction; neither start relocation nor falling is proof.
            ok=(d['phase']=={'phase':'blocked'} and d['start']['offsetM']<.01
                and d['max_frame_dz_m']<=.180 and d['terminal_xy_error_m']>1.0
                and d['support']=={'kind':'outdoors'})
            cases.append({'kind':'blocked-side','from_y_m':a,'to_y_m':b,'pass':bool(ok),'result':d})
    for y in (-208.5,-178.45):
        # Approach the vertical front *of the actual stone wall*, along the
        # ground just outside both side edges. No walk is claimed into it.
        d=move([[front-1.15,y],[front+1.1,y]])
        ok=(d['phase']=={'phase':'blocked'} and d['start']['offsetM']<.01
            and d['foot_m'][0]<=front+.01 and d['terminal_xy_error_m']>=1.0)
        cases.append({'kind':'blocked-stone-wall','y_m':y,'pass':bool(ok),'result':d})
    pass_all=(all(not x['failures'] and not x['multi_level'] for x in samples.values())
              and flats['stations']==108 and (len(dry),len(occupied))==(730,70) and landing['stations']==3
              and not illegal and all(h['wall_present'] for h in wall_samples)
              and all(c['pass'] for c in cases))
    def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
    return {'passed':bool(pass_all),'pack_sha256':sha(pack/m['pack']),'manifest_sha256':sha(pack/'manifest.json'),
        'native_probe_sha256':sha(native),'paired_world_sha256':{f:sha(world/f) for f in ('entities.json','model.json','network.json')},
        'entry':ENTRY,'sampled_fields':samples,'frozen_outside_stations':{'total':len(stations),
        'dry_expected':len(dry),'real_occupied_expected':len(occupied),'occupied_with_dry_support':illegal,
        'front_u_m':front,'detailed_stone_wall':wall_samples},'native_default_walks':cases}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pack',type=Path);parser.add_argument('paired_world',type=Path)
    parser.add_argument('native_checker',type=Path);parser.add_argument('--map-root',type=Path,default=ROOT)
    a=parser.parse_args()
    result=check(a.map_root,a.pack,a.native_checker.resolve(),a.paired_world)
    print(json.dumps(result,indent=2,ensure_ascii=False));raise SystemExit(0 if result['passed'] else 1)
