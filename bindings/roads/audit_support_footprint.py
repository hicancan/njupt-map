"""Locate source-boundary rounding residuals (not interior support cracks).

Pass the compiled directory, exact unquantized support-domain WKB captured by
twinview tests/physical-support-source.py, and a paired wayfind route JSON.
The second comparison against actual source-layer rings is a diagnosis, not
an alternative authored heightfield. This never edits the input or a route.
"""
from pathlib import Path
import numpy as np,sys,json,math,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import shapely as s
from shapely.geometry import Point,LineString,Polygon,shape
from src.map.authored import ROOT,project_local,load_layers,origin_of
from twinview_compile.pack import load_pack,read_packed_section
from twinview_compile.regional_water import water_contour
root=Path(sys.argv[1]);raw=s.from_wkb(Path(sys.argv[2]).read_bytes());m,b=load_pack(root);ms,v,ix,objects=read_packed_section(b,m['eager'])
parts=[]
for tx,ty,tz,*more in objects:
 *_,k,bi,ri,flags,_=more
 if flags!=4:continue
 off,n,i,nn,step,*_=ms[k-m['palette']['count']]
 xy=v['p'][off:off+n,:2].astype(np.float64)*step+[tx,ty]
 parts.append(s.coverage_union_all(s.polygons(xy[ix[i:i+nn].reshape(-1,3)])))
real=s.union_all(parts);bm=real.boundary;src=raw.boundary
lay=load_layers(ROOT);o=origin_of(lay);pr=lambda g:project_local(g,o)
grade=json.loads((ROOT/'map/terrain-grade.json').read_bytes());aw=s.union_all([pr(shape(f['geometry'])) for f in lay['waters']]);w=s.union_all([water_contour(pr(shape(f['geometry'])),retaining=f['properties']['id'] in grade.get('lake_relief',{})) for f in lay['waters']]);wet=w.union(aw)
features=[]
for layer in ('buildings','waters','context_buildings'):
  for f in lay[layer]:
    g=pr(shape(f['geometry']));features.append((f['properties']['id'],layer,g.boundary))
names=[(id,kind)for id,kind,g in features];groups=[g for _,_,g in features];tree=s.STRtree(groups)
route=json.loads(Path(sys.argv[3]).read_bytes())['routes'][0]['geometry'];line=pr(LineString(route));dist=math.sqrt(2)/256+1e-6; stats={'pack_sha256':hashlib.sha256(b).hexdigest(),'source_domain_sha256':hashlib.sha256(Path(sys.argv[2]).read_bytes()).hexdigest(),'route_sha256':hashlib.sha256(Path(sys.argv[3]).read_bytes()).hexdigest()}
for role,g in [('missing',raw.buffer(-dist).difference(real)),('extra',real.difference(raw.buffer(dist)))]:
 rows=[]
 for f in s.get_parts(g):
    if f.area<1e-11:continue
    at=f.representative_point(); idx=tree.nearest(at); id,kind=names[idx]; dd=at.distance(groups[idx])
    rows.append({'area_m2':f.area,'x':at.x,'y':at.y,'nearest_registered_boundary':[kind,id,dd],
        'route_dist_m':f.distance(line)})
 per={}
 for r in rows:
    k,_,near=r['nearest_registered_boundary'];group=k if near<.10 else 'other structural boundary'
    per[group]=per.get(group,0)+r['area_m2']
 minr=min(r['route_dist_m'] for r in rows)
 stats[role]={'polygon_count':len(rows),'area_m2':g.area,'nearest_source_class_area_m2':per,
               'hits_route_centerline_m':g.intersection(line).length,'nearest_route_distance_m':minr,
               'intersect_route_body_r24cm_m2':g.intersection(line.buffer(.24)).area,
               'overlap_with_deep_water':{'inside_original_water_5cm_m2':g.intersection(aw.buffer(-.05)).area,
               'inside_compiled_water_5cm_m2':g.intersection(w.buffer(-.05)).area},
               'erosion_by_5mm_m2':g.buffer(-.005).area,'erosion_by_1cm_m2':g.buffer(-.01).area,
               'largest_components':sorted(rows,key=lambda x:-x['area_m2'])[:6]}
# Identify the origins of the apparent boundary Hausdorff tails. Check whether
# these are a materially missing two-dimensional walkable/wet/solid cavity.
for role,a,b in [('source_to_pack',src,bm),('pack_to_source',bm,src)]:
 seg=list(s.get_parts(b));t=s.STRtree(seg);pp=s.get_coordinates(a);qs=s.points(pp);ds=s.distance(qs,np.take(seg,t.nearest(qs)));ii=np.argsort(ds)[-5:][::-1]
 rows=[]
 for j in ii:
  q=qs[j];idx=tree.nearest(q);name,layer=names[idx];r=.25;disk=q.buffer(r)
  diff=raw.intersection(disk).symmetric_difference(real.intersection(disk))
  rows.append({'xy':list(q.coords[0]),'distance_boundary_m':ds[j],'nearest_raw_feature':[layer,name,q.distance(groups[idx])],
      'source_supported_local_25cm_disk_m2':raw.intersection(disk).area,'packed_supported_local_25cm_disk_m2':real.intersection(disk).area,'symdiff_inside_25cm_disk_m2':diff.area})
 stats[role]=rows
print(json.dumps(stats,ensure_ascii=False,indent=2))
