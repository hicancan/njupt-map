"""Bounded dry-only one-height-per-bar feasibility against immutable physical anchors."""
import argparse
from collections import defaultdict
from statistics import median_low
from heapq import heapify, heappop, heappush
import json,math,sys,tarfile
from pathlib import Path

import numpy as np
from shapely import box, contains_xy, union_all
from shapely.geometry import LineString
import zstandard
from src.map.authored import load_layers,origin_of,project_local
from src.map.road_markings import authored_crossings
repo=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(repo/'experiments/campus-life'))
from inspect_routes import Scene

cli=argparse.ArgumentParser(description=__doc__)
cli.add_argument('pack',type=Path)
cli.add_argument('--receipt',type=Path,default=Path('build/wenyuan-stripe-feasibility.json'))
cli.add_argument('--trace',nargs=2,action='append',default=[],metavar=('NAME','TRACE_JSON'),
                 help='optional exact historical Playwright walk trace; may be repeated')
cli.add_argument('--setback',type=float,action='append',help='repeat to test different end insets')
cli.add_argument('--cad',type=Path,help='optional diagnostic boxes for one feasible design; not a release input')
args=cli.parse_args()
pack=args.pack
scene=Scene(pack)
with pack.open('rb') as raw,zstandard.ZstdDecompressor().stream_reader(raw) as z,tarfile.open(fileobj=z,mode='r|') as a:
 wanted={Path(m.name).name:json.load(a.extractfile(m)) for m in a if m.isfile() and
 m.name.endswith(('/mods/campus_life/tracks.json','/mods/campus/landmarks.json','/mods/campus/vegetation.json'))}
l=load_layers(repo,names=('campuses','places'));o=origin_of(l)
c,=authored_crossings(repo,l,lambda g:project_local(g,o))
m=union_all(c.stripes)
reserved=set()
d=wanted['landmarks.json']
for x,y,n in d['solid']+d.get('covered',[]):reserved.add((x,n))
for (x,y,n),_ in d['shaped']:reserved.add((x,n))
for s in d['subjects']:
 for part in s['parts']:
  x,y,n=part['pos'];reserved.add((x,n))
for x,y,n,*_ in wanted['vegetation.json']['anchors']:reserved.add((x,n))
print('reserved count',len(reserved),'track keys',wanted['tracks.json']['tracks'][0].keys())
ribbons=union_all([LineString([(x+.5,z+.5) for x,z in tr['xz']]).buffer(.45) for tr in wanted['tracks.json']['tracks']])

U=64
max_change=8

paths={}
for key,path in args.trace:
    pts=[(v['p']['x'],v['p']['z']) for v in json.loads(Path(path).read_bytes()) if 'p' in v]
    paths[key]=[pt for i,pt in enumerate(pts) if i==0 or math.dist(pt,pts[i-1])>1e-5]
paths['axis']=[(x-.5,z-.5) for x,z in c.axis.coords]
paths['east-ingress']=[(69,-827.5),(69,-889),(69,-899)]

def compare_paths(sample,planned,N):
    results={}
    for label,route in paths.items():
      line=LineString(route);stats=[];fails=[]
      for change in (False,True):
        cap=[];spread=[]
        for k in np.arange(0,line.length+.001,.095):
          c=line.interpolate(k)
          foot=[(math.floor((c.x+.5+dx)*N),math.floor((c.y+.5+dz)*N))
                for dx in (-.32,0,.32) for dz in (-.32,0,.32)]
          y=[planned.get(p,sample(p)[0]/U) if change else sample(p)[0]/U for p in foot]
          cap.append(max(y));spread.append(max(y)-min(y))
        d=np.abs(np.diff(cap))
        fails.append(set((int(i),'step') for i in np.nonzero(d>.125)[0])|{(i,'spread') for i,v in enumerate(spread) if v>.125})
        stats.append({'step':round(float(d.max()),6),'width':max(spread),
            'count_over_eighth':int(np.count_nonzero(d>.125))+sum(v>.125 for v in spread)})
      results[label]={'before_after':stats,'new_failures':sorted(fails[1]-fails[0]),'removed_failures':sorted(fails[0]-fails[1])}
    return results

