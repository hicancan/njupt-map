"""Replay the two real gate crossings, both directions and both visible LOD states."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from subprocess import run

from pyproj import Transformer
from shapely.geometry import LineString, Point, shape
from shapely.ops import transform

from audit_portal_trace import read_trace, aperture_witness, model_faces, plane_witness
from check_repaired_edges import audit
from check_source_gate import check
from twinview_compile.pack import load_pack


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')


def check_native(probe, pack, site, routefile, eager):
    trace=routefile.with_name(routefile.stem+('.eager.trace' if eager else '.detail.trace'))
    env=dict(os.environ,AXIS_FRAME_TRACE=str(trace))
    env.pop('AXIS_EAGER_ONLY',None)
    if eager:env['AXIS_EAGER_ONLY']='1'
    result=run([str(probe),str(pack),str(site),str(routefile)],env=env,capture_output=True,check=True,text=True)
    return json.loads(result.stdout),trace


def receipt(args):
    out=args.out
    out.mkdir(exist_ok=True,parents=True)
    old=json.loads(args.frozen.read_bytes())
    locked,local=audit(args.old_graph,args.paired/'network.json',args.map,args.ledger,args.frozen)
    ground,apertures=check(args.ledger,args.map,args.pack,args.qa_map)
    manifest,blob=load_pack(args.pack)
    reference=json.loads(args.ledger.read_bytes())
    ids=reference['basis']
    project=Transformer.from_crs(4326,32650,always_xy=True)
    ox,oy=manifest['origin_easting_northing']
    def xy(lon,lat,z=None):
        x,y=project.transform(lon,lat)
        return x-ox,y-oy
    features=json.loads((args.map/'map/layers/building_forms.geojson').read_bytes())['features']
    byid={f['properties']['id']:f for f in features}
    posts=transform(xy,shape(byid[ids['supports']]['geometry']))
    roof=transform(xy,shape(byid[ids['roof']]['geometry']))
    mesh,_=model_faces(manifest,blob,reference['opening']['spatial_owner'],roof.buffer(1.))
    tests={}
    tests['strict-old-full']=(dict(routes=[dict(path=old['points'],distance_m=LineString([xy(*p) for p in old['points']]).length)]),False)
    for label,direction in [('south-north',False),('north-south',True)]:
        origin,end=(old['points'][-1],old['points'][0]) if direction else (old['points'][0],old['points'][-1])
        snap=lambda p:{'type':'position','position':p,'level':0}
        request=out/(label+'.request.json')
        dump(request,dict(mode='walk',origin=snap(origin),destination=snap(end)))
        route=run([str(args.router),str(args.paired/'network.json'),str(request)],check=True,capture_output=True,text=True)
        route=json.loads(route.stdout)
        p=route['routes'][0]['path']
        for endpoint,row in [(origin,p[0]),(end,p[-1])]:
            assert Point(xy(*row['position'])).distance(Point(xy(*endpoint)))<1e-5, 'anchor changed'
        tests['positive-full-'+label]=(route,True)
        tests['positive-local-'+label]=(local['new-85-86-'+label],True)
        for n in (1,2):tests[f'negative-column-{n}-'+label]=(local[f'strict-old-column-{n}-'+label],False)

    results={}
    for name,(route,passable) in tests.items():
        path=out/(name+'.route.json')
        dump(path,route)
        eager,t0=check_native(args.native,args.pack,args.paired,path,True)
        detail,t1=check_native(args.native,args.pack,args.paired,path,False)
        a,b=sha(t0),sha(t1)
        assert a==b, f'{name} native footing changed with visible detail'
        recorded=list(read_trace(t0))
        track=LineString([r[0][:2] for r in recorded])
        gap=track.distance(posts)-.24
        exact=track.intersection(posts)
        crossed={o['id']:aperture_witness(o,recorded) for o in apertures['openings']} if passable else {}
        assert eager['phase']['phase']==('arrived' if passable else 'blocked'), name
        assert eager['max_frame_xy_m']<.02501 and max(abs(a-1.6) for a in eager['raw_eye_to_actual_foot_range_m'])<2e-6, name
        assert eager['first_person_weight']==[1.0,1.0] and exact.is_empty, name
        if passable:
            assert gap>0 and all(len(c)==1 and c[0]['pass'] for c in crossed.values()), name
        at_stop=recorded[-1][0]
        rendered={} if passable else {lod:plane_witness(ts, at_stop, roof.buffer(1.)) for lod,ts in mesh.items()}
        results[name]={'native':eager,'route_sha256':sha(path),'identical_lod_trace_sha256':a,
                       'trace_frames_including_postidle':len(recorded),
                       'minimum_centre_clearance_to_real_shaft_m':gap+.24,
                       'minimum_full_0_24m_disc_clearance_to_real_shaft_m':gap,
                       'real_shaft_centreline_intersection_m':exact.length,
                       'declared_thresholds_crossed':crossed,
                       'render_plane_witness_at_negative_stop':rendered}
    result={'format':'xianlin-axis-independent-openings-qa/1','status':'PASS: exact hash set, exterior axis only',
            'map_revision_supplied':args.map_revision,'engine_revision_supplied':args.engine_revision,
            'sha256':{'pack':sha(args.pack/'twin.pack'),'manifest':sha(args.pack/'manifest.json'),
                      'probe':sha(args.native),'wayfind_runner':sha(args.router),'frozen_route':sha(args.frozen),
                      'paired':{n:sha(args.paired/n) for n in ('model.json','network.json','entities.json')}},
            'source_grade':ground,'graph_geometry':locked,'native':results,
            'caveats':['True bounds and positive swept-disc clearance were checked separately from the phase label.',
                       'The centre stops outside the solid shafts. The 0.24 m full-disc diagnostic is slightly negative in direct contact due to pre-existing 0.9-radius physical support sampling; it is not an exact capsule proof at a blocked boundary.',
                       'The shared evidence is modeled space, not an as-built survey, proof of public access to a room, or an on-device test.']}
    dump(out/'receipt.json',result)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for n in ('old-graph','paired','qa-map','map','pack','ledger','frozen','native','router','out'):
        ap.add_argument('--'+n,type=lambda s:Path(s).absolute(),required=True)
    ap.add_argument('--map-revision',required=True);ap.add_argument('--engine-revision',required=True)
    receipt(ap.parse_args())
