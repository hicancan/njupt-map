"""Independent source-key/geometry replay and transmitted bark-instances change.
It does not trust the author's match reports for IoU, distances or material counts.
"""
from argparse import ArgumentParser
from pathlib import Path
import hashlib,json,math
from collections import Counter
from pyproj import Transformer
from shapely.geometry import shape,LineString,Polygon
from shapely.ops import polygonize_full,transform
from shapely import union_all
from twinview_compile.pack import load_pack,read_packed_section

def read(p):return json.loads(p.read_bytes())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def trees(path):
 m,b=load_pack(path);pal=read_packed_section(b,m['palette'])[0]; out=set()
 for seg in m['chunks']:
  mesh,_,_,ii=read_packed_section(b,seg)
  for item in ii:
   n=item[7];mat=(pal[n] if n<len(pal) else mesh[n-len(pal)])[5]
   if m['materials'][mat]['id']=='bark':
    assert (item[0],item[1]) not in out
    out.add((item[0],item[1]))
 return out

def check(old,source,before,after):
 obs=read(source/'bindings/land-cover/osm-matches.json');sources={}
 for p,sha in obs['sources'].items():
  assert digest(source/p)==sha
  raw=read(source/p)
  if 'elements' in raw: sources[p]={(r['type'],r['id']):r for r in raw['elements']}
  else: sources[p]={('way',r['properties']['way']):{'checked_shape': r['geometry'],**r['properties']} for r in raw['features']}
 proj=Transformer.from_crs(4326,32650,always_xy=True).transform; result={}; classed=0
 for kind,recs in obs['matches'].items():
  l=lambda root:{f['properties']['id']:f for f in read(root/'map/layers'/f'{kind}.geojson')['features']}
  a,b=l(old),l(source); assert a.keys()==b.keys()
  assert len({r['map_id'] for r in recs})==len(recs);keys={r['map_id'] for r in recs}
  for k in a:
   assert a[k]['geometry']==b[k]['geometry'],k
   assert a[k]['properties']=={pk:v for pk,v in b[k]['properties'].items() if pk!='cover'},k
   assert ('cover'in b[k]['properties'])==(k in keys)
  ious=[]; diffs=[]; cover=Counter()
  for r in recs:
   s=sources[r['source']];typ,i=r['osm'].split('/'); c=s[typ,int(i)]; tags=c['tags'];assert c['version']==r['version']
   if kind=='waters':
    assert tags.get('natural')=='water'; desc=tags.get('water','water')
    if desc not in ('lake','basin','pond'):desc='water'
   else:
    desc=tags.get('landuse') or tags.get('natural')
    desc={'grass':'grass','meadow':'meadow','forest':'woodland','wood':'woodland','scrub':'scrub'}[desc]
   assert desc==b[r['map_id']]['properties']['cover']==r['cover'];cover[desc]+=1
   def ring(w):
    if 'nodes' in w and all(('node',j) in s for j in w['nodes']):return LineString(proj(s['node',j]['lon'],s['node',j]['lat']) for j in w['nodes'])
    coords=w['geometry']
    if 'nodes' in w: assert len(coords)==len(w['nodes'])
    return LineString(proj(v['lon'],v['lat']) for v in coords)
   if 'checked_shape' in c:
    assert c['url'].startswith('https://api.openstreetmap.org/api/0.6/way/') and len(c['response_sha256'])==64
    ref=transform(proj,shape(c['checked_shape']))
   elif typ=='way':
    geom=ring(c);assert geom.is_ring;ref=Polygon(geom)
   else:
    members=c['members']; assert all(m['type']=='way' and m['role'] in ('inner','outer') for m in members)
    groups={}
    for role in ('inner','outer'):
     p,*bad=polygonize_full([ring(s['way',m['ref']] if ('way',m['ref']) in s else m) for m in members if m['role']==role]);assert all(x.is_empty for x in bad)
     groups[role]=union_all(p.geoms)
    assert groups['outer'].covers(groups['inner']) or groups['inner'].is_empty
    ref=groups['outer'].difference(groups['inner'])
   target=transform(proj,shape(b[r['map_id']]['geometry']))
   # OSM multipart areas may map to separate published polygons; require an entire component, not partial clipping.
   rows=[(target.intersection(poly).area / target.union(poly).area,target.boundary.hausdorff_distance(poly.boundary)) for poly in getattr(ref,'geoms',[ref])]
   iou,haus=max(rows);assert iou>=.99 and haus<=.15
   assert abs(iou-r['iou'])<1e-8 and abs(haus-r['boundary_hausdorff_m'])<5.1e-7
   ious.append(iou);diffs.append(haus)
  classed+=len(recs);result[kind]={'untouched_geometry_and_other_props':len(a),'physically_classified':len(recs),'classes':dict(cover),'worst_iou':min(ious),'worst_boundary_m':max(diffs)}
 x,y=trees(before),trees(after);result['transmitted_bark_unique_xy']={'before':len(x),'after':len(y),'same_xy':len(x&y),'dropped_xy':len(x-y),'added_xy':len(y-x)}
 result['original_osm_digest_count']=len(sources);result['proofs']=classed
 return result
if __name__=='__main__':
 p=ArgumentParser();[p.add_argument(k,type=Path) for k in ['baseline_map','candidate_map','baseline_pack','candidate_pack']];a=p.parse_args()
 print(json.dumps(check(a.baseline_map,a.candidate_map,a.baseline_pack,a.candidate_pack),ensure_ascii=False,indent=2))
