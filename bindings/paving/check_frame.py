"""Use the pre-existing pixel picks and camera for the avenue's external control."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
from shapely.geometry import LineString, shape

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from src.map.authored import project_local, load_layers, origin_of
from src.twin.ground import mapped_terrain
from src.twin.compare import _project


def reproject():
    terrain_dir = ROOT/'bindings/terrain'
    # Reuse the same point-to-projected-polyline distance used by terrain QA.
    source = importlib.util.spec_from_file_location('terrain_edges',terrain_dir/'check_frames.py')
    edges=importlib.util.module_from_spec(source); source.loader.exec_module(edges)
    locks=json.loads((terrain_dir/'frame-datum-lock.json').read_bytes())
    marks=(terrain_dir/'frame-edges.json').read_bytes()
    assert hashlib.sha256(marks).hexdigest()==locks['mark_sha256']
    s=next(c for c in json.loads(marks)['cases'] if c['id']=='dingxin-avenue-grade')
    c=(ROOT/'bindings/cameras'/(s['camera']+'.json')).read_bytes()
    lock=locks['cameras'][s['camera']]
    assert hashlib.sha256(c).hexdigest()==lock['camera_sha256']
    cam=json.loads(c);cam['position'][2]+=lock['camera_z_shift_m']
    l=load_layers(ROOT);o=origin_of(l);local=lambda g:project_local(g,o)
    area=local(shape(l['campuses'][0]['geometry'])).buffer(250)
    terrain,_=mapped_terrain(ROOT/'map',l,local,area)
    g=local(shape(next(f['geometry'] for f in l[s['layer']] if f['properties']['id']==s['target'])))
    a,b=s['vertices_inclusive'];points=list(g.coords)[a:b+1]
    xy=[]
    for start,end in zip(points,points[1:]):
        xy.extend(terrain.edge_points(LineString([start,end]))[:-1])
    xy.append(points[-1])
    obs=np.array(s['observed_px'])
    result={'witness':s['id'],'camera':s['camera'],'camera_sha256':lock['camera_sha256'],
            'marks_sha256':locks['mark_sha256'],'picked_points':len(obs)}
    for name,lift in [('old',s['offset_m']),('physical',0.)]:
        uv,depth=_project(cam,[[x,y,terrain.ground(x,y)+lift] for x,y in xy])
        assert min(depth)>0
        result[name]={'surface_lift_m':lift,**edges.errors(obs,uv)}
    return result


if __name__=='__main__':
    print(json.dumps(reproject(),indent=2))
