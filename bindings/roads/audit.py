"""Compare named author-line stations to the supplied OSM reference, offline.

This is a cartographic cross-check, not a survey of heights, widths, camber or
accessibility. Only map/layers is used for compilation; do not overlay OSM
again or substitute an artificial route to get a smaller distance.
"""
from __future__ import annotations

from collections import Counter
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

from shapely import STRtree, line_merge, union_all
from shapely.geometry import LineString, shape

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.map.authored import project_local, load_layers, origin_of


def report(root):
    layers=load_layers(root); origin=origin_of(layers)
    source=root/'observations/providers/osm/仙林/raw.json'
    data=json.loads(source.read_bytes()); ways=[]
    for w in data['elements']:
        if w['type']!='way' or not w.get('tags',{}).get('highway') or not w.get('geometry'):
            continue
        line=LineString([(p['lon'],p['lat']) for p in w['geometry']])
        ways.append((w['tags'],project_local(line,origin)))
    author=layers['ways']
    named=[project_local(shape(f['geometry']),origin) for f in author if f['properties'].get('name')=='鼎新大道']
    merged=line_merge(union_all(named))
    edges=[merged] if merged.geom_type=='LineString' else list(merged.geoms)
    # The line merger retains branches; sample every <=5 metres on each
    # unique published alignment. This is not one route and not a matcher.
    stations=[]
    for line in edges:
        n=max(1,math.ceil(line.length/5.))
        stations.extend(line.interpolate(i/n,normalized=True) for i in range(n+1))
    def check(lines):
        if not lines:return None
        tree=STRtree(lines);es=sorted(lines[tree.nearest(p)].distance(p) for p in stations)
        return {'sample_points':len(es),'median_m':round(es[len(es)//2],3),
                'p95_m':round(es[math.ceil(.95*len(es))-1],3),'max_m':round(es[-1],3),
                'within_0_5_m':sum(d<=.5 for d in es),'within_5_m':sum(d<=5. for d in es)}
    return {'projection':'EPSG:32650','local_origin_m':origin,
            'raw_snapshot_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
            'snapshot_timestamp':data['osm3s']['timestamp_osm_base'],
            'osm_highways':len(ways),'osm_highways_with_width':sum('width' in tags for tags,_ in ways),
            'author_way_count':len(author),'author_named_axis_count':len(named),
            'unique_named_axis_geometry_m':round(merged.length,2),
            'axis_to_nearest_same_name_osm':check([l for tags,l in ways if tags.get('name')=='鼎新大道']),
            'axis_to_nearest_any_osm_highway':check([l for _,l in ways]),
            'author_classes':dict(sorted(Counter(f['properties']['kind'] for f in author).items())),
            'interpretation':'An independently surveyed roadbed or sidewalk width/grade is not available here. Coincidence with OSM can reflect shared source; distance to any nearby parallel road is not proof of identity.'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=ROOT);a=p.parse_args()
    print(json.dumps(report(a.root),indent=2,ensure_ascii=False))
