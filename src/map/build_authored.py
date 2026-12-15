from __future__ import annotations
import argparse, copy, json, re, shutil, sys
from collections import defaultdict, deque
from pathlib import Path
from typing import Any
from shapely.affinity import translate
from shapely.geometry import Point, shape
from shapely.validation import explain_validity
from shapely.ops import unary_union, transform
# Keep the existing direct-file entry point as well as python -m.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    __package__ = 'src.map'

from wayfind_graph import build_outdoor, nearest_node, routing_target_id, shortest_distances

from .authored import WGS_TO_M, M_TO_WGS, _local, origin_of
from .indoor_nav import compile_indoor, route_labels
from .passage_routes import load_structures, reconcile
from .place_levels import contained, resolved_place_parents, used_areas
from .storey_levels import derive_floors
from .preview import render_preview
from .vocabulary import CATEGORIES, STYLE_DEFAULTS, group, tier

ROOT=Path(__file__).resolve().parents[2]
AUTHOR=ROOT/'map'/'layers'
OUT=ROOT/'build'/'space'/'仙林'
OBS=ROOT/'observations'/'providers'/'amap'/'仙林'/'routes.jsonl'
WALK=1; BIKE=2

LAYER_NAMES=('building_forms','campuses','buildings','rooms','room_doors','floor_plates','cores','places','entrances','ways','greens','waters',
             'sports','surfaces','context_buildings','landscape_exclusions')
LAYER_KINDS={'campuses':'campus','buildings':'building','floors':'floor','rooms':'room','places':'place',
             'entrances':'entrance','greens':'greens','waters':'waters','sports':'sports',
             'surfaces':'surfaces','context_buildings':'context_buildings',
             'landscape_exclusions':'landscape_exclusions'}

def campus_of(layers):
    campus=layers['campuses'][0]
    return feature_id(campus),shape(campus['geometry'])

def dump(path:Path,value:Any):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n',encoding='utf-8',newline='\n')

def load_layer(name):
    p=AUTHOR/f'{name}.geojson'
    d=json.loads(p.read_text(encoding='utf-8'))
    if d.get('type')!='FeatureCollection': raise ValueError(f'{p} is not FeatureCollection')
    if name=='floors': raise ValueError('floors is derived from buildings.levels')
    for f in d['features']:
        props=f.get('properties') or {}
        if 'id' not in props or 'id' in f: raise ValueError(f'{p}: id must live only in properties')
        if f.get('id') is not None: raise ValueError(f'{p}: top-level id is not authored')
    return sorted(d['features'],key=lambda f:f['properties']['id'])

def feature_id(feature):
    return feature['properties']['id']

def build_network(ways, entrances, buildings, obstacles=(), entities=(), campus=None, gates=()):
    """Road-only legacy view reserved for the outdoor baseline and quality gate."""
    network, nodes_m, route_nodes_m = build_outdoor(
        ways, entrances, buildings, obstacles, to_metric=WGS_TO_M, entities=entities,
        campus=campus, gates=gates,
    )
    network['format'] = 'wayfind-graph/1'
    return network, nodes_m, route_nodes_m


def route_distance(route, network, nodes_m, distance_cache):
    c1, c2 = route.get('origin'), route.get('destination')
    if not c1 or not c2:
        return None
    n1 = nearest_node(c1, nodes_m, WGS_TO_M)
    n2 = nearest_node(c2, nodes_m, WGS_TO_M)
    mode = BIKE if route.get('mode') == 'bicycling' else WALK
    key = mode, n1
    if key not in distance_cache:
        distance_cache[key] = shortest_distances(network, n1, mode)
    return distance_cache[key].get(n2)


