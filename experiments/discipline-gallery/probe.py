"""Run the same coordinate FRAMING with unchanged candidate/base game packs; optional physical walk."""
import argparse
import asyncio
import base64
import functools
import http.server
import io
import json
import math
from pathlib import Path
import tarfile
import tempfile
import threading
from urllib.parse import urlsplit

import zstandard as zstd
from src.world.review.capture import Serve, sha

# Authored way/2347, not a photo pose. World node centers are ENU minus a half-cell.
E0,N0 = -161.66,15.78
UE,UN = .45564,-.89016
CFG = dict(start=[E0+3.5*UE-.5,-13.50,N0+3.5*UN-.5],
           yaw=(-math.atan2(UE, UN))%(2*math.pi),fov=73.7)
VIEW = dict(width=800,height=500)
WALK_START, WALK_END = 3.5, 26.8
MAX_OBSERVED_GAP = 2.5


def overlay():
    lua = Path(__file__).with_suffix('.lua').read_text().replace('%%CONFIG%%',json.dumps(CFG))
    out=io.BytesIO()
    with tarfile.open(fileobj=out,mode='w',format=tarfile.USTAR_FORMAT) as tf:
        for name, val in {
            'init.lua':lua.encode(), 'mod.conf':b'name = gallery_probe\ndepends = campus\n'
        }.items():
            i=tarfile.TarInfo('luanti/worlds/njupt/worldmods/gallery_probe/'+name)
            i.size=len(val); tf.addfile(i,io.BytesIO(val))
    return zstd.ZstdCompressor().compress(out.getvalue())


