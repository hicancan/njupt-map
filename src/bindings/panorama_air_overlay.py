"""Draw observed and reprojected nadir control points on the actual tour images.

Download only the scenes with bindings/panoramas/nadir records using
src.acquire.panorama before running this optional visual check. Pictures never
participate in numerical reprojection nor enter the map build.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from src.map.authored import ROOT
from src.bindings.panorama_air import CampusTerrain
from src.bindings.panorama_nadir import read_photo_controls


def render(root,images,out):
    binding=json.loads((root/'bindings/panoramas/aerial.json').read_text())
    scenes={s['scene']:s for s in json.loads((root/'observations/panoramas/scenes.json').read_text())['scenes']}
    controls=read_photo_controls(root,CampusTerrain(root),scenes)
    size=480; panel_h=size+56
    canvas=Image.new('RGB',(2*size,panel_h*((len(controls)+1)//2)),'#171e25')
    draw=ImageDraw.Draw(canvas)
    for i,(sid,(uv,xyz,_,_)) in enumerate(sorted(controls.items())):
        record=binding['scenes'][sid]
        pose=np.array([*record['xy_m'],record['z_m'],record['heading_deg']]); a=np.radians(pose[3])
        dx,dy=(xyz[:,:2]-pose[:2]).T; dz=pose[2]-xyz[:,2]
        projected=np.column_stack(((np.cos(a)*dx-np.sin(a)*dy)/dz,(np.sin(a)*dx+np.cos(a)*dy)/dz))
        to_px=lambda v:np.rint((v*np.array([1,-1])+1)*size*.5-.5).astype(int)
        pic=Image.open(images/sid/'d.jpg').convert('RGB').resize((size,size),Image.Resampling.LANCZOS)
        mark=ImageDraw.Draw(pic)
        for obs,pred in zip(to_px(uv),to_px(projected)):
            x,y=obs;k,l=pred
            mark.line([(x,y),(k,l)],fill='white',width=2)
            mark.ellipse((x-4,y-4,x+4,y+4),outline='#0ff',width=2)
            mark.line((k-4,l,k+4,l),fill='#f42',width=2);mark.line((k,l-4,k,l+4),fill='#f42',width=2)
        x0,y0=(i%2)*size,(i//2)*panel_h
        canvas.paste(pic,(x0,y0))
        ph=record['photo_control']; e=ph['withheld_feature_horizontal_miss_m']
        draw.text((x0+8,y0+size+3),f"{sid} | {ph['n_authored_features']} features; {e['n']} points",fill='white')
        draw.text((x0+8,y0+size+20),f"Held-feature median {e['median']:.2f} m, P90 {e['p90']:.2f} m",fill='white')
        draw.text((x0+8,y0+size+37),'Cyan ring: observed    Orange cross: fit (NOT holdout)',fill='#b5e4e4')
    out.parent.mkdir(parents=True,exist_ok=True); canvas.save(out)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--images',type=Path,help='default: observations/panoramas')
    p.add_argument('--out',type=Path,default=Path('build/world/panorama-air-control.jpg'))
    args=p.parse_args(); render(args.root,args.images or args.root/'observations/panoramas',args.out)
