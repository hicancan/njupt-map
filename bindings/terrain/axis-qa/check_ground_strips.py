"""Reconstruct actual f32 support triangles; measure fixed transects without using rendered surfaces.
This is an independent packed-geometry census, not a substitution for native body-radius replay.
"""
import argparse,gzip,json,hashlib,struct
from collections import Counter
from pathlib import Path
import numpy as np
from shapely import STRtree
from shapely.geometry import LineString,Polygon,Point
from twinview_compile.pack import load_pack,read_packed_section
from scene_probe import quantiles
LOCK='fb7c74c5315ca7968ab40a1ebd3280a1ee6382b33573a3d85854ff20f53afdd8'
def footprint(pack):
 m,b=load_pack(pack)
 if m.get('ground_support',{}).get('format')!='heightfield-walk/1':raise ValueError('no explicit ground')
 ms,v,k,rows=read_packed_section(b,m['eager']);tris=[]
 for x,y,z,qx,qy,qz,qw,r,bid,rid,flag,_ in rows:
  if not flag&4:continue
  if (qx,qy,qz,qw)!=(0,0,0,32767) or (bid,rid)!=(65535,65535):raise ValueError('invalid support transform/ownership')
  a,n,d,c,scale,_,_=ms[r-m['palette']['count']];p=(v['p'][a:a+n].astype(np.float32)*np.float32(scale)+np.asarray((x,y,z),np.float32)).astype(float);tris.extend(p[k[d:d+c].reshape(-1,3)])
 tris=np.asarray(tris)
 if not len(tris):raise ValueError('zero physical faces')
 return tris,STRtree([Polygon(t[:,:2]) for t in tris])
def strip(tris,tree,c,u):
 c=np.asarray(c);u=np.asarray(u);start=c-u*.08;end=c+u*.08;ln=LineString([start,end]);traces=[]
 for i in tree.query(ln,predicate='intersects'):
  t=tris[i];A,B,C=t
  # Compute barycentric linear coordinates along the entire line, then clip
  # all three half spaces. Endpoints are distances in metres, not pixels.
  mat=np.stack((B[:2]-A[:2],C[:2]-A[:2]),axis=1)
  beta=np.linalg.solve(mat,start-A[:2]);dbeta=np.linalg.solve(mat,u)
  weights=np.append(beta,1-sum(beta));delay=np.append(dbeta,-sum(dbeta))
  low=0.;hi=.16
  for value,slope in zip(weights,delay):
   if slope>1e-12:low=max(low,-value/slope)
   elif slope< -1e-12:hi=min(hi,-value/slope)
   elif value< -1e-9:hi=-1.;break
  if hi-low<1e-9:continue
  za=A[2]+beta@np.array([B[2]-A[2],C[2]-A[2]]);dz=dbeta@np.array([B[2]-A[2],C[2]-A[2]]);traces.append((low,hi,za,dz))
 gaps=[];mx=0.
 for a,b,_,_ in sorted(traces):
  if a>mx:gaps.append(a-mx)
  mx=max(mx,b)
 if mx<.16:gaps.append(.16-mx)
 marks=sorted({0.,.16,*[v for row in traces for v in row[:2]]})
 span=0.;jump=0.
 for a,b in zip(marks,marks[1:]):
  if b-a<1e-7:continue
  mid=(a+b)/2;vals=[o+d*mid for lo,hi,o,d in traces if lo<=mid<=hi]
  if len(vals)>1:span=max(span,max(vals)-min(vals))
 for a in marks[1:-1]:
  # Only compare the limiting heights of actual facets that meet. Do not
  # pretend different ends of a physical hole form a continuous step.
  vals=[o+d*a for lo,hi,o,d in traces if lo-1e-7<=a<=hi+1e-7]
  if len(vals)>1:jump=max(jump,max(vals)-min(vals))
 return max(gaps,default=0.),jump,span
def run(pack,lock):
 raw=gzip.decompress(lock.read_bytes()) if lock.suffix=='.gz' else lock.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=LOCK:raise ValueError('changed station lock')
 sets=json.loads(raw);t,idx=footprint(pack);records={};passed=True;physical_pass=True
 # Independently frozen true 36-tread public stair/side edges. Quantization
 # allowance is half a 1/128 m cell diagonal, not an adjustment to a person's
 # ability or to the old all-flat scorer. This map-specific QA is not an input
 # used by the runtime or the compiler.
 toe=50.9589729309082;end=67.09897382557392;lo=-207.66248555714265;hi=-179.28029398387298
 transitions={**{f'public-west-riser-{n+1}':LineString([(toe+n*.39,lo),(toe+n*.39,hi)]) for n in range(36)},'south-side-steep':LineString([(toe,lo),(end,lo)]),'north-side-steep':LineString([(toe,hi),(end,hi)])}
 lattice_half_diagonal=(2**.5)/(2*128)
 for name in ['walk-plaza','field-inlay','drive-plaza']:
  samples=[];issues=[]
  for row in sets['groups'][name]['samples']:
   if not row[4]:continue
   hole,jump,stack=strip(t,idx,row[:2],row[2:4]);samples.append((hole,jump,stack))
   if hole>.00001 or max(jump,stack)>.0001:
    c=np.asarray(row[:2]);u=np.asarray(row[2:4]);line=LineString([c-u*.08,c+u*.08])
    candidates={label:shape.distance(line) for label,shape in transitions.items() if shape.distance(line)<=lattice_half_diagonal}
    explicit=bool(candidates) and hole<=.00001 and stack<=.0001 and all(('side' in label or jump<=.145+1/128) for label in candidates)
    issues.append({'xy':row[:2],'gap':hole,'jump':jump,'stacked_z':stack,'known_physical_transition_distance_m':candidates,'structural_jump_only':explicit})
  vals=np.asarray(samples)
  if name in ['walk-plaza','field-inlay']:passed &= (len(samples)=={'walk-plaza':693,'field-inlay':3329}[name] and not issues)
  if name in ['walk-plaza','field-inlay']:physical_pass &= len(samples)=={'walk-plaza':693,'field-inlay':3329}[name] and all(q['structural_jump_only'] for q in issues)
  records[name]={'count':len(samples),'largest_gap_m':vals[:,0].max(),'largest_contact_jump_m':vals[:,1].max(),'largest_stacked_height_span_m':vals[:,2].max(),'outside_tolerance':len(issues),'first_10':issues[:10]}
 return {'pack_sha256':hashlib.sha256((pack/'twin.pack').read_bytes()).hexdigest(),'physical_faces':len(t),'station_lock_uncompressed_sha256':LOCK,'hard_gate_excludes_drive_plaza':True,'contact_results':records,'pass_4022_strict_all_flat':bool(passed),'pass_no_ordinary_failures_4022':bool(physical_pass)}
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('pack',type=Path);p.add_argument('station_lock',type=Path);a=p.parse_args();j=run(a.pack,a.station_lock);print(json.dumps(j,ensure_ascii=False,indent=2));raise SystemExit(not j['pass_no_ordinary_failures_4022'])
