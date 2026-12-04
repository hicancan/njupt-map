"""Freeze the complete first authored 鼎新大道 pedestrian edge, not a convenient partial success."""
import argparse,json,sys
from pathlib import Path
from shapely.geometry import LineString,shape
from shapely.ops import transform
from pyproj import Transformer
p=argparse.ArgumentParser(description=__doc__);p.add_argument('route',type=Path);p.add_argument('map',type=Path);args=p.parse_args()
j=json.loads(args.route.read_bytes())['routes'][0];g=json.loads((args.map/'map/layers/ways.geojson').read_bytes());fs={f['properties']['id']:f for f in g['features']}
edge=fs['仙林/way/0457'];assert edge['properties']['name']=='鼎新大道' and edge['properties']['kind']=='pedestrian'
tr=Transformer.from_crs(4326,32650,always_xy=True).transform;c=j['path']; line=LineString([tr(*x['position']) for x in c[3:5]]);authored=transform(tr,shape(edge['geometry']))
assert line.hausdorff_distance(authored)<.04 and abs(j['geometry_offsets_m'][4]-65.423)<.01, 'changed path; freeze and disclose a new pair rather than silently moving the goal'
result={'routes':[{'path':c[:5],'distance_m':j['geometry_offsets_m'][4]}],'source_way':'仙林/way/0457','location_on_original_path':4,'original_destination':'仙林/图书馆','name':edge['properties']['name'],'hausdorff_to_source_way_m':line.hausdorff_distance(authored)}
json.dump(result,sys.stdout,ensure_ascii=False);print()
