"""Render marked, source-hash-checked faces used by the canteen review diagnostic."""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image,ImageDraw
from .panorama_air import ROOT


def render(config,images,out):
    width=config['measurement_width']
    canv=Image.new('RGB',(1120,1190),'#182331')
    for i,face in enumerate('flbr'):
        p=images/config['scene']/(face+'.jpg')
        if hashlib.sha256(p.read_bytes()).hexdigest()!=config['face_sha256'][face]:
            raise ValueError(f'reviewed {face} face bytes differ')
        im=Image.open(p).convert('RGB').resize((width,width),Image.Resampling.LANCZOS); d=ImageDraw.Draw(im)
        for r in config['verticals']:
            if r['face']==face:d.line(list(map(tuple,r['pixels'])),fill='#f4a340',width=4)
        for k in ('facade_edge','edge_check','street_check'):
            r=config[k]
            if r['face']==face:d.line(list(map(tuple,r['pixels'])),fill='#11eeee',width=4)
        for k in ('door','remote_roof_corner','path'):
            r=config[k]
            if r['face']!=face:continue
            x,y=r['pixel'];d.ellipse((x-10,y-10,x+10,y+10),outline='yellow',width=4)
            if k=='path':
                lo,hi=r['lateral_mouth_interval_px'];d.line((lo,y,hi,y),fill='yellow',width=2)
        x,y=i%2*560,i//2*595
        canv.paste(im.resize((560,560),Image.Resampling.LANCZOS),(x,y))
        caption={'f':'F: entrance centre + western parapet',
                 'l':'L: north-looking visible roof termination',
                 'b':'B: opposite verge path opening, HELD OUT',
                 'r':'R: lamp shaft; no surveyed lamp or stripe positions'}[face]
        ImageDraw.Draw(canv).text((x+8,y+570),caption,fill='white')
    out.parent.mkdir(parents=True,exist_ok=True);canv.save(out)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--images',type=Path)
    p.add_argument('--out',type=Path,default=Path('build/world/panorama-canteen-control.jpg'))
    args=p.parse_args()
    render(json.loads((args.root/'bindings/panoramas/canteen/controls.json').read_text()),
           args.images or args.root/'observations/panoramas',args.out)
