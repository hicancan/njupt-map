"""Build a reproducible exterior-evidence index. Each row refers to authored IDs."""
import argparse
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path


def load(p):
    return json.loads(p.read_bytes())


# Human-checked temporal windows. A single named campus in a title is insufficient.
# (seconds, role, audited building/group labels). A group never identifies a numbered dorm.
MANUAL = {
 'BV1pRj3zAEXG': [(36,'exterior','图书馆')],
 'BV1934y1g7zT': [(37,'exterior','图书馆'),(150,'exterior','材料科学与工程学院-新大楼'),(201,'exterior','北区运动场'),(252,'construction','新体育馆'),(310,'group','大学生活动中心|青春剧场'),(316,'family','宿舍')],
 'BV1aj411m7PU': [(99,'exterior','图书馆')],
 'BV1S3411H7VX': [(187,'exterior','图书馆'),(128,'context','文科楼'),(80,'family','宿舍')],
 'BV1bN41177FV': [(160,'context','图书馆')],
 'BV1jD4y1z7Zu': [(2330,'exterior','北门'),(2400,'exterior','计算机学院、软件学院、网络空间安全学院'),(2478,'partial','文科楼'),(1820,'exterior','三食堂'),(2250,'exterior','北区运动场'),(2190,'exterior','体育馆(旧馆)'),(2211,'exterior','体育馆(旧馆)')],
 'BV1Y2XvBpE86': [(2,'exterior','二食堂')],
 'BV1PqDQB2Epk': [(126,'group','三食堂|荷苑|桂苑|柳苑|李苑|桃苑'),(154,'context','北门|新体育馆|材料科学与工程学院-新大楼'),(158,'group','樱苑|青教公寓'),(79,'context','一食堂')],
 'BV118QgBPEMk': [(12,'construction','南四食堂|K组团')],
 'BV1KG3v6gEUY': [(33,'group','K组团')],
 'BV1TL4y1a7nJ': [(100,'exterior','一食堂')],
 'BV1wh411z7pw': [(22,'exterior','体育馆(旧馆)')]
}
EXTRA={'东门':'Z2','南门':'Z2','西门':'Z2','北门':'Z2','学生事务服务中心':'Z3','北区运动场':'Z4','南区运动场':'Z4','战邮广场':'context','门诊部':'Z3','兰苑':'Z5','鼎山':'Z1'}
def zone(k,c):
    return ('Z5' if c=='宿舍' else 'Z1' if c=='图书馆' else 'Z2' if c=='学院' or k=='文科楼' else 'Z4' if c=='体育' else 'hero' if k in ('教1','教2','教3','教4','教5','特大教室','圆楼','行政楼') else 'Z3' if c in ('设施','食堂','场馆') else 'unassigned')
def norm(s):
    return unicodedata.normalize('NFKC',s)
