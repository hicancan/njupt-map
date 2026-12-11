"""Render private review proof sheets from owned, unmodified panorama cube faces."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

from .camera import crop, sha
from .capture import validate_faces
from .gate import REQUIRED


def references(views,sources,out):
    out.mkdir(parents=True,exist_ok=True)
    sheet=Image.new('RGB',(960,3*(270+32)), '#202428')
    draw=ImageDraw.Draw(sheet); rows={}
    for i,sid in enumerate(REQUIRED):
        d=views[sid]
        x,y=i%2*480,(i//2)*(270+32)
        draw.text((x+5,y+272),sid+' | photo only, not a paired render',fill='white')
        row={'view_status':d['view_status']};rows[sid]=row
        if d['view_status']!='framed':
            row['status']='measurements_missing';continue
        try:
            fr=d['frustum']
            validate_faces(sources,sid,d['faces_sha256'])
            face_sha={f:sha(sources/sid/f'{f}.jpg') for f in 'frblud'}
            im=crop(sources/sid,(fr['width'],fr['height']),d['ath'],d['atv'],fr['vfov'])
            im.save(out/f'{sid}.png'); sheet.paste(im.resize((480,270),Image.Resampling.LANCZOS),(x,y))
            row.update(status='photo_only',reference_sha256=sha(out/f'{sid}.png'),faces_sha256=face_sha)
        except FileNotFoundError as e:
            row.update(status='reference_missing',missing=Path(e.filename).name)
    sheet.save(out/'reference-only.jpg',quality=90)
    (out/'reference-only.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')
    return rows


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--views',type=Path,default=Path('bindings/panoramas/views.json'))
    ap.add_argument('--sources',type=Path,default=Path('observations/panoramas'))
    ap.add_argument('--out',type=Path,default=Path('build/world/panorama-qa/reference'))
    a=ap.parse_args();rows=references(json.loads(a.views.read_text())['views'],a.sources,a.out)
    print(json.dumps({k:v['status'] for k,v in rows.items()}))
if __name__=='__main__':main()
