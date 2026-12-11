"""Play the west library approach using real W/S input in a fresh Luanti browser world."""
import argparse,asyncio,functools,hashlib,http.server,io,json,math,sys,tarfile,tempfile,threading
from pathlib import Path
from playwright.async_api import async_playwright
import zstandard as zstd
from src.world.review.capture import Serve
def overlay(photo=False):
    lua=b'''
local subject,guard
if PHOTO_MODE then
 core.register_node("library_verify:camera_perch",{
  drawtype="airlike", paramtype="light", sunlight_propagates=true,
  walkable=true, pointable=false, diggable=false, buildable_to=false
 })
end
core.register_on_joinplayer(function(p)
 subject = p:get_player_name()
 core.after(3,function()
  local player=core.get_player_by_name(subject)
  core.emerge_area({x=14,y=-20,z=-221},{x=87,y=18,z=-167},function(_,_,left)
   if left~=0 or guard then return end
   guard=true
   local q=core.get_player_by_name(subject)
   -- An invisible QA perch holds the exact raised pose without any gravity
   -- override or visible pin. It is never installed for the real walk.
   if PHOTO_MODE then
    local support={x=31,y=-9,z=-204}
    if core.get_node(support).name~="air" then error("camera perch would hide an existing node") end
    core.set_node(support,{name="library_verify:camera_perch"})
    q:set_pos({x=31,y=-8.3,z=-204.2})
    q:set_look_horizontal(-1.287)
    q:set_look_vertical(0.22)
   else
    q:set_pos({x=23,y=-14.5,z=-193.9714})
    q:set_look_horizontal(-1.5707963267948966)
    q:set_look_vertical(-0.09)
   end
   q:hud_set_flags({hotbar=false,healthbar=false,crosshair=false,wielditem=false,breathbar=false,
                    chat=false,minimap=false,basic_debug=false})
   core.set_timeofday(0.5)
   q:set_clouds({density=0})
   if PHOTO_MODE then
    core.after(2,function()
     for id,_ in pairs(q:hud_get_all()) do q:hud_remove(id) end
    end)
   end
   print('LIBRARY_CAMERA_READY')
  end)
 end)
end)
local elapsed=0
core.register_globalstep(function(dt)
 if not guard or not subject then return end
 elapsed=elapsed+dt
 if elapsed<.18 then return end
 elapsed=0
 local p=core.get_player_by_name(subject)
 local q=p:get_pos()
 local c=p:get_player_control()
 print("WALK_STATE "..core.write_json({p=q, yaw=p:get_look_horizontal(),pitch=p:get_look_vertical(),
    up=c.up, down=c.down, jump=c.jump, sneak=c.sneak, aux=c.aux1,
    eye=p:get_properties().eye_height}))
end)
'''
    files={'init.lua':b'local PHOTO_MODE='+str(photo).lower().encode()+b'\n'+lua,
           'mod.conf':b'name = library_verify\ndepends = campus\n'}
    raw=io.BytesIO()
    with tarfile.open(fileobj=raw,mode='w',format=tarfile.USTAR_FORMAT) as tar:
        for name,val in sorted(files.items()):
            ti=tarfile.TarInfo('luanti/worlds/njupt/worldmods/library_verify/'+name)
            ti.size=len(val);tar.addfile(ti,io.BytesIO(val))
    return zstd.ZstdCompressor().compress(raw.getvalue())