def evaluate(N,radius,side_cap,setback=0.0):
 host=m.buffer(radius)
 xmin,zmin,xmax,zmax=host.bounds
 mode={}
 def sample(p):
  x,z=p;cx,cz=x//N,z//N
  if (cx,cz) not in mode:
   f,t,n=scene.cell(cx,cz);mode[cx,cz]=(int(round(f*U)),t=='asphalt' and not n and (cx,cz) not in reserved)
  return mode[cx,cz]
 def neighbor(p):
  x,z=p;return ((x-1,z),(x+1,z),(x,z-1),(x,z+1))
 def center(p):
  return ((p[0]+.5)/N,(p[1]+.5)/N)
 active={(x,z) for x in range(math.floor(xmin*N),math.ceil(xmax*N)) for z in range(math.floor(zmin*N),math.ceil(zmax*N))
         if sample((x,z))[1] and contains_xy(host,*center((x,z)))}
 pinned={p for p in active if ribbons.intersects(box(p[0]/N,p[1]/N,(p[0]+1)/N,(p[1]+1)/N))}
 valid_asphalt=union_all([box(x,z,x+1,z+1) for x in range(math.floor(xmin)-1,math.ceil(xmax)+1)
                          for z in range(math.floor(zmin)-1,math.ceil(zmax)+1) if sample((x*N,z*N))[1]])
 exact=[g.intersection(valid_asphalt.buffer(-setback,join_style='mitre')) for g in c.stripes]
 if any(g.is_empty or g.geom_type!='Polygon' for g in exact):
  return {'possible':False, 'reason':'disconnected visual bar', 'setback':setback,
          'bars_split':[i for i,g in enumerate(exact,1) if g.is_empty or g.geom_type!='Polygon']}
 bars=[]
 ancestry={}
 def leader(p):
  a=ancestry.get(p,p)
  if a==p:return p
  u=leader(a);ancestry[p]=u;return u
 for g in exact:
  x0,z0,x1,z1=g.bounds
  cells=[(x,z) for x in range(math.floor(x0*N),math.ceil(x1*N)) for z in range(math.floor(z0*N),math.ceil(z1*N))
         if (x,z) in active and g.intersection(box(x/N,z/N,(x+1)/N,(z+1)/N)).area>1e-9]
  assert cells
  a=leader(cells[0])
  for p in cells[1:]:
   d=leader(p)
   if d!=a:ancestry[d]=a
  bars.append(cells)
 groups=[leader(row[0]) for row in bars]
 painted=set().union(*map(set,bars))
 old_edge={p for p in active if any(not sample(q)[1] for q in neighbor(p))}
 steps=defaultdict(dict);bounds={}
 conflicts=[]
 for p in active:
  y,_=sample(p);u=leader(p)
  change=0 if p in pinned else max_change
  lo,hi=y-change,y+change
  for q in neighbor(p):
   y2,_=sample(q)
   if q not in active:
    # Do not increase inherited high grass shoulders/unchanged discontinuities.
    limit=max(U//8,abs(y-y2))
    lo=max(lo,y2-limit);hi=min(hi,y2+limit)
    continue
   v=leader(q)
   if v!=u:
    collar_old_edge=(p in old_edge or q in old_edge) and not ({p,q}&painted)
    cap=max(side_cap,abs(y-y2)) if collar_old_edge else side_cap
    steps[u][v]=min(steps[u].get(v,cap),cap)
  if u in bounds:
   oldlo,oldhi=bounds[u];lo=max(lo,oldlo);hi=min(hi,oldhi)
  bounds[u]=lo,hi
  if lo>hi:conflicts.append((p,u,lo,hi))
 info={'n':N,'radius':radius,'setback':setback,'max_inside_m':side_cap/U,'active_subcells':len(active),
       'fixed_life_route_contacts':len(pinned),'independent_paint_levels':len(set(groups)),
       'local_anchor_conflicts':len(conflicts),'min_kept_area_frac':round(min(q.area/g.area for g,q in zip(c.stripes,exact)),4),'total_kept_area_frac':round(sum(q.area for q in exact)/sum(g.area for g in c.stripes),4)}
 if conflicts:
  return info|{'possible':False,'witness':conflicts[:2]}
 def envelope(sign,seed=None):
  init={p:(hi if sign==1 else -lo) for p,(lo,hi) in bounds.items()} if seed is None else {k:sign*v for k,v in seed.items()}
  h=[(v,u) for u,v in init.items()]
  heapify(h)
  while h:
   v,u=heappop(h)
   if v!=init[u]:continue
   for other,cap in steps[u].items():
    if v+cap>=init[other]:continue
    init[other]=v+cap
    heappush(h,(v+cap,other))
  return init
 highs=envelope(1);lows=envelope(-1)
 bad=[p for p in bounds if -lows[p]>highs[p]]
 if bad:return info|{'possible':False,'infeasible_nodes':len(bad),'witness':bad[:2]}
 # Choose only the minimum of least-change competing envelope witnesses.
 by_group=defaultdict(list)
 for p in active:by_group[leader(p)].append(sample(p)[0])
 target={p:max(-lows[p],min(highs[p],median_low(ys))) for p,ys in by_group.items()}
 feasible=[{p:(highs[p]-lows[p])//2 for p in bounds},envelope(1,target),
           {p:-v for p,v in envelope(-1,target).items()}]
 def score(q):
    return sum(h!=q[p] for p,ys in by_group.items() for h in ys),sum(abs(h-q[p]) for p,ys in by_group.items() for h in ys)
 fixed=min(feasible,key=score)
 for v,h in fixed.items():
  assert bounds[v][0]<=h<=bounds[v][1] and all(abs(h-fixed[u])<=k for u,k in steps[v].items())
 diff={p:(fixed[leader(p)]-sample(p)[0])/U for p in active if fixed[leader(p)]!=sample(p)[0]}
 for p in pinned:assert p not in diff
 composed={p:fixed[leader(p)]/U for p in active}
 touched={(x//N,z//N) for x,z in diff}
 geometry=[]
 for x,z in sorted(touched):
  boxes=[]
  grid={(j,k): composed.get((x*N+j,z*N+k),sample((x*N+j,z*N+k))[0]/U) for j in range(N) for k in range(N)}
  while grid:
    a,b=min(grid);y=grid[a,b];r=a+1;s=b+1
    while grid.get((r,b))==y:r+=1
    while all(grid.get((j,s))==y for j in range(a,r)):s+=1
    for j in range(a,r):
     for k in range(b,s):del grid[j,k]
    boxes.append([a,b,r,s,round((y+16.5)*64)])
  geometry.append([x,z,boxes])
 # Diagnostic sparse integer estimate only: lookup tables, texture and runtime costs are excluded.
 blob=json.dumps(geometry,separators=(',',':')).encode('ascii')
 if args.cad:
  if len(args.setback or [.32])!=1:
   raise ValueError("one aperture/inset is required for a CAD fixture")
  args.cad.parent.mkdir(parents=True,exist_ok=True)
  args.cad.write_text(json.dumps({"schema":"diagnostic-wenyuan-cad/1","sha":scene.sha,
      "horizontal_ticks_per_m":N,"vertical_ticks_per_m":U,"datum_y_m":-16.5,"setback":setback,
      "columns":geometry},separators=(",",":"))+"\n",encoding="utf-8")
 sizes={'cad_preview_json':len(blob),'cad_preview_zstd19':len(zstandard.ZstdCompressor(level=19).compress(blob))}
 replay=compare_paths(sample,composed,N)
 return info|{'possible':True,'new_top_levels':len(set(fixed.values())),'changed_subcells':len(diff),'part_count_cuboids':sum(len(v) for _,_,v in geometry),'estimated_payload_only':sizes,'route_replay':replay,
              'touched_old_columns':len(touched),'max_abs_y_delta_m':max(map(abs,diff.values()),default=0),
              'bar_levels':[[min(composed[p] for p in row),max(composed[p] for p in row)] for row in bars]}
res=[]
for margin in args.setback or [.32]:
    result=evaluate(8,1.3,4,margin)
    res.append(result)
    print({k:v for k,v in result.items() if k!='bar_levels'},flush=True)
args.receipt.parent.mkdir(parents=True,exist_ok=True)
args.receipt.write_text(json.dumps({'sha':scene.sha,'cases':res},indent=2)+'\n',encoding='utf-8')
