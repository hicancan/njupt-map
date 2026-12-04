"""Offline Linux desktop smoke benchmark at a repeatable fixed library camera.

Serve an unchanged released SDK and the unchanged campus pack over loopback.
Requires playwright+psutil; --chrome is a local Chrome for Testing executable.
Numbers on a software adapter are not product-hardware timings.
"""
import argparse
import hashlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
from threading import Thread
import time
from urllib.parse import urlsplit

import psutil
from playwright.sync_api import sync_playwright

CAM = {"center":[118.92690826,32.11401913],"zoom":18.3,"bearing":0,"pitch":48}
MIME = {".json":"application/json",".js":"text/javascript",".mjs":"text/javascript",".wasm":"application/wasm"}


def serve(sdk, pack):
    meta=json.loads((pack/"manifest.json").read_bytes())
    key=meta["buildings"].index("仙林/图书馆")
    subject=[i for i,c in enumerate(meta["chunks"]) if key in c["buildings"]]
    if not subject:raise ValueError("the manifest has no library detail chunk")
    class Files(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            name = urlsplit(self.path).path
            if name == "/":
                body = ("""<!doctype html><style>*{margin:0}canvas{display:block;width:100vw;height:100vh}</style>
<canvas></canvas><script type="module">
addEventListener('unhandledrejection', e=>window.err=String(e.reason));
addEventListener('error', e=>window.err=String(e.message));
const subject=SUBJECT,committed=new Set();let needed=[],active=null,previous=null;
for(const variant of ['dual','webgpu-only']){
 const {Viewer}=await import('/sdk/pkg/'+variant+'/twinview.js');
 for(const key of ['needed','begin_detail','finish_detail']){
  const original=Viewer.prototype[key];Viewer.prototype[key]=function(...args){
    const result=original.apply(this,args);
    if(key==='needed')needed=Array.from(result);
    if(key==='begin_detail')active=args[0];
    if(key==='finish_detail'){committed.add(active);active=null}
    return result;
  };
 }
}
const {attach}=await import('/sdk/twinview.js');
const view=await attach(document.querySelector('canvas'),{manifestUrl:'/manifest.json',packUrl:'/twin.pack',camera:CAM});
view.setTime?.(new Date('2026-12-04T04:00:00Z'));
window.view=view;window.samples=[];view.onFrame(s=>{
 window.stats=s;window.workingSet={needed,committed:[...committed],subject};
 if(!subject.every(i=>committed.has(i)) || !needed.every(i=>committed.has(i))){previous=null;window.samples=[];return}
 const now=performance.now();if(previous!==null&&window.samples.length<17)window.samples.push(now-previous);
 previous=now;
});
</script>""".replace("camera:CAM", "camera:"+json.dumps(CAM)).replace("=SUBJECT", "="+json.dumps(subject))).encode()
                self.send_response(200); self.send_header("Content-type","text/html"); self.end_headers(); self.wfile.write(body); return
            p = ((sdk/name[5:]).resolve() if name.startswith("/sdk/")
                 else (pack/name.lstrip("/")).resolve())
            if not ((name.startswith("/sdk/") and p.is_relative_to(sdk)) or
                    (name in ("/manifest.json","/twin.pack") and p.is_relative_to(pack))) or not p.is_file():
                self.send_error(404); return
            data=p.read_bytes()
            match = re.fullmatch(r"bytes=(\d+)-(\d+)",self.headers.get("Range",""))
            if name=="/twin.pack" and match:
                lo, hi = map(int,match.groups())
                if not 0<=lo<=hi<len(data):
                    self.send_error(416);return
                self.send_response(206);self.send_header("Content-Range",f"bytes {lo}-{hi}/{len(data)}");data=data[lo:hi+1]
            else:
                self.send_response(200)
            self.send_header("Content-Type",MIME.get(p.suffix,"application/octet-stream"))
            self.send_header("Content-Length",str(len(data)));self.end_headers()
            try:self.wfile.write(data)
            except (ConnectionResetError,BrokenPipeError):pass
    return ThreadingHTTPServer(("127.0.0.1",0),Files)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("pack","sdk","chrome","out"):p.add_argument(name,type=Path)
    p.add_argument("--webgl2", action="store_true", help="simulate absence of WebGPU to select the public dual-backend fallback")
    p.add_argument("--settle-timeout",type=int,default=180)
    args=p.parse_args()
    sdk,pack=args.sdk.resolve(),args.pack.resolve()
    args.out.mkdir(parents=True,exist_ok=True)
    server=serve(sdk,pack);Thread(target=server.serve_forever,daemon=True).start()
    peak_rss=0
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=str(args.chrome.resolve()),
                args=["--enable-unsafe-webgpu","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
            try:
                page=browser.new_page(viewport={"width":480,"height":270},device_scale_factor=1)
                if args.webgl2:
                    page.add_init_script("Object.defineProperty(navigator,'gpu',{value:undefined,configurable:true})")
                page.on("pageerror", lambda error: print("page error:",error,flush=True))
                page.on("requestfailed", lambda request: print("request failed:",request.url,request.failure,flush=True))
                page.on("console", lambda msg: print("browser:",msg.type,msg.text,flush=True) if msg.type in ("error","warning") else None)
                page.goto(f"http://127.0.0.1:{server.server_port}/")
                start=time.monotonic(); st=None; samples=[]; working=None
                while time.monotonic()-start<args.settle_timeout:
                    st,err,samples,working=page.evaluate("() => [window.stats || null,window.err || null,window.samples || [],window.workingSet || null]")
                    if err or (st and st["error"]):raise RuntimeError(err or st["error"])
                    procs = psutil.Process().children(recursive=True)
                    rss=0
                    for proc in procs:
                        try:
                            if Path(proc.exe()).name==args.chrome.name:rss+=proc.memory_info().rss
                        except (psutil.NoSuchProcess,psutil.AccessDenied): pass
                    peak_rss=max(peak_rss,rss)
                    if st and len(samples)>=17:break
                    page.wait_for_timeout(500)
                if len(samples)<17:raise RuntimeError(f"visible set did not settle: {st}, {working}")
                cdp=page.context.new_cdp_session(page);heap=cdp.send("Runtime.getHeapUsage")
                receipt={"browser":browser.version,"sdk_revision":(sdk/"REVISION").read_text().strip(),
                         "camera":CAM,"webgpu_hidden_for_fallback":args.webgl2,"sample_rule":"15 consecutive frame callback intervals (after two warmups), once all current camera-selected chunks and the library chunk are committed",
                         "pack_sha256":hashlib.sha256((pack/"twin.pack").read_bytes()).hexdigest(),
                         "frame_stats":st,"working_set":working,"interval_ms":samples[2:17],
                         "median_frame_interval_ms":sorted(samples[2:17])[7],"p95_frame_interval_ms":max(samples[2:17]),
                         "browser_process_tree_peak_rss_bytes":peak_rss,
                         "rss_note":"sum of RSS across this dedicated Chrome tree, includes shared pages more than once; 500ms polling",
                         "main_js_heap_after":heap}
                (args.out/"runtime.json").write_text(json.dumps(receipt,indent=2)+"\n")
                try:page.screenshot(path=str(args.out/"library-runtime.png"),timeout=15000)
                except Exception as exc:
                    (args.out/"screenshot-error.txt").write_text(str(exc)+"\n",encoding="utf-8")
                    print(f"screenshot unavailable: {exc}",flush=True)
                print(json.dumps({k:st[k] for k in ("backend","adapter","fps","p95FrameMs",
                                        "chunksLoaded","chunksTotal")}),peak_rss)
            finally:browser.close()
    finally:server.shutdown();server.server_close()


if __name__=="__main__":main()
