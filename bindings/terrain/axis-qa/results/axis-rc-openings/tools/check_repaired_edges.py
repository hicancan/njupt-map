"""Independent geometry on the two published graph edges in the RC failure."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from pyproj import Transformer
from shapely import LineString, Point, Polygon
from shapely.geometry import shape
from shapely.ops import transform


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def audit(before, after, map_root, source, old_script):
    old,new,ref,strict_route=[json.loads(p.read_bytes()) for p in (before,after,source,old_script)]
    proj=Transformer.from_crs(4326,32650,always_xy=True)
    unproj=Transformer.from_crs(32650,4326,always_xy=True)
    ox,oy=ref['computed']['campus_utm50_origin_xy_m']
    def local(x,y,z=None):
        x,y=proj.transform(x,y); return x-ox,y-oy
    def geo(p):
        return list(unproj.transform(p.x+ox,p.y+oy))
    opening=transform(local,Polygon(*ref['opening']['coordinates']))
    forms=json.loads((map_root/'map/layers/building_forms.geojson').read_bytes())['features']
    solids={f['properties']['id']:transform(local,shape(f['geometry'])) for f in forms}
    roof=solids[ref['basis']['roof']]
    posts=solids[ref['basis']['supports']]
    source_keys=['flags','format','labels','landmarks','names']
    assert all(old[k]==new[k] for k in source_keys)

    def edge_key(g,row,s):
        u,v=[tuple(g['nodes'][i]) for i in row[:2]]
        trace=[tuple(p) for p in s]
        return (u,v,*row[2:],tuple(trace)) if u<v else (v,u,*row[2:],tuple(trace[::-1]))
    def edges(g):
        return Counter(edge_key(g,e,s) for e,s in zip(g['edges'],g['shapes'],strict=True))
    h0,h1=edges(old),edges(new)
    r0,r1=h0-h1,h1-h0
    off=[e for e in (*r0,*r1) if not LineString([local(*p) for p in e[-1]]).intersects(roof.buffer(.3))]
    unchanged=(not off)

    routes={}
    route_edges={}
    def pathdata(edge_indices,graph):
        p=[];d=0.
        for i in edge_indices:
            row=graph['edges'][i]
            s=graph['shapes'][i]
            if p:
                assert p[-1]==s[0], f'edge {i} does not share the original junction node'
            p.extend(s if not p else s[1:])
            d+=row[2]
        return p,d
    def emit(path,metres):
        return {'routes':[{'path':path,'distance_m':metres}]}
    def metric(v):
        l=LineString([local(*p) for p in v])
        clear=l.distance(posts)
        overlap=l.intersection(posts).length
        under=l.intersection(roof).length
        on=l.intersection(opening).length
        return {'computed_length_m':l.length,'centre_clearance_to_shafts_m':clear,
                'actor_edge_clearance_to_shafts_m':clear-.24,'inside_shaft_m':overlap,
                'under_hard_roof_m':under,'inside_declared_opening_m':on,
                'line_under_roof_outside_declared_polygon_m':l.intersection(roof.difference(opening)).length}
    def gate_edges(wire):
        selected=[]
        for i,(e,ps) in enumerate(zip(wire['edges'],wire['shapes'],strict=True)):
            if len(ps)<2 or not (e[3]&wire['flags']['walk']) or any(wire['nodes'][n][2]!=0 for n in e[:2]):
                continue
            loc=LineString([local(*p) for p in ps]); under=loc.intersection(roof)
            if under.length > 1e-8:
                selected.append({'edge':i, **metric(ps)})
        return selected
    ids=(85,86)
    for i in ids:
        assert old['edges'][i][:2]==new['edges'][i][:2]
        assert old['edges'][i][3:]==new['edges'][i][3:]
    assert old['nodes'][90]==new['nodes'][90] and old['nodes'][92]==new['nodes'][92]
    assert len(new['shapes'][85])>=2 and new['shapes'][85][-1]==new['shapes'][86][0]==new['nodes'][91][:2]
    assert len(old['shapes'][85])==2 and len(old['shapes'][86])==2
    for name,g in (('old',old),('new',new)):
        p,d=pathdata(ids,g)
        route_edges[name]=[metric(g['shapes'][i]) for i in ids]
        routes[name+'-85-86-south-north']=emit(p,d)
        routes[name+'-85-86-north-south']=emit(p[::-1],d)

    line=LineString([local(*p) for p in strict_route['points']])
    hit=line.intersection(posts)
    old_column_intervals=[]
    for j,part in enumerate(sorted(hit.geoms,key=lambda a:line.project(Point(a.coords[0])))):
        a,b=sorted(line.project(Point(c)) for c in part.coords)
        old_column_intervals.append([a,b])
        p=[geo(line.interpolate(a-1.)),geo(line.interpolate(b+1.))]
        for k,qs in (('south-north',p),('north-south',p[::-1])):
            routes[f'strict-old-column-{j+1}-{k}']=emit(qs,b-a+2.)
    assert len(old_column_intervals)==2
    assert unchanged, 'rewired edges outside the witnessed southern roof'
    return {'old_sha256':sha(before),'new_sha256':sha(after),'ledger_sha256':sha(source),
            'edge_content_changed_removed_added':[sum(r0.values()),sum(r1.values())],
            'all_edits_touch_gate_bounding_area':unchanged,
            'source_type': 'public route positions and directly encoded graph/2 edge shapes, not author-routed snapshots',
            'locked_old_script_sha256':sha(old_script),'old_column_ranges_in_fixed_route_m':old_column_intervals,
            'paired_graph_edges':[85,86], 'shared_node':91, 'edges':route_edges,
            'all_graph_walk_edges_under_southern_roof':{'old':gate_edges(old),'new':gate_edges(new)}},routes


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('before','after','map-root','source','old-script','output'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();j,rs=audit(a.before,a.after,a.map_root,a.source,a.old_script)
    a.output.mkdir(exist_ok=True,parents=True)
    for k,v in rs.items():(a.output/(k+'.json')).write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(j,ensure_ascii=False,indent=2))
