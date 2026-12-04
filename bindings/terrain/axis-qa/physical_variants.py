"""Independent test flattener for NJTS1. Only writes fresh QA bundles, never authoring data.
Mutations preserve real support bytes/metadata and change the actual drawable
instance/mesh tables, not CSS. Pure stdlib. Run: synthetic OUT, or mutate SRC OUT MODE.
"""
import argparse, copy, hashlib, json, math, struct, zlib
from pathlib import Path
H=32; T=struct.Struct('<IIIIfHH'); I=struct.Struct('<fff4hHHHHI'); V=struct.Struct('<hhhbbbBhhH'); F=4; N=65535
def ident(b):return hashlib.sha256(b).hexdigest()
def section(raw):
 if raw[:4]!=b'NJTS':raise ValueError('not NJTS')
 m,i,v,k=struct.unpack_from('<IIII',raw,4); t=H+24*m;p=t+16*v;s=p+4*k
 if len(raw)!=s+32*i:raise ValueError('wrong NJTS section length')
 return ([T.unpack_from(raw,H+n*24) for n in range(m)],raw[t:p],raw[p:s],[I.unpack_from(raw,s+n*32) for n in range(i)])
def serial(s):
 tab,vert,idx,inst=s;return b'NJTS'+struct.pack('<7I',len(tab),len(inst),len(vert)//16,len(idx)//4,0,0,0)+b''.join(T.pack(*t) for t in tab)+vert+idx+b''.join(I.pack(*i) for i in inst)
def append_rect(s,palette,x1,x2,y1,y2,z,material,flag,cx=0.,cy=0.):
 """Independent counterclockwise two-facet rectangle on 1 mm local test lattice."""
 t,v,k,i=s; scale=.001;vx=lambda x,y:V.pack(round(x/scale),round(y/scale),0,0,0,127,255,0,0,0)
 vi=len(v)//16;ki=len(k)//4;n=len(t)
 t.append((vi,4,ki,6,scale,material,0));v+=b''.join(vx(x,y) for x,y in ((x1,y1),(x2,y1),(x2,y2),(x1,y2)))
 k+=struct.pack('<6I',0,1,2,0,2,3);i.append((cx,cy,z,0,0,0,32767,n+palette,N,N,flag,0))
 return t,v,k,i
def support_fingerprint(s,p):
 t,v,k,inst=s;h=hashlib.sha256();count=0
 for row in inst:
  if not row[10]&F:continue
  a,n,d,c,scale,mat,md=t[row[7]-p];count+=1
  # Include exact instance, metadata, encoded coordinate/normal/uv bytes,
  # topology/winding. Start offsets elsewhere in the table aren't geometric.
  h.update(I.pack(*row));h.update(struct.pack('<IIfHH',n,c,scale,mat,md));h.update(v[a*16:(a+n)*16]);h.update(k[d*4:(d+c)*4])
 return count,h.hexdigest()
def shapes(raw,is_eager,is_palette,palette,mode,materials,center):
 t,v,k,inst=section(raw)
 physical={s[7]-palette for s in inst if s[10]&F} if is_eager else set()
 if mode=='strip':
  # Keep entity-labelled buildings/rooms and the physical substrate only. All
  # anonymous drawable materials, instances, roadside objects and trim go away.
  n=len(inst);inst=[row for row in inst if row[10]&F or row[8:10]!=(N,N)];return serial((t,v,k,inst)),n-len(inst)
 if mode=='repaint':
  if len(materials)<2:raise ValueError('need >=2 distinct real material definitions for a meaningful paint test')
  wet=next((i for i,x in enumerate(materials) if x['pattern']['kind']=='water'),0); nt=[]
  changed=0
  for n,row in enumerate(t):
   if n not in physical:
    new=wet if row[5]!=wet else (wet+1)%len(materials); row=(*row[:5],new,row[6]);changed+=1
   nt.append(row)
  return serial((nt,v,k,inst)),changed
 if mode=='joints' and is_eager:
  s=t,v,k,inst; x,y,z=center;mat=next((i for i,a in enumerate(materials) if a['pattern']['kind']=='paving'),0)
  # Two genuinely separated draw strips; then an unrelated nearly-coplanar
  # overlap crossing one edge. Add a floating false bridge farther ahead.
  for a,b,ya,yb,dz in ((-1.2,-.015,-1,1,.03),(.015,.9,-1,1,.03),(.3,1.15,-.55,.55,.08),(-.7,.7,-.18,.18,.61)):
   s=append_rect(s,palette,a,b,ya,yb,z+dz,mat,0,x,y)
  return serial(s),4
 return raw,0
def layout(m):
 return [m['eager'],m['palette'],*m['chunks']]
def load(root):
 m=json.loads((root/'manifest.json').read_bytes()); b=(root/m['pack']).read_bytes()
 last=0; seg=[]
 for r in layout(m):
  if r['offset']!=last:raise ValueError('discontiguous pack')
  wire=b[last:last+r['length']];last+=r['length']
  raw=zlib.decompress(wire,wbits=-15)
  if len(raw)!=r['raw_length']:raise ValueError('invalid length')
  seg.append((raw,wire))
 if last!=len(b):raise ValueError('trailing pack data')
 return m,seg
def dump(m,seg,out):
 out.mkdir(parents=True,exist_ok=False); blob=bytearray()
 for d,(raw,wire) in zip(layout(m),seg,strict=True):
  if wire is None:wire=zlib.compress(raw,level=9,wbits=-15)
  d.update(offset=len(blob),length=len(wire),raw_length=len(raw));blob.extend(wire)
 (out/'manifest.json').write_text(json.dumps(m,ensure_ascii=False,indent=1),encoding='utf8')
 (out/m['pack']).write_bytes(blob)
 return ident(blob)
def mutate(root,out,mode,center):
 m,ss=load(root)
 if m.get('ground_support',{}).get('format')!='heightfield-walk/1':raise ValueError('authoritative physical pack required')
 p=m['palette']['count'];sf=support_fingerprint(section(ss[0][0]),p)
 if not sf[0]:raise ValueError('no flags=4 physical substrate')
 outseg=[];delta=0;sections=0
 for n,(raw,wire) in enumerate(ss):
  after,d=shapes(raw,n==0,n==1,p,mode,m['materials'],center);delta+=d;sections+=int(after!=raw);outseg.append((after,wire if raw==after else None))
 final=support_fingerprint(section(outseg[0][0]),p)
 if final!=sf or not delta or not sections:raise ValueError('inconclusive mutant: no real render difference or changed physical bytes')
 return {'mode':mode,'support_instances':sf[0],'geometry_id':sf[1],'draw_records_changed':delta,'sections_changed':sections,'source_sha256':ident((root/m['pack']).read_bytes()),'pack_sha256':dump(m,outseg,out)}
def omit_physics_for_render(path,out):
 # A render-only comparator: remove the newly introduced support instances and
 # opt out of their manifest declaration. This mutant MUST refuse to create a
 # WalkWorld on the new engine, but a fixed camera should see identical pixels.
 m,ss=load(path);raw,wire=ss[0];t,v,k,inst=section(raw);left=[i for i in inst if not i[10]&F]
 if not m.pop('ground_support',None) or len(left)==len(inst):raise ValueError('no real support instances were removed')
 raw=serial((t,v,k,left));ss[0]=(raw,None)
 return {'removed_support_instances':len(inst)-len(left),'pack_sha256':dump(m,ss,out),'test_scope':'fixed render poses only; walking must be unavailable'}
def synth(out):
 """No campus geometry or private tests; a toy 8x4m public engineering fixture."""
 out.mkdir(parents=True,exist_ok=False); sites=out/'site';sites.mkdir()
 for name,obj in {'entities':[{'id':'test','kind':'campus'}],'model':{'campus':'test','buildings':[],'floors':{}},'network':{'format':'wayfind-graph/2','flags':{'walk':1},'nodes':[],'edges':[],'targets':{}}}.items():(sites/(name+'.json')).write_text(json.dumps(obj))
 m={'materials':[{'id':name,'base_color':col,'metallic':0,'roughness':1,'pattern':{'kind':kind}} for name,col,kind in (('dry','#6d775a','grass'),('pave','#bbbbbb','paving'),('wet','#33788a','water'))], 'buildings':[],'rooms':[],'crs':'EPSG:32650','origin_easting_northing':[681692.108,3554893.117],'origin_lonlat':[118.92584,32.11578],'ground_support':{'format':'heightfield-walk/1'},'format':'njupt-twin/2','pack':'twin.pack','eager':{},'palette':{'count':0},'chunks':[]}
 empty=([],b'',b'',[]); products={}
 for variant,split,z in (('continuous',0,0),('tread145',0,.145),('cliff350',0,.35),('void650',.325,0)):
  # Solidity is expressed only by support-only surface. With no support in
  # the middle, the entirely plausible visible road below must not bridge it.
  s=([],b'',b'',[])
  s=append_rect(s,0,-4,-split,-2,2,0,0,F);s=append_rect(s,0,split,4,-2,2,z,0,F)
  s=append_rect(s,0,-4,4,-2,2,0,1,0)
  products[variant]=dump(copy.deepcopy(m),[(serial(x),None) for x in (s,empty)],out/variant)
 return products
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='command',required=True); a=s.add_parser('synthetic');a.add_argument('out',type=Path)
 a=s.add_parser('mutate');a.add_argument('src',type=Path);a.add_argument('out',type=Path);a.add_argument('mode',choices=['strip','repaint','joints']);a.add_argument('--center',type=float,nargs=3,default=(58.96714650068758,-827.0988242483203,-17.177))
 a=s.add_parser('omit-physical-for-display');a.add_argument('src',type=Path);a.add_argument('out',type=Path)
 a=p.parse_args();r=synth(a.out) if a.command=='synthetic' else (omit_physics_for_render(a.src,a.out) if a.command=='omit-physical-for-display' else mutate(a.src,a.out,a.mode,a.center));print(json.dumps(r,indent=2))
