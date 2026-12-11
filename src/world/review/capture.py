"""Instrument the actual, unchanged browser world.pack with a separate ephemeral camera pack."""
from __future__ import annotations

import argparse
import asyncio
import functools
import http.server
import io
import json
import math
import tarfile
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
from PIL import Image
import zstandard as zstd
from .camera import basis, crop, recipe, sha

COLORS = [(237, 19, 203), (9, 245, 153), (181, 29, 253)]
PINS = [(-.56,-.34,5.),(.57,-.23,9.),(-.28,.47,7.)]


def pin_points(cfg):
    # Distinct depths: false camera translations don't reduce to one direction offset.
    T = basis(-math.degrees(cfg['yaw_luanti_rad']), math.degrees(cfg['pitch_luanti_rad']))
    f = 1/math.tan(math.radians(cfg['vfov_deg'])/2)
    aspect = cfg['width']/cfg['height']
    points, pixels = [], []
    for u, v, depth in PINS:
        right, down, forward = T @ [u*depth*aspect/f, v*depth/f, depth]
        points.append((np.array(cfg['eye_xyz']) + [right,-down,forward]).tolist())
        pixels.append([(u+1)*cfg['width']/2,(v+1)*cfg['height']/2])
    return points, pixels


def probe_pack(cfg):
    points, _ = pin_points(cfg)
    lua = Path(__file__).with_name('camera_probe.lua').read_text().replace('%%CONFIG%%', json.dumps({**{k:cfg[k] for k in ('eye_xyz','yaw_luanti_rad','pitch_luanti_rad','fov_setting')},'pins':points},allow_nan=False))
    files = {'init.lua':lua.encode(), 'mod.conf':b'name = panorama_camera_probe\ndepends = campus\n'}
    for key, col in zip('abc',COLORS):
        buf = io.BytesIO()
        Image.new('RGB',(9,9),col).save(buf,format='PNG')
        files[f'textures/pin_{key}.png'] = buf.getvalue()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf,mode='w',format=tarfile.USTAR_FORMAT) as tf:
        for key, value in sorted(files.items()):
            ti = tarfile.TarInfo('luanti/worlds/njupt/worldmods/panorama_camera_probe/'+key)
            ti.size = len(value)
            tf.addfile(ti, io.BytesIO(value))
    return zstd.ZstdCompressor().compress(buf.getvalue())


def _rgb_frame(image, cfg):
    if image.size != (cfg['width'], cfg['height']):
        raise ValueError(f'wrong raster size {image.size}')
    return np.asarray(image.convert('RGB')).astype(np.int16)


def _pin_pixels(arr, target, rgb):
    x, y = target
    # Tight color signature + local ROI, masks daylight-sensitive incidental materials.
    x0, y0 = max(0, math.floor(x)-32), max(0, math.floor(y)-32)
    box = arr[y0:math.ceil(y)+33, x0:math.ceil(x)+33]
    yy, xx = np.where(np.max(np.abs(box-np.array(rgb)), axis=2) <= 3)
    return xx, yy, x0, y0


def check_pins(image, cfg):
    arr = _rgb_frame(image, cfg)
    _, targets = pin_points(cfg)
    result = []
    for target, rgb in zip(targets, COLORS):
        xx, yy, x0, y0 = _pin_pixels(arr, target, rgb)
        if len(xx) < 9:
            raise ValueError(f'calibration marker missing at {target}: {len(xx)} pixels')
        cx, cy = float(np.median(xx))+.5+x0, float(np.median(yy))+.5+y0
        err = math.dist(target,[cx,cy])
        if err > 3.:
            raise ValueError(f'marker off by {err:.2f}px at {target}')
        result.append({'requested_px':target, 'readback_px':[cx,cy], 'residual_px':err, 'matched_pixels':len(xx)})
    return result


def check_clean_game(image, cfg):
    """Reject a stale compositor frame even when the server acknowledged clear."""
    arr = _rgb_frame(image, cfg)
    _, targets = pin_points(cfg)
    for target, rgb in zip(targets, COLORS):
        xx, _, _, _ = _pin_pixels(arr, target, rgb)
        if len(xx) >= 9:
            raise ValueError(f'calibration marker remains in the game frame at {target}')