def route_gate(network,nodes_m):
    if not OBS.exists(): return {'status':'skipped','reason':'observations absent','samples':0,'failures':[]}
    rows=[json.loads(x) for x in OBS.read_text(encoding='utf-8').splitlines() if x]
    by_source={}; failures=[]; ratios=[]; distance_cache={}
    for r in rows:
        paths=((r.get('answer') or {}).get('route') or {}).get('paths') or []
        provider=float(paths[0].get('distance',0)) if paths else 0
        ours=route_distance(r,network,nodes_m,distance_cache)
        item={'mode':r.get('mode'),'origin':r.get('origin'),'destination':r.get('destination'),'provider_m':provider,'authored_m':round(ours,3) if ours is not None else None}
        if ours is None or provider<=0: item['status']='unreachable'; failures.append(item)
        else:
            ratio=ours/provider; item['ratio']=round(ratio,4); ratios.append(ratio)
            item['status']='ok' if ratio<=1.3 else 'over-limit'
            if ratio>1.3: failures.append(item)
        by_source.setdefault(r.get('mode'),[]).append(item)
    # Provider traces are provenance observations, not the authored map's
    # build contract.  Keep the comparison report for review, but never make
    # an external provider's route length block a deterministic local build.
    report={'status':'observed' if failures else 'observed_match','samples':len(rows),'failures':failures,
            'modes':{m:{'samples':len(v),'max_ratio':max((x.get('ratio',0) for x in v),default=0),
                       'median_ratio':sorted(x['ratio'] for x in v if 'ratio' in x)[len([x for x in v if 'ratio' in x])//2] if any('ratio' in x for x in v) else None} for m,v in sorted(by_source.items())}}
    return report

def check_geometry(features):
    errors=[]
    for f in features:
        g=shape(f['geometry']) if f.get('geometry') else None
        if g is not None and (g.is_empty or not g.is_valid): errors.append({'id':feature_id(f),'reason':explain_validity(g)})
    return errors

def authored_errors(layers):
    errors=[]
    byid={feature_id(f):f for fs in layers.values() for f in fs}
    buildings={feature_id(f):shape(f['geometry']) for f in layers['buildings'] if f.get('geometry')}
    seen_names=set()
    bad_suffix=re.compile(r'~\d+|\-\d+$')
    provider_qualifier=re.compile(r'\((?:[^)]*(?:校区|南邮店|暂停营业|南京邮电大学)[^)]*)\)')
    for f in layers['ways']:
        if f['properties'].get('kind')=='crossing' and any(b.contains(shape(f['geometry']).interpolate(.5,normalized=True)) for b in buildings.values()):
            errors.append({'id':feature_id(f),'reason':'crossing through a building'})
    for layer, fs in layers.items():
        for f in fs:
            text=feature_id(f)+' '+str(f.get('properties',{}).get('name',''))
            if '~' in text and layer not in {'rooms','room_doors'}: errors.append({'id':feature_id(f),'reason':'counter suffix'})
            if bad_suffix.search(feature_id(f)) and layer in {'buildings','places'}: errors.append({'id':feature_id(f),'reason':'trailing counter'})
            if provider_qualifier.search(text): errors.append({'id':feature_id(f),'reason':'provider qualifier'})
            if '未命名' in text or '暂停营业' in text: errors.append({'id':feature_id(f),'reason':'placeholder or closed entity'})
    for f in layers['buildings']:
        category=f['properties'].get('category')
        if category is not None and category not in CATEGORIES: errors.append({'id':feature_id(f),'reason':f'category outside vocabulary: {category}'})
    campus_id,campus=campus_of(layers); parents=contained(layers)
    try: resolved_place_parents(layers)
    except ValueError as e: errors.append({'id': 'place parent', 'reason':str(e)})
    for f in layers['places']:
        p=f['properties']; category=p.get('category'); point=shape(f['geometry'])
        if point.geom_type!='Point': errors.append({'id':feature_id(f),'reason':'a place is a point'})
        if category not in CATEGORIES: errors.append({'id':feature_id(f),'reason':f'category outside vocabulary: {category}'})
        within=f'{campus_id}/' if campus.covers(point) else '周边/'
        if not feature_id(f).startswith(within): errors.append({'id':feature_id(f),'reason':f'a place here is under {within}'})
        parent=parents.get(feature_id(f))
        if parent:
            key=(parent,p.get('name'))
            if key in seen_names: errors.append({'id':feature_id(f),'reason':'two places of one name in one building'})
            seen_names.add(key)
        if any(seg in CATEGORIES for seg in feature_id(f).split('/')[1:]): errors.append({'id':feature_id(f),'reason':'category segment in id'})
    return errors

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--output',type=Path,default=OUT)
    ap.add_argument('--indoor-audit',type=Path,help='optional authoring receipt; not part of the space package')
    args=ap.parse_args(); out=args.output
    out.mkdir(parents=True, exist_ok=True)
    (out/'places.json').unlink(missing_ok=True)
    shutil.rmtree(out/'entities', ignore_errors=True)
    layers={n:load_layer(n) for n in LAYER_NAMES}
    layers['floors']=derive_floors(layers['buildings'])
    all_features=[f for fs in layers.values() for f in fs]; ids=[feature_id(f) for f in all_features]
    id_errors=[]; seen=set()
    for i in ids:
        if i in seen:id_errors.append(i)
        seen.add(i)
    byid={feature_id(f):f for f in all_features}
    parent_errors=[]
    for f in layers['rooms']+layers['room_doors']+layers['floor_plates']+layers['cores']+layers['entrances']:
        p=f['properties'].get('parent')
        if p and p not in byid: parent_errors.append({'id':feature_id(f),'parent':p})
    geom_errors=[e for fs in layers.values() for e in check_geometry(fs)]
    authored_name_errors=authored_errors(layers)
    entity_features=[]; place_parents=resolved_place_parents(layers)
    for layer in ('campuses','buildings','floors','rooms','places','entrances'):
        for feature in layers[layer]:
            routed=copy.deepcopy(feature)
            routed['properties']=dict(routed.get('properties') or {})
            routed['properties']['kind']=LAYER_KINDS[layer]
            if layer=='places' and feature_id(feature) in place_parents: routed['properties']['parent']=place_parents[feature_id(feature)]
            entity_features.append(routed)
    areas = []
    for f in used_areas(layers).values():
        f=copy.deepcopy(f)
        f['properties']['kind']='area'
        f['properties']['parent']=feature_id(layers['campuses'][0])
        areas.append(f)
    entity_features += areas
    routing_entities={feature_id(f):f for f in entity_features}
    outdoor,_,route_nodes_m=build_network(
        layers['ways'],layers['entrances'],layers['buildings'],
        [f['geometry'] for f in layers['buildings']+layers['waters']],
        # A floor-specific interior meeting point is not a street landmark.
        # Keep the address marker for a street-level venue. Interior delivery
        # still sees the full entity list and the original parent chain.
        entities=[f for f in entity_features if not (
            f['properties'].get('kind') == 'place'
            and 'corridor_arrivals' in f['properties']
            and f['properties']['parent'].rsplit('/',1)[-1] != '1')],
        campus=shape(layers['campuses'][0]['geometry']),
        gates=[f['geometry']['coordinates'] for f in layers['places'] if f['properties'].get('name') in ('东门','西门','南门','北门')],
    )
    structures = load_structures(AUTHOR/'structure_openings.geojson',
                                 layers['buildings'] + layers['building_forms'], WGS_TO_M)
    passage_audit = None
    if structures:
        from shapely.prepared import prep
        from twinview_compile.terrain_physics import terrain_support
        from ..twin.ground import mapped_terrain
        origin = origin_of(layers)
        local = lambda geom: _local(geom, origin)
        area = local(shape(layers['campuses'][0]['geometry'])).buffer(250.)
        # The road world is reproducible from map/ alone, just like indoor
        # grade. The physical compiler rechecks the actual assembled package.
        terrain, waters = mapped_terrain(ROOT/'map', layers, local, area)
        domain, _, wet = terrain_support(terrain, area, waters, authored_water=[
            local(shape(f['geometry'])) for f in layers['waters']
        ])
        dry_area = domain.difference(wet)
        dry = prep(dry_area)

        def support_at(x, y):
            xy = (x - origin[0], y - origin[1])
            return terrain.ground(*xy) if dry.covers(Point(xy)) else None

        outdoor, passage_audit = reconcile(outdoor, structures, project=WGS_TO_M, unproject=M_TO_WGS,
                                           support_at=support_at,
                                           support_area=translate(dry_area, xoff=origin[0], yoff=origin[1]))
        # Routing itself snaps to live edges. The observation comparator
        # snaps to vertices, so exclude old isolated terminal coordinates
        # rather than incorrectly measuring routes to a closed segment.
        active = {n for a, b, _, flags, _ in outdoor['edges'] if flags & (WALK | BIKE) for n in (a, b)}
        route_nodes_m = {i: WGS_TO_M(*outdoor['nodes'][i]) for i in sorted(active)}
    reachable={}
    for mode,name in ((WALK,'walking'),(BIKE,'bicycling')):
        seen=set(); q=deque([0])
        adj=defaultdict(list)
        for a,b,_,flags,_ in outdoor['edges']:
            if flags&mode: adj[a].append(b);adj[b].append(a)
        while q:
            x=q.popleft()
            if x in seen:continue
            seen.add(x);q.extend(y for y in adj[x] if y not in seen)
        missing=[feature_id(f) for f in layers['entrances'] if outdoor['entrances'][feature_id(f)] not in seen]
        reachable[name]={'nodes':len(seen),'missing_entrances':missing}
        if missing: raise ValueError(f'{name} unreachable entrances: {missing[:3]}')
    gate=route_gate(outdoor,route_nodes_m)
    if OBS.exists():
        dump(ROOT/'bindings'/'route-gates.json',gate)
    network, indoor_qa = compile_indoor(outdoor, layers, ROOT/'map')
    network['labels'] = route_labels(network, routing_entities)
    if args.indoor_audit:
        dump(args.indoor_audit,indoor_qa)
    reachable_rooms=set(network['room_targets'])
    # Derived places/entities: map only.
    places=[]; parents=place_parents
    entity_layers=(('campuses','campus'),('buildings','building'),('floors','floor'),('rooms','room'),('places','place'))
    for layer,kind in entity_layers:
      for f in layers[layer]:
        p=f['properties']; category=p.get('category')
        item={'id':feature_id(f),'kind':kind,'name':p.get('name'),'parent':parents.get(feature_id(f),p.get('parent')),
                                  'level':p.get('level'),'title':p.get('title'),'floor_sector':p.get('floor_sector'),
                                  'outline_hint':p.get('outline_hint'),'position_scope':p.get('position_scope'),'site_scope':p.get('site_scope'),
                                  'category':category,
                                  'group':group(category) if category else None,'tier':tier(category) if category else None,'aliases':p.get('aliases'),
                                  'geometry':None if kind=='floor' else f.get('geometry')}
        target=feature_id(f)
        is_indoor_place = kind == 'place' and 'corridor_arrivals' in p and target in network['targets']
        if target not in reachable_rooms and not is_indoor_place:
            target=routing_target_id(target,routing_entities)
        item['routing']={'type':'target','id':target}
        places.append({k:v for k,v in item.items() if v is not None})
    for f in areas:
        p=f['properties']
        places.append({'id':p['id'],'kind':'area','name':p['name'],'parent':p['parent'],
                       'geometry':f['geometry'],'routing':{'type':'target','id':p['id']}})
    entities=sorted(places,key=lambda x:x['id'])
    # Authored basemap is a deterministic view of authored layers only.
    rendered_ways=[f for f in layers['ways'] if f['properties'].get('kind')!='crossing' and f['properties'].get('render',True)]
    def materialize(layer, feature):
        out=copy.deepcopy(feature); p=out['properties']; kind=LAYER_KINDS.get(layer)
        if kind and 'kind' not in p: p['kind']=kind
        if layer=='places':
            p.pop('corridor_arrivals',None)  # only validated targets, not author inputs, go to clients
        if layer=='buildings':
            p.pop('storey_heights_m',None)  # vertical author input, not a tile property
        if layer=='buildings' and 'style_hint' not in p:
            default=STYLE_DEFAULTS.get(p.get('category'))
            if default: p['style_hint']=default
        if layer=='ways':
            p.setdefault('walk',True); p.setdefault('bike',True); p.setdefault('steps',False)
        if layer in {'buildings','places'} and p.get('category'):
            p['group']=group(p['category']); p['tier']=tier(p['category'])
        if layer in {'buildings','places','waters','sports','context_buildings','ways','greens','surfaces'} and p.get('name'):
            p.setdefault('label',p['name'])
        return out
    rendered_ways=[materialize('ways',f) for f in rendered_ways]
    base=[materialize(layer,f) for layer,fs in (
        ('campuses',layers['campuses']),('buildings',layers['buildings']),('greens',layers['greens']),
        ('waters',layers['waters']),('sports',layers['sports']),('surfaces',layers['surfaces']),
        ('context_buildings',layers['context_buildings']),('places',layers['places'])) for f in fs]+rendered_ways
    for f in base: f.pop('id',None)
    base=sorted(base,key=feature_id)
    # The source way id is an authoring aid repeated on every segment; topology
    # clients only need endpoints, distance and modal flags.
    dump(out/'entities.json',entities); dump(out/'network.json',network)
    # Indoor shape of each floor: what is floor, and where the stairs, lifts and toilets are.
    indoor={}
    for f in layers['floor_plates']: indoor.setdefault(f['properties']['parent'],{'cores':[]})['plate']=f['geometry']
    for f in layers['cores']: indoor.setdefault(f['properties']['parent'],{'cores':[]})['cores'].append({'kind':f['properties']['kind'],'geometry':f['geometry']})
    dump(out/'indoor.json',indoor)
    dump(out/'basemap.geojson',{'type':'FeatureCollection','name':'authored-basemap','features':base})
    def one_label(features):
        # Many pieces can share a name; the largest speaks for them.
        largest={}
        for feature in features:
            name=feature['properties'].get('label')
            if name:
                area=transform(WGS_TO_M,shape(feature['geometry'])).area
                if area>largest.get(name,(0,))[0]: largest[name]=(area,feature['properties']['id'])
        keep={item[1] for item in largest.values()}
        for feature in features:
            if feature['properties'].get('label') and feature['properties']['id'] not in keep: feature['properties'].pop('label')
        return features
    preview_layers={'campus':[materialize('campuses',f) for f in layers['campuses']],
                 'buildings':[materialize('buildings',f) for f in layers['buildings']],
                 'ways':rendered_ways,
                 'greens':one_label([materialize('greens',f) for f in layers['greens']]),
                 'waters':one_label([materialize('waters',f) for f in layers['waters']]),
                 'sports':one_label([materialize('sports',f) for f in layers['sports']]),
                 'surfaces':one_label([materialize('surfaces',f) for f in layers['surfaces']]),
                 'context_buildings':one_label([materialize('context_buildings',f) for f in layers['context_buildings']]),
                 'places':[materialize('places',f) for f in layers['places']],
                 'building_forms':layers['building_forms']}
    preview=render_preview(out/'basemap-preview.png',preview_layers)
    campus_geom=shape(layers['campuses'][0]['geometry'])
    context=unary_union([shape(f['geometry']) for fs in preview_layers.values() for f in fs if f.get('geometry')])
    cb=transform(WGS_TO_M,campus_geom).bounds; xb=transform(WGS_TO_M,context).bounds
    margins=[cb[0]-xb[0],cb[1]-xb[1],xb[2]-cb[2],xb[3]-cb[3]]
    context_ok=min(margins)>=300
    entity_ids={item['id'] for item in entities}
    missing_targets=sorted({item['routing']['id'] for item in entities}-set(network['targets']))
    invalid_targets=sorted(item['id'] for item in entities if item['routing']['id'] not in entity_ids)
    checks={'passed':not(id_errors or parent_errors or geom_errors or authored_name_errors or not context_ok or missing_targets or invalid_targets),'id_uniqueness':{'passed':not id_errors,'duplicates':id_errors},
            'geometry_validity':{'passed':not geom_errors,'errors':geom_errors},'parent_chains':{'passed':not parent_errors,'errors':parent_errors},'authored_invariants':{'passed':not authored_name_errors,'errors':authored_name_errors},
            'routing_targets':{'passed':not (missing_targets or invalid_targets),'missing':missing_targets,'invalid':invalid_targets},
            'reachability':reachable,'route_gate':gate,'indoor_routing':indoor_qa['summary'],'counts':{k:len(v) for k,v in layers.items()},
            'basemap_context':{'passed':context_ok,'margins_m':[round(x,1) for x in margins],
                               'network_only_crossings':len(layers['ways'])-len(rendered_ways),'rendered_crossings':0,
                               'preview':preview},
            'artifacts':{'entities':str(out/'entities.json'),'network':str(out/'network.json'),
                         'basemap_geojson':str(out/'basemap.geojson'),
                         'basemap_preview':str(out/'basemap-preview.png')}}
    if passage_audit is not None:
        checks['structure_openings'] = passage_audit
    dump(out/'checks.json',checks)
    if not checks['passed']: raise SystemExit(1)
    print(json.dumps({'output':str(out),'counts':checks['counts'],'route_gate':gate['status']},ensure_ascii=False))
if __name__=='__main__': main()









