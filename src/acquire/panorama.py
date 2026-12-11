"""Acquire the campus 360° tour (campus.njupt.edu.cn) into observations/panoramas only.

observations/panoramas/scenes.json is the scene catalog: krpano tile template, full face
size, geotag (aerial views only) and the links to other scenes as yaw/pitch (ath/atv).
This writes each scene's six full-resolution cube faces (f l r b u d), stitched from the
512 px tiles, plus its video when the scene has one. Media stay local (see .gitignore).
"""
from __future__ import annotations
import argparse, io, json, math, re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OBS = ROOT / 'observations' / 'panoramas'
BASE = 'https://campus.njupt.edu.cn/'
TILE = 512

def get(path: str) -> bytes:
    for attempt in range(4):
        try:
            with urlopen(Request(BASE + path, headers={'User-Agent': 'njupt-map observation acquisition'}), timeout=60) as r:
                return r.read()
        except OSError:
            if attempt == 3: raise

def tile(template: str, face: str, row: int, col: int) -> str:
    # krpano: %s face, %v row, %h column, counted from 1; each extra 0 pads one more digit
    pad = lambda m: str(row if m[2] == 'v' else col).zfill(len(m[1]) + 1)
    return re.sub(r'%(0*)([vh])', pad, template.replace('%s', face))

def acquire(scene: dict, pool: ThreadPoolExecutor):
    out = OBS / scene['scene']; out.mkdir(parents=True, exist_ok=True)
    n = math.ceil(scene['face'] / TILE)
    for face in 'flrbud':
        dst = out / f'{face}.jpg'
        if dst.exists(): continue
        parts = {(v, h): pool.submit(get, tile(scene['tiles'], face, v + 1, h + 1)) for v in range(n) for h in range(n)}
        img = Image.new('RGB', (scene['face'], scene['face']))
        for (v, h), part in parts.items(): img.paste(Image.open(io.BytesIO(part.result())), (h * TILE, v * TILE))
        img.save(dst, quality=92)
    for video in scene['video'] or []:
        dst = out / video.replace('/', '_')
        if not dst.exists(): dst.write_bytes(get(video))

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('scenes', nargs='*', help='scene names; default all')
    args = ap.parse_args()
    catalog = json.loads((OBS / 'scenes.json').read_text(encoding='utf-8'))['scenes']
    with ThreadPoolExecutor(8) as pool:
        for scene in catalog:
            if not args.scenes or scene['scene'] in args.scenes:
                acquire(scene, pool); print(scene['scene'], scene['face'], flush=True)

if __name__ == '__main__':
    main()