class Serve(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        for k,v in [('Cross-Origin-Embedder-Policy','require-corp'),('Cross-Origin-Opener-Policy','same-origin'),('Cache-Control','no-store')]:
            self.send_header(k,v)
        super().end_headers()
    def log_message(self,*args): pass


async def shoot(url, cfg, out, chrome):
    from playwright.async_api import async_playwright
    logs,errors = [], []
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=chrome, headless=True,
            args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist'])
        try:
            pg = await b.new_page(viewport={'width':cfg['width'],'height':cfg['height']},device_scale_factor=1)
            pg.on('console',lambda msg:logs.append(msg.text))
            pg.on('pageerror',lambda e:errors.append(str(e)))
            async def local(route):
                if urlsplit(route.request.url).netloc in ('',urlsplit(url).netloc):
                    await route.continue_()
                else:
                    await route.abort()
            await pg.route('**/*',local)
            async def log_line(needle):
                for _ in range(360):
                    errors.extend([i for i in logs if 'ERROR[' in i or 'Luanti exited' in i])
                    if errors: raise RuntimeError(str(errors[:2]))
                    matches=[t for t in logs if needle in t]
                    if matches: return matches[-1].split(needle,1)[1]
                    await asyncio.sleep(.25)
                raise TimeoutError(needle)
            await pg.goto(url,wait_until='domcontentloaded')
            await log_line('joins game')
            got=pg.get_by_text('Got it',exact=True)
            if await got.count() and await got.first.is_visible(): await got.first.click()
            # Launcher controls are sibling DOM overlays, not engine pixels.
            await pg.add_style_tag(content='#settings_button,#console_button {visibility:hidden!important}')
            cv=pg.locator('canvas#canvas')
            await cv.click()
            await log_line('CAMERA_PINS_READY')
            dims=await cv.evaluate('(e) => [e.width,e.height,e.clientWidth,e.clientHeight]')
            if dims != [cfg['width'],cfg['height']]*2:
                raise ValueError(f'canvas/CSS mismatch {dims}')
            # This canvas fills the viewport. A framebuffer rectangle avoids an
            # extra locator scroll/stability wait on CPU-bound software WebGL.
            box=await cv.bounding_box()
            if box != {'x':0,'y':0,'width':cfg['width'],'height':cfg['height']}:
                raise ValueError(f'canvas does not fill fixed viewport: {box}')
            for _ in range(12):
                await asyncio.sleep(1)
                await pg.screenshot(clip=box,path=out/'calibration.png',timeout=90000)
                try: pins=check_pins(Image.open(out/'calibration.png'),cfg); break
                except ValueError:
                    if _ == 11: raise
            await pg.keyboard.press('t')
            await asyncio.sleep(.45)
            await pg.keyboard.type('/clearpins',delay=70)
            await pg.keyboard.press('Enter')
            receipt = json.loads(await log_line('CAMERA_CLEAN '))
            if receipt['window'] != dims[:2]:
                raise ValueError(f'engine render size {receipt["window"]} mismatch')
            feet = receipt['feet']; eye=[feet['x'],feet['y']+receipt['eye_height'],feet['z']]
            yaw_err=math.remainder(cfg['yaw_luanti_rad']-receipt['yaw'],2*math.pi)
            if (math.dist(eye,cfg['eye_xyz'])>.06 or abs(yaw_err)>.003
                or abs(cfg['pitch_luanti_rad']-receipt['pitch'])>.003
                or abs(cfg['fov_setting']-receipt['fov'])>.05):
                raise ValueError(f'camera readback changed: {receipt}')
            # The server log precedes receipt of the HUD removal on the client.
            # Wait for new compositor work, then prove that the actual screenshot
            # no longer contains the calibrated controls. Never save a stale try.
            for attempt in range(6):
                await asyncio.wait_for(pg.evaluate(
                    "() => new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(ok)))"
                ), timeout=30)
                pixels = await pg.screenshot(clip=box, timeout=90000)
                with Image.open(io.BytesIO(pixels)) as game:
                    try:
                        check_clean_game(game, cfg)
                        break
                    except ValueError:
                        if attempt == 5:
                            raise
                await asyncio.sleep(1)
            if errors: raise RuntimeError(str(errors[0]))
            (out/'game.png').write_bytes(pixels)
            return dict(engine=receipt,pins=pins,browser_version=b.version)
        finally:
            (out/'console.log').write_text('\n'.join(logs),encoding='utf-8')
            await b.close()


def capture(www, pack, cfg, out, chrome, face_dir=None, control_sha=None, *, face_ext="jpg"):
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        site=Path(tmp)
        packs, = list(www.glob('*/packs'))
        version=packs.parent.name
        sub=site/version
        (sub/'packs').mkdir(parents=True)
        for src in www.iterdir():
            if src.name!=version: (site/src.name).symlink_to(src.resolve())
        for src in packs.parent.iterdir():
            if src.name!='packs': (sub/src.name).symlink_to(src.resolve())
        for name in ['base','certs']:
            (sub/'packs'/f'{name}.pack').symlink_to((packs/f'{name}.pack').resolve())
        (sub/'packs/world.pack').symlink_to(pack.resolve())
        (sub/'packs/camera.pack').write_bytes(probe_pack(cfg))
        serve=functools.partial(Serve,directory=site)
        with http.server.ThreadingHTTPServer(('127.0.0.1',0),serve) as server:
            th=threading.Thread(target=server.serve_forever,daemon=True); th.start()
            try:
                report=asyncio.run(shoot(f'http://127.0.0.1:{server.server_port}/?go&packs=world,camera&world=/luanti/worlds/njupt&name=reviewer&storage=memory&lang=en',cfg,out,chrome))
            finally:
                server.shutdown(); th.join()
        report.update({'format':'world-panorama-frame-v1','camera':cfg,'pack_sha256':sha(pack),'ground_control_sha256':control_sha,
            'engine_wasm_sha256':sha(sub/'luanti.wasm'),'launcher_sha256':sha(sub/'launcher.js'),
            'camera_overlay_sha256':sha(sub/'packs/camera.pack'),'calibration_sha256':sha(out/'calibration.png'),'game_sha256':sha(out/'game.png')})
    if face_dir:
        ref=crop(face_dir,(cfg['width'],cfg['height']),cfg['ath'],cfg['atv'],cfg['vfov_deg'],
                 cfg['cube_to_grid_rdf'],face_ext=face_ext)
        ref.save(out/'reference.png')
        both=Image.new('RGB',(cfg['width']*2,cfg['height']))
        both.paste(ref)
        with Image.open(out/'game.png') as game: both.paste(game,(cfg['width'],0))
        both.save(out/'comparison.png')
        report.update({'faces_sha256':{f:sha(face_dir/f'{f}.{face_ext}') for f in 'frblud'},
                       'reference_sha256':sha(out/'reference.png')})
    (out/'capture.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    return report


def validate_faces(sources,scene,expected_faces):
    if set(expected_faces)!=set('frblud'):
        raise ValueError('review view must pin all six reference faces')
    rows=json.loads((sources/'scenes.json').read_text())['scenes']
    row=next((s for s in rows if s['scene']==scene and s['view']=='gro'),None)
    if row is None: raise ValueError(f'missing ground scene {scene}')
    expected=row['face']
    for face in 'frblud':
        path=sources/scene/f'{face}.jpg'
        if sha(path)!=expected_faces[face]: raise ValueError(f'{scene}/{face}: reference digest changed')
        with Image.open(path) as image:
            if image.size != (expected,expected):
                raise ValueError(f'{scene}/{face} does not use the catalogued full face')


def validate_controls(controls_path,scene,binding,faces):
    if sha(controls_path)!=binding.get('input_sha256'):
        raise ValueError('pose measurement file digest differs from resection input')
    controls=json.loads(controls_path.read_text())
    picks=controls.get('face_sha256',{})
    if controls.get('scene')!=scene or not picks or set(picks)-set('frblud'):
        raise ValueError('missing pose face provenance')
    if any(faces.get(k)!=digest for k,digest in picks.items()):
        raise ValueError('reference face differs from ground measurement')
    if any(c.get('face') not in picks for c in controls['controls']):
        raise ValueError('a measured face lacks a source digest')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('scene'); ap.add_argument('--sources',type=Path,default=Path('observations/panoramas'))
    ap.add_argument('--bindings',type=Path,default=Path('bindings/panoramas/ground-visual.json'))
    ap.add_argument('--views',type=Path,default=Path('bindings/panoramas/views.json'))
    for what in ['www','pack','out']: ap.add_argument('--'+what,type=Path,required=True)
    ap.add_argument('--chrome',required=True)
    a=ap.parse_args(); intent=json.loads(a.views.read_text())['views'][a.scene]
    if intent.get('view_status')!='framed':
        ap.error('reference has no visually reviewed bearing')
    binding=json.loads(a.bindings.read_text())['scenes'][a.scene]
    faces=intent['faces_sha256']
    validate_faces(a.sources,a.scene,faces)
    controls=a.bindings.parent/'visual'/f'{a.scene}.json'
    validate_controls(controls,a.scene,binding,faces)
    cfg=recipe(a.scene,binding, intent['ath'],intent['atv'],**intent['frustum'])
    r=capture(a.www,a.pack,cfg,a.out,a.chrome,a.sources/a.scene,binding['input_sha256'])
    if r['faces_sha256']!=faces:
        raise RuntimeError('source images changed during capture')
    print(json.dumps({'scene':a.scene,'pins_px':[p['residual_px'] for p in r['pins']],'paired':True}))


if __name__=='__main__': main()