async def shot(url, out, chrome, walk, explore):
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        b=await pw.chromium.launch(executable_path=str(chrome),headless=True,
              args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist'])
        pg=await b.new_page(viewport=VIEW,device_scale_factor=1)
        logs,errors=[],[]
        pg.on('console',lambda m:logs.append(m.text))
        pg.on('pageerror',lambda e:errors.append(str(e)))
        def fatal():
            if errors or any('ERROR[' in l or 'Luanti exited' in l for l in logs):
                raise RuntimeError((errors,logs[-18:]))
        def rows(token):
            return [json.loads(l.split(token+' ',1)[1]) for l in logs if token+' ' in l]
        async def local(route):
            if urlsplit(route.request.url).netloc in ('',urlsplit(url).netloc):
                await route.continue_()
            else:
                await route.abort()
        await pg.route('**/*',local)
        async def screenshot(name):
            cdp=await pg.context.new_cdp_session(pg)
            try:
                image=await asyncio.wait_for(
                    cdp.send('Page.captureScreenshot',{'format':'png','fromSurface':True}),45)
                (out/name).write_bytes(base64.b64decode(image['data']))
                return None
            except TimeoutError:
                return 'no CPU-rendered compositor frame within 45 seconds'
            finally:
                await cdp.detach()
        async def wait_for_pose(predicate,count=140):
            for _ in range(count):
                fatal()
                observed=rows('GALLERY_STEP')
                if observed and predicate(observed[-1]):
                    return observed[-1]
                await asyncio.sleep(.25)
            return None
        async def command(text):
            await pg.keyboard.press('t')
            await asyncio.sleep(.35)
            await pg.keyboard.type(text,delay=30)
            await pg.keyboard.press('Enter')
        try:
            await pg.goto(url,wait_until='domcontentloaded')
            for _ in range(360):
                ready=rows('GALLERY_READY')
                fatal()
                if ready: break
                await asyncio.sleep(.35)
            if not ready: raise RuntimeError('spawn probe never reached the surveyed walkway')
            p=ready[-1]
            if math.dist([p['x'],p['y'],p['z']],CFG['start'])>.10 or abs(math.remainder(p['yaw']-CFG['yaw'],2*math.pi))>.005:
                raise ValueError(f'fixed view drift: {p}')
            await pg.add_style_tag(content='#settings_button,#console_button,#coach_mark {visibility:hidden!important}')
            await asyncio.sleep(3)
            screenshot_error=await screenshot('game.png')
            trace=[]
            if walk:
                await pg.mouse.click(VIEW['width']/2,VIEW['height']/2)
                # Step the real client in short W inputs rather than holding
                # the key open across a potentially delayed compositor frame.
                for _ in range(32):
                    fatal()
                    vals=[q for q in rows('GALLERY_STEP') if q.get('paced')]
                    if vals and max(map(along,vals))>=WALK_END:
                        break
                    await pg.keyboard.press('w',delay=370)
                    await asyncio.sleep(.25)
                trace=[q for q in rows('GALLERY_STEP') if q.get('paced')]
                path=walk_report(trace)
                (out/'walk-readback.json').write_text(json.dumps(dict(path,rows=trace),indent=2)+'\n',encoding='utf-8')
                if path['issues']:
                    raise ValueError(f"gallery walk not verified: {', '.join(path['issues'])}")
                end_screenshot_error=await screenshot('walk-end.png')
            else:
                end_screenshot_error=None
            explorations=None
            if explore:
                near=rows('GALLERY_STEP')[-1]
                await pg.mouse.move(VIEW['width']*.84,VIEW['height']*.48,steps=6)
                turned=await wait_for_pose(
                    lambda q: abs(math.remainder(q['yaw']-near['yaw'],2*math.pi))>.17,32)
                turn_error=await screenshot('turn.png') if turned else 'mouse turn not observed'
                await command('/gallery_explore reverse')
                running=await wait_for_pose(lambda q: abs(math.remainder(
                    q['yaw']-CFG['yaw']-math.pi,2*math.pi))<.05,32)
                far=air=None
                roof_error=None
                if running:
                    await pg.keyboard.press('j')
                    await pg.keyboard.down('e'); await pg.keyboard.down('w')
                    try:
                        far=await wait_for_pose(lambda q: along(q)<2,105)
                    finally:
                        await pg.keyboard.up('w'); await pg.keyboard.up('e')
                if far:
                    await pg.keyboard.press('k')
                    await pg.keyboard.down('Space')
                    try:
                        air=await wait_for_pose(lambda q: q['y']-far['y']>=5,65)
                    finally:
                        await pg.keyboard.up('Space')
                    if air:
                        # Look back towards the roof using actual mouse input.
                        await pg.mouse.move(VIEW['width']*.44,VIEW['height']*.70,steps=7)
                        roof_error=await screenshot('roof-explore.png')
                explorations=dict(turn=turned,turn_capture_error=turn_error,
                                  run_start=running,run_far=far,flight=air,
                                  roof_capture_error=roof_error)
            return dict(browser=b.version,view=VIEW,request=CFG,ready=p,rows=trace,
                        walked_m=(along(trace[-1])-3.5) if trace else None,
                        max_lateral_deviation_m=max((abs(lateral(q)) for q in trace),default=None),
                        page_errors=errors,screenshot_error=screenshot_error,exploration=explorations,
                        end_screenshot_error=end_screenshot_error,
                        frame_sha256=sha(out/'game.png') if (out/'game.png').is_file() else None)
        finally:
            (out/'console.log').write_text('\n'.join(logs),encoding='utf-8')
            await b.close()


def along(q):
    return (q['x']+.5-E0)*UE+(q['z']+.5-N0)*UN


def lateral(q):
    return (q['x']+.5-E0)*UN-(q['z']+.5-N0)*UE


def walk_report(trace):
    """Scope floor height to the gallery; never let a telemetry gap count as continuous movement."""
    end=next((i for i,p in enumerate(trace) if along(p)>=WALK_END), None)
    under=[p for p in trace[:end] if WALK_START-.1<=along(p)<WALK_END]
    after=[] if end is None else trace[end:]
    along_samples=[WALK_START,*map(along,under),*map(along,after[:1])]
    largest=max((b-a for a,b in zip(along_samples,along_samples[1:])),default=0.)
    issues=[]
    if end is None:
        issues.append('exit not reached')
    if not under or largest>MAX_OBSERVED_GAP:
        issues.append('incomplete telemetry inside the gallery')
    if any(abs(lateral(q))>.75 or not q['walkable'] or not -14.08<q['y']<-13.10 or
           abs(q['y']-q['grade_top'])>.23 for q in under):
        issues.append('unsupported or off-axis sample inside the gallery')
    return dict(issues=issues, gallery_samples=len(under), exit_samples=len(after),
                max_progress_gap_m=largest, max_station_m=max(map(along,trace),default=None),
                first_exit_m=along(after[0]) if after else None,
                farthest_after_exit_m=max((along(q)-WALK_END for q in after),default=None))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    for k in ('www','pack','out','chrome'): cli.add_argument('--'+k,required=True,type=Path)
    cli.add_argument('--walk',action='store_true')
    cli.add_argument('--explore',action='store_true')
    a=cli.parse_args(); a.out.mkdir(parents=True,exist_ok=False)
    if a.explore and not a.walk: cli.error('--explore requires --walk')
    with tempfile.TemporaryDirectory() as t:
        site=Path(t)
        packs,=a.www.glob('*/packs')
        v=packs.parent.name
        sub=site/v; (sub/'packs').mkdir(parents=True)
        for src in a.www.iterdir():
            if src.name!=v:(site/src.name).symlink_to(src.resolve())
        for src in packs.parent.iterdir():
            if src.name!='packs':(sub/src.name).symlink_to(src.resolve())
        for name in ('base','certs'):
            (sub/'packs'/f'{name}.pack').symlink_to((packs/f'{name}.pack').resolve())
        (sub/'packs/world.pack').symlink_to(a.pack.resolve())
        (sub/'packs/gallery_probe.pack').write_bytes(overlay())
        with http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Serve,directory=site)) as s:
            bg=threading.Thread(target=s.serve_forever,daemon=True);bg.start()
            try:
                report=asyncio.run(shot(f'http://127.0.0.1:{s.server_port}/?go&packs=world,gallery_probe&world=/luanti/worlds/njupt&name=reviewer&storage=memory&lang=en',a.out,a.chrome,a.walk,a.explore))
            finally: s.shutdown();bg.join()
        report.update(world_pack_sha256=sha(a.pack),luanti_wasm_sha256=sha(sub/'luanti.wasm'),
                      overlay_sha256=sha(sub/'packs/gallery_probe.pack'))
    (a.out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
    print({k:v for k,v in report.items() if k!='rows'})


if __name__=='__main__': main()