def main(root):
    root=Path(root)
    browse=root/'bindings/campus-exterior'
    browse.mkdir(parents=True,exist_ok=True)
    cat=load(root/'observations/catalog.json')['sources']
    ids=load(root/'bindings/ids.json')
    old={v['legacy_asset_id']:norm(v['map_id']) for v in ids if v.get('legacy_asset_id')}
    grouped=defaultdict(list)
    for b in load(root/'bindings/assets.json')['bindings']:
        entities = {item['target']['entity_id'] for item in b['assertions']
                    if item.get('target', {}).get('entity_id')}
        if b['asset_id'] in old:
            entities.add(old[b['asset_id']])
        for entity in entities:
            grouped[entity].append(b)
    buildings={i['properties']['id']:i['properties'].get('category') for i in load(root/'map/layers/buildings.geojson')['features']}
    xplaces={i['properties']['id'] for i in load(root/'map/layers/places.geojson')['features']}
    eplaces={'仙林/'+n:z for n,z in EXTRA.items() if '仙林/'+n in xplaces}
    by_id, all_refs = defaultdict(list),{}
    for file in sorted((root/'observations/annotations/video-review').glob('*.json')):
        d=load(file);v=file.stem
        src=cat[d['source_id']]
        for s in d['segments']:
            if s.get('campus')!='xianlin':continue
            local=s.get('space_type','')
            if any(t in local for t in ('indoor','interior','map_insert','graphic')):continue
            ex=s.get('eligibility','')
            if ex in ('excluded_other_campus','not_relevant'):continue
            linked=sorted(set(s.get('map_ids',[])) & ({norm(k) for k in buildings}|set(eplaces)))
            examined=[(t,role,labels.split('|')) for t,role,labels in MANUAL.get(v,[]) if s['start_seconds']<=t<s['end_seconds']]
            recorded=s.get('checked_exterior_frames', [])
            scoped=s.get('campus_exterior_roles', {})
            if any(k not in linked for k in scoped):
                raise ValueError(f'Exterior claim outside linked map objects: {s["id"]}')
            place_context=[]
            if "东门方向" in s.get("place_label",""):place_context.append(("仙林/东门","direction_only"))
            if "图书馆学生事务服务大厅" in s.get("place_label",""):place_context.append(("仙林/学生事务服务中心","historic_site_only"))
            if not examined and not linked and not place_context:continue
            key=f"{v}@{s['start_seconds']}"
            clip={'source_id':d['source_id'],'annotation_id':s['id'],'public_url':src.get('url'),'interval_s':[s['start_seconds'],s['end_seconds']],'location':s['place_label'],'eligibility':ex,'annotation_confidence':s.get('confidence'),'published':src.get('published_at'),'filming_date':src.get('photo_taken_at'),'map_ids':linked}
            if examined or recorded:
                clip['checked_frames']=sorted([dict(seconds=t,role=role,labels=names) for t,role,names in examined] + recorded,key=lambda r:r['seconds'])
            all_refs[key]=clip
            for k in linked:by_id[k].append([key,'prior_segment_link'])
            for k,role in [*place_context,*scoped.items()]:by_id[k].append([key,role])
            for _,role,labels in examined:
                for l in labels:
                    if l=='宿舍':matches=[b for b,c in buildings.items() if c=='宿舍' and not any(y.get('observation_group') in ('dormitory_ying','dormitory_k_and_canteen4') for y in grouped.get(b,[]))]
                    elif l=='K组团':matches=[b for b in buildings.keys() if re.fullmatch('仙林/建筑/20[1-6]',b)]
                    elif l.endswith('苑'):matches=[b for b in buildings if re.match('仙林/'+l+'[0-9]+栋',b)]
                    else:matches=['仙林/'+l]
                    for k in matches:by_id[norm(k)].append([key,role])
    entries={}
    for k in list(buildings)+list(eplaces):
        z=eplaces.get(k) or zone(k.split('/',1)[1],buildings[k])
        g=grouped.get(norm(k),[])
        refs=by_id.get(norm(k),[])
        refs=sorted({(k,l) for k,l in refs if not (l=='prior_segment_link' and any(r[0]==k and r[1]!='prior_segment_link' for r in refs))})
        ext=sorted(set(t for a in g for t in a['source_ids'] if t in cat and not (cat[t].get('platform')=='bilibili') and not t.startswith('bilibili-') and not t.startswith('plan-') and 'floor' not in t))
        entries[k]={'zone':z,'map_layer':'buildings' if k in buildings else 'places','known_binding_scope':sorted(set(a['reference_scope'] for a in g)), 'other_catalog_sources':ext,'clips':dict(refs)}
    record={'schema':'campus-exterior-references/1','purpose':'Exterior selection metadata, not pose, current appearance or dimensions. Source/camera pixels are not included.','clip_role':{'direction_only':'Camera points toward this gate. Its facade is not identified.','historic_site_only':'Historic service desk at library entrance; does not establish the current location or the standalone service building.','exterior':'Frame inspected: named external building or feature clearly visible; date applies only to publication.','partial':'Only a marked facade or local detail validated.','group':'Collective or roof group only, no single-building attribution.','family':'Shared typology only, never a numbered-building identification.','context':'Nearby relation or distant mass only.','construction':'Earlier construction or pre-handover; not the completed facade.','prior_segment_link':'Existing review link only, not a newly observed building facade.'},'catalog_map':entries,'clips':all_refs}
    (browse/'references.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n', encoding='utf-8', newline='\n')
    print(len(entries),len(all_refs),Counter(x['zone'] for x in entries.values()))
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=Path('.'));main(ap.parse_args().root)
