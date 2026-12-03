"""Compare paired captures quantitatively; never substitute the other renderer's pixels."""
import argparse, hashlib, json
from pathlib import Path
import numpy as np
from PIL import Image

p=argparse.ArgumentParser();p.add_argument('--capture',type=Path,required=True);p.add_argument('--reference',type=Path,required=True)
p.add_argument('--data',type=Path,required=True);p.add_argument('--out',type=Path,required=True);args=p.parse_args()
def rgb(f):
    with Image.open(f) as im:
        assert im.size==(1920,1080),f
        return np.asarray(im.convert('RGB'),dtype=np.int32)
def quant(a):
    l=((54*a[:,:,0]+183*a[:,:,1]+19*a[:,:,2])>>8);return [int(x) for x in np.percentile(l,[1,10,50,90,99])]
def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()
def difference(a,b):
    d=np.abs(a-b).max(axis=2)
    return {'pixels_over_8':int((d>8).sum()),'pixels_over_32':int((d>32).sum()),'peak':int(d.max())}
stats=[]
for f in sorted(args.capture.glob('[ABCD]-*.png')):
    ident=f.name[0];a=rgb(f);t1=rgb(args.reference/f.name)
    st=json.loads((args.capture/(ident+'-details.json')).read_text('utf-8'))
    stats.append({'id':ident,'file':f.name,'sha256':digest(f),'reference_sha256':digest(args.reference/f.name),
        'dimensions':[1920,1080],'luma_p01_p10_p50_p90_p99':quant(a),'reference_luma':quant(t1),'near_white_pixels':int((a.min(axis=2)>=250).sum()),**st})
assert len(stats)==4 and stats[0]['active_scene_triangles']==660759 and all(x['active_scene_triangles']==625187 for x in stats[1:])
assert stats[-1]['selected_room_ids']==314 and stats[-1]['emitting_glass_instances']>0 and not any(x['emitting_glass_instances'] for x in stats[:-1])
prefix=lambda s:next(args.capture.glob(s+'-*.png'))
controls={}
for name,baseline in [('control-off','D'),('shadow-off','B'),('ssao-off','B'),('bloom-off','D'),('water-motion','A')]:
    other=args.capture/(name+'.png')
    if other.exists():controls[name]=difference(rgb(prefix(baseline)),rgb(other))
assert controls['control-off']['pixels_over_32']>0
res={'pack_sha256':digest(args.data/'twin.pack'),'manifest_sha256':digest(args.data/'manifest.json'),
     'date':'2026-09-21 Asia/Shanghai','shots':stats,'controls':controls}
args.out.write_text(json.dumps(res,indent=2,ensure_ascii=False)+'\n','utf-8')