async def shoot(url,a):
    logs=[]; errors=[]
    async with async_playwright() as pw:
        b=await pw.chromium.launch(executable_path=str(a.chrome),headless=True,
            args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist'])
        viewport=[960,640] if a.photo else [640,360]
        pg=await b.new_page(viewport=dict(zip(('width','height'),viewport)),device_scale_factor=1)
        pg.on('console',lambda msg:logs.append(msg.text))
        pg.on('pageerror',lambda err:errors.append(str(err)))
        def states():
            return [json.loads(t.split('WALK_STATE ',1)[1]) for t in logs if 'WALK_STATE ' in t]
        try:
            await pg.goto(url,wait_until='domcontentloaded')
            for _ in range(200):
                if 'LIBRARY_CAMERA_READY' in logs and states(): break
                if errors or any('ERROR[' in x or 'Luanti exited' in x for x in logs):
                    raise RuntimeError(logs[-6:])
                await asyncio.sleep(.4)
            if not states(): raise RuntimeError('no library camera receipt')
            await pg.add_style_tag(content='#settings_button,#console_button,#coach_mark {visibility:hidden!important}')
            await asyncio.sleep(10 if a.photo else 4)
            pose=states()[-1]
            fixed=(31,-8.5,-204.2) if a.photo else (23,-15.5,-193.9714)
            assert math.dist(tuple(pose['p'][k] for k in ('x','y','z')),fixed)<.05,pose
            assert abs(math.remainder(pose['yaw']+(1.287 if a.photo else math.pi/2),2*math.pi))<.02,pose
            canvas=pg.locator('canvas#canvas')
            assert await canvas.evaluate('(e) => [e.width,e.height]')==viewport
            if a.photo:
                assert abs(pose['pitch']-.22)<.02,pose
                await pg.screenshot(path=a.out/'forecourt.png',timeout=90000)
                result={'pack_sha256':hashlib.sha256(a.pack.read_bytes()).hexdigest(),
                        'engine_sha256':a.engine,'browser':b.version,'viewport':viewport,
                        'pose':pose,'page_errors':errors,
                        'engine_errors':[x for x in logs if 'ERROR[' in x or 'Luanti exited' in x]}
                (a.out/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
                print(json.dumps(result))
                assert not result['page_errors'] and not result['engine_errors']
                return
            await pg.screenshot(path=a.out/'approach.png',timeout=90000)
            
            before=len(states())
            await pg.evaluate("() => { const c=document.querySelector('canvas'); c.setAttribute('tabindex','0'); c.focus({preventScroll:true}); }")
            await pg.keyboard.down('w')
            try:
                for _ in range(144):
                    now=states()[-1]
                    if now['p']['x']>=64.90:break
                    await asyncio.sleep(.25)
            finally:
                await pg.keyboard.up('w')
            await asyncio.sleep(1.5)
            end=len(states())
            final=states()[-1]
            await pg.screenshot(path=a.out/'stair-top.png',timeout=90000)
            
            if a.back:
                await pg.keyboard.down('s')
                try:
                    for _ in range(144):
                        if states()[-1]['p']['x']<=23.3:break
                        await asyncio.sleep(.25)
                finally:
                    await pg.keyboard.up('s')
                await asyncio.sleep(1)
                
            trace=states()
            result={'pack_sha256':hashlib.sha256(a.pack.read_bytes()).hexdigest(),
                    'engine_sha256':a.engine,'browser':b.version,'viewport':viewport,
                    'pose':pose,'arrive':final, 'return':trace[-1] if a.back else None,
                    'walk_samples':trace[before:end],'return_samples':trace[end:] if a.back else [],
                    'page_errors':errors,
                    'engine_errors':[x for x in logs if 'ERROR[' in x or 'Luanti exited' in x]}
            (a.out/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
            print(json.dumps({k:v for k,v in result.items() if not k.endswith('_samples')}))
            assert not result['page_errors'] and not result['engine_errors']
            assert final['p']['x']>=65 and abs(final['p']['y']-(-10.28))<.08,final
            if a.back:
                assert result['return']['p']['x']<=23.3,result['return']
                assert any(t['down'] for t in result['return_samples'])
            assert any(t['up'] for t in result['walk_samples'])
            assert all(not (t['jump'] or t['sneak'] or t['aux']) for t in trace[before:])
        finally:
            (a.out/'console.log').write_text('\n'.join(logs),encoding='utf-8')
            await b.close()

def main():
    p=argparse.ArgumentParser()
    for k in ('www','pack','out','chrome'): p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--back',action='store_true')
    p.add_argument('--photo',action='store_true',help='Capture the same raised QA camera without gameplay.')
    a=p.parse_args(); a.out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as t:
        site=Path(t); (packs,)=a.www.glob('*/packs')
        version=packs.parent.name;sub=site/version
        (sub/'packs').mkdir(parents=True)
        for src in a.www.iterdir():
            if src.name!=version: (site/src.name).symlink_to(src.resolve())
        for src in packs.parent.iterdir():
            if src.name!='packs': (sub/src.name).symlink_to(src.resolve())
        for name in ['base','certs']:
            (sub/'packs'/f'{name}.pack').symlink_to((packs/f'{name}.pack').resolve())
        (sub/'packs/world.pack').symlink_to(a.pack.resolve())
        (sub/'packs/library_probe.pack').write_bytes(overlay(a.photo))
        a.engine=hashlib.sha256((sub/'luanti.wasm').read_bytes()).hexdigest()
        with http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Serve,directory=site)) as s:
            bg=threading.Thread(target=s.serve_forever,daemon=True); bg.start()
            try:
                asyncio.run(shoot(f'http://127.0.0.1:{s.server_port}/?go&packs=world,library_probe&world=/luanti/worlds/njupt&name=reviewer&storage=memory&lang=en',a))
            finally:s.shutdown();bg.join()
if __name__=='__main__': main()
