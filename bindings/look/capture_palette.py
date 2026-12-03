"""Render frozen colour-reference poses and decode only their local source frames."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for arg in ('pack', 'render', 'out', 'frames'):
        ap.add_argument('--'+arg, type=Path, required=True)
    ap.add_argument('--repo', type=Path, default=ROOT)
    ap.add_argument('--regions', type=Path, default=Path(__file__).with_name('world-color-regions.json'))
    ap.add_argument('--ffmpeg', default='ffmpeg')
    args = ap.parse_args()
    files = json.loads(args.regions.read_text(encoding='utf8'))
    repo = args.repo.resolve()
    original = (repo/'observations').resolve()
    catalog = json.loads((original/'catalog.json').read_text(encoding='utf8'))['sources']
    # Refuse repository outputs, even if ignored by Git.
    for path in (args.out.resolve(), args.frames.resolve()):
        if path.is_relative_to(repo):
            raise ValueError('Put renders and extracted frames outside the repository')
        path.mkdir(parents=True, exist_ok=True)
    clock = '2026-06-21T10:00:00+08:00'
    checked = set()
    for name, r in files['profiles'].items():
        camera = repo/r['camera']
        meta = json.loads(camera.read_text(encoding='utf8'))
        identity = (r['source'], r['seconds'], r['video_sha256'])
        source_record = meta['source']
        if identity != (source_record['id'],source_record['seconds'],source_record['sha256']):
            raise ValueError('region uses a different camera source: '+name)
        video = (repo/catalog[r['source']]['local_path']).resolve()
        if not video.is_relative_to(original):
            raise ValueError('video outside local observations')
        if video not in checked:
            if digest(video) != r['video_sha256']:
                raise ValueError('unexpected source hash: '+r['source'])
            checked.add(video)
        ref = args.frames/f"{r['source']}-{r['seconds']:g}.png"
        frame_tmp = ref.with_suffix('.decoding.png')
        subprocess.run([args.ffmpeg, '-hide_banner','-loglevel','error','-nostdin','-y',
                        '-ss',str(r['seconds']),'-i',str(video),'-frames:v','1','-threads','1',str(frame_tmp)],check=True)
        frame_tmp.replace(ref)
        png = args.out/(name+'.png')
        subprocess.run([str(args.render.resolve()),'--data',str(args.pack.resolve()),'--camera',str(camera),
                        '--time',clock,'--out',str(png)],check=True,env={'WGPU_BACKEND':'vulkan',**os.environ})
        receipt = {'clock':clock, 'camera_sha256':digest(camera),'source_seconds':r['seconds'],
                   'source_sha256':r['video_sha256'],'reference_local_filename':ref.name,
                   'reference_sha256':digest(ref),'render_sha256':digest(png)}
        (args.out/(name+'.json')).write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf8')


if __name__ == '__main__':
    main()
