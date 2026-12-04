"""Optional full-SDK software-renderer smoke. Requires a built twinview npm package,
a Chrome headless executable, and the Python packages playwright and psutil.
Only serves the named local files on a private loopback port.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import threading
import time

HTML="""<meta charset=utf-8><style>*{margin:0}canvas{width:960px;height:540px;display:block}</style>
<canvas></canvas><script type=module>
const S=window.S={acks:[],sample:[],last:null,done:false};
addEventListener('error',e=>S.error=String(e.error||e.message));
addEventListener('unhandledrejection',e=>S.error=String(e.reason));
const orig=Worker.prototype.postMessage;
Worker.prototype.postMessage=function(msg,...rest){if(msg?.kind==='ack')S.acks.push(msg.id);return orig.call(this,msg,...rest)};
const manifest=await(await fetch('/manifest.json')).json();
let school=manifest.buildings.indexOf('仙林/教4');
S.target=manifest.chunks.map((c,i)=>c.buildings.includes(school)?i:-1).filter(i=>i>=0);
if(!S.target.length)throw Error('Building absent from manifest');
const {attach}=await import('/sdk/twinview.js');
const canvas=document.querySelector('canvas');
const cam={center:[118.925094,32.111621],zoom:17.8,pitch:48,bearing:145};
const r=await attach(canvas,{camera:cam,manifestUrl:'/manifest.json',packUrl:'/twin.pack',interactive:false});
r.setTime(new Date('2026-06-21T10:00:00+08:00'));
r.onFrame(s=>{S.last=s;if(s.error)S.error=String(s.error)});
const frame=()=>new Promise(requestAnimationFrame);
while(!S.target.every(i=>S.acks.includes(i))){if(S.error)throw Error(S.error);await frame()}
const gpu=canvas.getContext('webgpu')?.getConfiguration?.()?.device?.queue;
const gl=gpu?null:canvas.getContext('webgl2');
if(!gpu&&!gl)throw Error('Cannot fence the selected backend');
S.fence=gpu?'WebGPU queue completion':'WebGL2 finish';
const fence=()=>gpu?gpu.onSubmittedWorkDone():gl.finish();
for(let n=0;n<5;n++){await frame();await fence()}
for(let n=0;n<30;n++){
 const t=performance.now();r.jumpTo({...cam,bearing:145+n*.22});
 await frame();await fence();S.sample.push(performance.now()-t)
}
S.done=true;
</script>"""

def main():
    import psutil
    from playwright.sync_api import sync_playwright
    p=argparse.ArgumentParser(description=__doc__)
    for k in ['pack','sdk','chrome','out']:p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--timeout',type=float,default=300,help='Observation cutoff in seconds; target installation and all 30 fenced camera changes are required')
    p.add_argument('--webgl-fallback',action='store_true',help='Qualify the dual package without WebGPU on this test page')
    p.add_argument('--isolated-tile',action='store_true',help='Diagnostic only: keep the actual campus eager and shared palette but select only the teaching-four detail chunk')
    a=p.parse_args(); a.out.mkdir(parents=True,exist_ok=True)
    scene=(a.pack/'twin.pack').read_bytes();manifest=(a.pack/'manifest.json').read_bytes()
    base=json.loads(manifest);bid=base['buildings'].index('仙林/教4')
    source_indices=[i for i,c in enumerate(base['chunks']) if bid in c['buildings']]
    if not source_indices:raise ValueError('No teaching-four tile in actual manifest')
    source_tile_ids=[base['chunks'][i]['id'] for i in source_indices]
    if a.isolated_tile:
        # Repack spans contiguously without re-encoding any geometry. The SDK validates
        # every offset and the total in Content-Range; a shortened index alone is invalid.
        reduced=base;reduced['chunks']=[reduced['chunks'][i] for i in source_indices]
        spans=[reduced['eager'],reduced['palette'],*reduced['chunks']]
        parts=[];offset=0
        for entry in spans:
            i,n=entry['offset'],entry['length']
            parts.append(scene[i:i+n]);entry['offset']=offset;offset+=n
        scene=b''.join(parts)
        manifest=json.dumps(reduced,ensure_ascii=False,separators=(',',':')).encode()
    sdk=a.sdk.resolve()
    class Local(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_GET(self):
            key=self.path.partition('?')[0];code=200;headers={}
            if key=='/':b=HTML.encode();mime='text/html; charset=utf-8'
            elif key=='/manifest.json':b=manifest;mime='application/json'
            elif key=='/twin.pack':
                m=re.fullmatch(r'bytes=(\d+)-(\d+)',self.headers.get('Range',''))
                if not m:return self.send_error(416)
                i,j=map(int,m.groups())
                if not 0<=i<=j<len(scene):return self.send_error(416)
                b=scene[i:j+1];mime='application/octet-stream';code=206
                headers['Content-Range']=f'bytes {i}-{j}/{len(scene)}'
            elif key.startswith('/sdk/'):
                f=(sdk/key[5:]).resolve()
                if sdk not in f.parents or not f.is_file():return self.send_error(404)
                b=f.read_bytes();mime='application/wasm' if f.suffix=='.wasm' else 'text/javascript'
            else:return self.send_error(404)
            self.send_response(code);self.send_header('Content-Type',mime)
            for k,v in headers.items():self.send_header(k,v)
            self.send_header('Content-Length',str(len(b)));self.end_headers()
            try:self.wfile.write(b)
            except (BrokenPipeError,ConnectionResetError):pass

    server=ThreadingHTTPServer(('127.0.0.1',0),Local);server.daemon_threads=True
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with sync_playwright() as pw:
            flags=['--no-sandbox','--disable-dev-shm-usage','--disable-background-networking',
                   '--use-angle=swiftshader','--enable-unsafe-webgpu','--enable-unsafe-swiftshader']
            if not a.webgl_fallback:
                flags += ['--use-gl=angle','--enable-features=Vulkan','--use-vulkan=swiftshader',
                          '--disable-vulkan-surface','--ignore-gpu-blocklist']
            browser=pw.chromium.launch(executable_path=str(a.chrome),args=flags)
            try:
                page=browser.new_page(viewport={'width':960,'height':540},device_scale_factor=1)
                if a.webgl_fallback:page.add_init_script("Object.defineProperty(navigator,'gpu',{value:undefined,configurable:true})")
                page.goto('http://127.0.0.1:%s/'%server.server_port,wait_until='domcontentloaded')
                deadline=time.monotonic()+a.timeout;peak=0;selfprocess=psutil.Process()
                while True:
                    state=page.evaluate('()=>({done:!!window.S?.done,error:window.S?.error,last:window.S?.last,target:window.S?.target,acks:window.S?.acks?.length,targetAck:window.S?.target?.every(i=>S.acks.includes(i)),sampleFrames:window.S?.sample?.length})')
                    if state.get('error'):raise RuntimeError(state)
                    processes=[x for x in selfprocess.children(recursive=True) if 'chrome' in x.name()]
                    try:peak=max(peak,sum(x.memory_info().rss for x in processes if x.is_running()))
                    except psutil.NoSuchProcess:pass
                    if state['done']:break
                    if time.monotonic()>deadline:raise RuntimeError(f'No completed software render: {state}')
                    time.sleep(.1)
                state=page.evaluate('()=>S')
                x=sorted(state['sample'])
                result=dict(browser=browser.version,twinview_revision=(sdk/'REVISION').read_text().strip(),
                            isolated_teach4_tile=a.isolated_tile,forced_webgl_fallback=a.webgl_fallback,backend=state['last']['backend'],adapter=state['last']['adapter'],viewport=[960,540],
                            scene_time=state['last']['sceneTime'],sweep='30 updates, fixed center/zoom/pitch; bearing 145 + n*0.22 degrees',
                            fence=state['fence'],frame_interval_mean_ms=round(sum(x)/len(x),3),frame_interval_p95_ms=x[28],
                            frame_intervals_ms=state['sample'],source_tile_indices=source_indices,source_tile_ids=source_tile_ids,active_manifest_target_indices=state['target'],
                            installed_target_tiles=sorted(set(state['acks'])&set(state['target'])),
                            first_frame_ms=state['last']['firstFrameMs'],visible_scene_bytes=state['last']['sceneBytes'],
                            rss_sampled_peak_bytes=peak,rss_note='Sum of browser-process RSS, including shared pages; not GPU memory or a hardware-device benchmark.')
                (a.out/'browser-smoke.json').write_text(json.dumps(result,indent=2)+'\n')
                print(json.dumps(result,ensure_ascii=False),flush=True)
                try:
                    page.screenshot(path=str(a.out/'teach4-web.png'),timeout=15000)
                except Exception as exc:
                    print(f'Browser screenshot unavailable: {exc}; frame measurements were written.')
            finally:browser.close()
    finally:server.shutdown();server.server_close()

if __name__=='__main__':main()
