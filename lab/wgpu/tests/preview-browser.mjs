// Run with Node 22+ and Chrome. The sandboxed profiles are separate from the user's browser.
import assert from 'node:assert/strict';
import {spawn,spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {mkdtemp,readFile,mkdir,rm,writeFile,readdir} from 'node:fs/promises';
import http from 'node:http';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {gzipSync} from 'node:zlib';

const [chrome, site, out, ...modes] = process.argv.slice(2);
if (!out) throw Error('Usage: node tests/preview-browser.mjs CHROME SITE OUT [range full refused]');
const run = modes.length ? modes : ['range','full','refused'];
const sleep = ms => new Promise(resolve => setTimeout(resolve,ms));
async function until(fn, ms = 24000) {
  const end = Date.now()+ms;
  let last;
  while (Date.now() < end) {
    try { const v = await fn(); if (v) return v; } catch (error) { last = error; }
    await sleep(100);
  }
  throw Error('Timed out' + (last ? ': ' + last.message : ''));
}
const asset = new Map(), mime = {'.html':'text/html; charset=utf-8','.js':'text/javascript',
  '.mjs':'text/javascript','.css':'text/css','.json':'application/json','.wasm':'application/wasm'};
async function walk(dir, sub = '') {
  for (const e of await readdir(dir,{withFileTypes:true})) {
    const name = sub+e.name;
    if (e.isDirectory()) await walk(path.join(dir,e.name), name+'/');
    else if (e.isFile()) {
      const raw = await readFile(path.join(dir,e.name));
      asset.set(name,{raw,gzip:gzipSync(raw,{level:9})});
    }
  }
}
await walk(site);
// Optional offline reference: point to an official MapLibre GL JS browser bundle.
if (process.env.MAPLIBRE_JS) {
  const raw = await readFile(process.env.MAPLIBRE_JS);
  asset.set('_reference-maplibre.js',{raw,gzip:gzipSync(raw,{level:9})});
}
await mkdir(out,{recursive:true});
for (const mode of run) {
  assert.ok(['range','full','refused'].includes(mode));
  const request = [];
  const prefix = '/campus/review/';
  const server = http.createServer((req,res) => {
    const pathname = new URL(req.url,'http://127.0.0.1').pathname;
    if (!pathname.startsWith(prefix)) { res.writeHead(404).end(); return; }
    const name = pathname.slice(prefix.length) || 'index.html';
    const file = asset.get(name);
    if (!file) { res.writeHead(404).end(); return; }
    const headers = {'Content-Type':mime[path.extname(name)] || 'application/octet-stream',
      'Cache-Control':'no-store', 'Vary':'Accept-Encoding'};
    let body, code = 200;
    if (mode !== 'full' && req.headers.range) {
      const match = /^bytes=(\d+)-(\d+)$/.exec(req.headers.range);
      if (!match || +match[1] > +match[2] || +match[2] >= file.raw.length) {
        res.writeHead(416).end(); return;
      }
      const a = +match[1], b = +match[2];
      headers['Accept-Ranges'] = 'bytes';
      headers['Content-Range'] = `bytes ${a}-${b}/${file.raw.length}`;
      body = file.raw.subarray(a,b+1);
      code = 206;
    } else if (!name.endsWith('.pack') && /gzip/.test(req.headers['accept-encoding'] || '')) {
      body = file.gzip; headers['Content-Encoding'] = 'gzip';
    } else body = file.raw;
    request.push({name,code,range:req.headers.range || null,acceptEncoding:req.headers['accept-encoding'] || null,
      encoding:headers['Content-Encoding'] || 'identity',
      body:body.length});
    res.writeHead(code,{...headers,'Content-Length':body.length}).end(body);
  });
  server.listen(0,'127.0.0.1');
  await once(server,'listening');
  try {
    await probe(mode,`http://127.0.0.1:${server.address().port}${prefix}`,request);
  } finally { server.closeAllConnections(); await new Promise(resolve => server.close(resolve)); }
}

async function probe(mode,url,requests) {
  const profile = await mkdtemp(path.join(tmpdir(),'campus-preview-test-'));
  const proc = spawn(path.resolve(chrome),['--headless=new','--user-data-dir='+profile,'--remote-debugging-port=0',
    '--remote-debugging-address=127.0.0.1','--disable-extensions','--no-first-run','--no-default-browser-check',
    '--disable-background-networking','--no-sandbox','--window-size=1024,800','about:blank'],{stdio:'ignore'});
  let socket;
  const exceptions = [];
  try {
    const port = await until(async () => (await readFile(path.join(profile,'DevToolsActivePort'),'utf8')).split(/\r?\n/)[0]);
    const endpoint = 'http://127.0.0.1:'+port, version = await (await fetch(endpoint+'/json/version')).json();
    const tab = await until(async () => (await (await fetch(endpoint+'/json/list')).json()).find(r=>r.type === 'page'));
    socket = new WebSocket(tab.webSocketDebuggerUrl);
    await new Promise((resolve,reject) => {socket.onopen=resolve;socket.onerror=reject;});
    let seq = 0; const pending = new Map();
    const cdp = (method,params={}) => new Promise((resolve,reject) => {
      const id = ++seq; pending.set(id,{resolve,reject}); socket.send(JSON.stringify({id,method,params}));
    });
    socket.onmessage = event => {
      const m = JSON.parse(event.data);
      if (m.id) {
        const p = pending.get(m.id); pending.delete(m.id);
        if (m.error) p?.reject(Error(m.error.message)); else p?.resolve(m.result);
      }
      if (m.method === 'Runtime.exceptionThrown') exceptions.push(m.params.exceptionDetails.exception?.description);
    };
    const js = async expression => {
      const r=await cdp('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
      if (r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
      return r.result.value;
    };
    const picture = async suffix => {
      const img=await cdp('Page.captureScreenshot',{format:'png'});
      await writeFile(path.join(out,mode+suffix+'.png'),Buffer.from(img.data,'base64'));
    };
    const mobile = mode === 'full', fallback = mode !== 'range';
    await cdp('Page.enable'); await cdp('Runtime.enable'); await cdp('Network.enable');
    await cdp('Network.setCacheDisabled',{cacheDisabled:true});
    await cdp('Emulation.setDeviceMetricsOverride',mobile
      ? {width:393,height:760,deviceScaleFactor:2.5,mobile:true}
      : {width:1000,height:680,deviceScaleFactor:1,mobile:false});
    if (mobile) await cdp('Emulation.setTouchEmulationEnabled',{enabled:true,maxTouchPoints:2});
    const init = [
      "document.addEventListener('DOMContentLoaded',()=>{window.originalCanvas=document.querySelector('canvas');});",
      `Object.defineProperty(window,'campusDemo',{configurable:true,set(d){
        Object.defineProperty(window,'campusDemo',{value:d,configurable:true,writable:true});
        let first = true;
        d.renderer.onFrame(s=>{
          if (first) {
            first=false;
            window.firstReport={stats:s,resources:[...performance.getEntriesByType('navigation'),...performance.getEntriesByType('resource')]
              .map(r=>({url:new URL(r.name).pathname,body:r.encodedBodySize,transfer:r.transferSize}))};
          }
          window.previewReport=s;
        });
      }});`,
    ];
    if (mobile) init.push("Object.defineProperty(navigator,'gpu',{value:undefined})");
    if (mode === 'refused') init.push("Object.defineProperty(navigator.gpu,'requestAdapter',{value:async()=>null})");
    await cdp('Page.addScriptToEvaluateOnNewDocument',{source:init.join(';')});
    await cdp('Browser.grantPermissions',{origin:new URL(url).origin,permissions:['clipboardReadWrite','clipboardSanitizedWrite']});
    await cdp('Page.navigate',{url});
    await until(async () => {
      const error=await js(`window.previewReport?.error || (document.querySelector('#startup')?.dataset.kind==='error' && document.querySelector('#status')?.textContent)`);
      if (error) throw Error(error);
      return js('window.campusDemo?.state.labels_loaded && window.campusDemo.state.visible_labels > 0 && window.previewReport?.firstDetailMs !== null && window.previewReport?.sampleFrames > 5');
    },35000);
    const dayStart = await js('window.previewReport');
    const first = await js('window.firstReport');
    assert.equal(await js('document.querySelector("#time-mode").textContent'),'跟随现在');
    assert.equal(await js('isSecureContext && window.originalCanvas === document.querySelector("canvas")'),true);
    assert.equal(dayStart.backend,fallback?'WebGL2':'WebGPU');
    assert.ok(dayStart.fps>0 && dayStart.p95FrameMs>0 && dayStart.chunksLoaded > 0);
    const methods=['setCamera','getCamera','setTime','setRoomStates','setHighlight','pick','project','onFrame','dispose'];
    assert.equal(await js(`${JSON.stringify(methods)}.every(m=>typeof window.campusDemo.renderer[m]==='function')`),true);
    assert.ok(await js('window.campusDemo.state.visible_labels > 0'));
    const camera = 'window.campusDemo.renderer.getCamera()';
    const selection = 'window.campusDemo.state.selection';
    const projection = await js(`(()=>{
      const r=window.campusDemo.renderer, save=r.getCamera();
      r.setCamera({...save,bearing:90,pitch:0});
      const up=r.project([save.center[0]+.00008,save.center[1],0]);
      const point=r.project([...save.center,0]);
      const snapshot=r.getCamera(); snapshot.center[0]=0;
      const center=r.getCamera().center[0];
      const invalid=r.pick(-1,-1);
      const unknown=r.setHighlight('not-a-canonical-id');
      r.setRoomStates(new Map([['仙林/教3-601','busy'],['not-a-room','lit']]));
      r.setCamera(save);
      return {up,point,center,invalid,unknown};
    })()`);
    assert.ok(Math.abs(projection.point.x-dayStart.viewportCss[0]/2)<.01);
    assert.ok(Math.abs(projection.point.y-dayStart.viewportCss[1]/2)<.01);
    assert.ok(projection.up.y<projection.point.y && Math.abs(projection.up.x-projection.point.x)<.08);
    assert.notEqual(projection.center,0);
    assert.deepEqual(projection.invalid,{building:null,room:null});
    assert.equal(projection.unknown,false);
    const setQuery = async value => {
      await js(`(()=>{const e=document.querySelector('#search-input'); e.focus();e.value=${JSON.stringify(value)};
        e.dispatchEvent(new Event('input',{bubbles:true}));document.querySelector('#search-form').requestSubmit();})()`);
      await sleep(990);
    };
    const initial = await js(camera);
    await setQuery('教学楼3');
    assert.equal(await js(selection+'?.id'),'仙林/教3');
    assert.equal(await js('document.querySelector("#entity-kicker").textContent'),'教学楼');
    assert.ok(await js('document.querySelector("#selection-outline path").getAttribute("d").length>0'));
    const b = await js(camera);
    assert.notDeepEqual(b.center,initial.center);
    const canPick = await js(`(()=>{const w=innerWidth,h=innerHeight;
      for(const y of [.44,.48,.51,.55,.58]) for(const x of [.44,.48,.5,.54,.57]) {
        if(document.elementFromPoint(w*x,h*y)?.tagName==='CANVAS' && window.campusDemo.renderer.pick(w*x,h*y).building==='仙林/教3')
          return [Math.round(w*x),Math.round(h*y)];
      }
    })()`);
    assert.ok(canPick,'no visible test tap found');
    await js('document.querySelector("#close-card").click()');
    if (mobile) {
      await cdp('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:canPick[0],y:canPick[1],id:1}]});
      await cdp('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
    } else {
      const [x,y] = canPick;
      await cdp('Input.dispatchMouseEvent',{type:'mousePressed',x,y,button:'left',buttons:1,clickCount:1});
      await cdp('Input.dispatchMouseEvent',{type:'mouseReleased',x,y,button:'left',buttons:0,clickCount:1});
    }
    assert.equal(await js(selection+'?.id?.split("-")[0]'),'仙林/教3','real canvas picking');
    await setQuery('教３—６０１');
    assert.equal(await js(selection+'?.id'),'仙林/教3-601');
    assert.equal(await js(selection+'?.floor'),'6');
    assert.ok(await js('document.querySelector(".room").getAttribute("d").length>0'));
    assert.equal(await js('document.querySelector("#room-demo").hidden'),false);
    await js(`(()=>{const s=document.querySelector('#room-state');s.value='free';s.dispatchEvent(new Event('change'));})()`);
    let touch;
    if (mobile) {
      const touchEvent = (type,...p) => cdp('Input.dispatchTouchEvent',{
        type,touchPoints:p.map(([x,y],i)=>({x,y,id:i+1}))});
      const before=await js(camera);
      await touchEvent('touchStart',[160,350]); await touchEvent('touchMove',[198,367]);
      await sleep(140); await touchEvent('touchEnd');
      const pan=await js(camera);
      await touchEvent('touchStart',[135,345],[240,345]); await touchEvent('touchMove',[104,347],[270,397]);
      await sleep(140);
      await touchEvent('touchMove',[104,394],[270,444]);
      await sleep(140); await touchEvent('touchEnd');
      const after=await js(camera);
      assert.notDeepEqual(pan.center,before.center);
      assert.ok(after.zoom>pan.zoom+.15 && Math.abs(after.bearing-pan.bearing)>10 && Math.abs(after.pitch-pan.pitch)>3);
      assert.equal(await js(selection+'?.id'),'仙林/教3-601');
      touch={before,pan,after};
    }
    const setTime = async minute => {
      await js(`(()=>{const e=document.querySelector('#time');e.value=${minute};e.dispatchEvent(new Event('input'));})()`);
      await sleep(500);
      return js('window.previewReport.sceneTime');
    };
    const noon=await setTime(12*60);
    assert.equal(await js('document.querySelector("#time-value").textContent'),'12:00');
    await picture('-noon');
    const night=await setTime(22*60);
    assert.equal(await js('document.querySelector("#time-value").textContent'),'22:00');
    assert.notEqual(noon,night); await picture('-night');
    await js('document.querySelector("#time-now").click()');
    assert.equal(await js('document.querySelector("#time-mode").textContent'),'跟随现在');
    await js('document.querySelector("#copy-metrics").click()');
    await until(()=>js("['已复制','请手动复制下方 JSON'].includes(document.querySelector('#copy-status').textContent)"));
    const copied = JSON.parse(await js(`document.querySelector('#copy-text').hidden ?
      navigator.clipboard.readText() : document.querySelector('#copy-text').value`));
    assert.equal(copied.backend,dayStart.backend);
    assert.ok(copied.fps>0 && (copied.p95FrameMs ?? copied.p95_frame_ms) > 0 && (copied.chunksLoaded ?? copied.chunks_loaded) > 0);
    const state=await js('window.previewReport');
    assert.deepEqual(exceptions,[]);
    assert.equal(state.error,null);
    assert.equal(first.stats.packRequests,1);
    assert.equal(first.stats.chunksLoaded,0);
    assert.equal(first.stats.packMode,mode === 'full' ? 'full' : 'range');
    const variants=requests.filter(r=>r.name.endsWith('.wasm')).map(r=>r.name.split('/')[1]);
    assert.deepEqual(variants, mode === 'refused' ? ['webgpu-only','dual'] : mobile ? ['dual'] : ['webgpu-only']);
    assert.equal(requests.filter(r=>r.name==='data/manifest.json').length,1);
    const packs=requests.filter(r=>r.name.endsWith('.pack'));
    const manifest=JSON.parse(asset.get('data/manifest.json').raw);
    assert.equal(packs[0].range,`bytes=0-${manifest.eager.length-1}`);
    assert.equal(manifest.format,'njupt-twin/2');
    assert.equal(packs[0].encoding,'identity');
    if (mobile) {
      assert.equal(packs.length,1);
      assert.equal(packs[0].code,200);
      assert.equal(packs[0].body,asset.get('data/twin.pack').raw.length);
      assert.equal(first.stats.sceneBytes,asset.get('data/twin.pack').raw.length+asset.get('data/manifest.json').raw.length);
    } else {
      assert.ok(packs.length>=3 && packs.every(r=>r.code===206 && !r.range.includes(',')));
      assert.equal(packs[0].body,manifest.eager.length);
      assert.equal(first.stats.sceneBytes,manifest.eager.length+asset.get('data/manifest.json').raw.length);
    }
    const eagerBodyBytes=first.resources.reduce((sum,r)=>sum+r.body,0);
    assert.ok(eagerBodyBytes>0);
    assert.ok(first.resources.every(r=>!/(interface\.mjs|labels\.json)$/.test(r.url)));
    assert.ok(first.resources.filter(r=>r.url.endsWith('.pack')).length===1);
    let maplibre=null;
    if (mode==='range' && process.env.MAPLIBRE_JS) {
      maplibre=await js(`(async()=>{
        const s=document.createElement('script');s.src='./_reference-maplibre.js';
        await new Promise((ok,no)=>{s.onload=ok;s.onerror=no;document.head.append(s)});
        const r=window.campusDemo.renderer, initial=r.getCamera();
        const div=document.createElement('div'), canvas=document.querySelector('canvas');
        Object.assign(div.style,{position:'absolute',left:'-300vw',top:'0',width:canvas.clientWidth+'px',height:canvas.clientHeight+'px'});
        document.body.append(div);
        const map=new maplibregl.Map({container:div,style:{version:8,sources:{},layers:[]},
          attributionControl:false,interactive:false,maxPitch:85});
        const cases=[];
        try {
          for (const [bearing,pitch,zoom] of [[0,0,17.0],[90,0,17.4],[32,53,17.8],[-118,65,18]]) {
            const pose={...initial,zoom,bearing,pitch};map.jumpTo(pose);r.setCamera(pose);
            for (const [a,b] of [[0,0],[.00015,0],[-.00019,.00012],[.00028,.0003]]) {
              const ll=[pose.center[0]+a,pose.center[1]+b];
              const reference=map.project(ll), result=r.project([...ll,0]);
              cases.push({bearing,pitch,zoom,offset:[a,b],error_px:Math.hypot(reference.x-result.x,reference.y-result.y)});
            }
          }
          return {version:(maplibregl.getVersion?.() || maplibregl.version || '5.x'),cases};
        } finally {map.remove();div.remove();r.setCamera(initial);}
      })()`);
      assert.ok(Math.max(...maplibre.cases.map(c=>c.error_px))<1.6,JSON.stringify(maplibre));
    }
    await js('window.campusDemo.renderer.dispose()');
    await writeFile(path.join(out,mode+'.json'),JSON.stringify({verification:mobile?'desktop portrait touch emulation':'desktop',
      browser:version.Browser,state,copied,noon,night,touch,projection,maplibre,first,eagerBodyBytes,requests,exceptions},null,2));
    console.log(mode,dayStart.backend,eagerBodyBytes,'network bytes at first presentation;',
      state.chunksLoaded+'/'+state.chunksTotal,'chunks');

  } finally {
    socket?.close();
    if (proc.pid && proc.exitCode === null) {
      if (process.platform === 'win32') spawnSync('taskkill',['/PID',String(proc.pid),'/T','/F'],{stdio:'ignore'});
      else proc.kill();
    }
    await rm(profile,{recursive:true,force:true,maxRetries:4,retryDelay:200}).catch(()=>{});
  }
}
