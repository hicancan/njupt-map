// Optional hardware acceptance: Node 22+ and Chrome, an SDK build and compiled terrain.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {spawn,spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {mkdtemp,readFile,mkdir,rm,writeFile} from 'node:fs/promises';
import http from 'node:http';
import {tmpdir} from 'node:os';
import path from 'node:path';

const [chrome,sdk,data,out,...args] = process.argv.slice(2);
if (!out) throw Error('Usage: node tests/camera-browser.mjs CHROME SDK TERRAIN_DATA OUT [WebGPU WebGL2]');
const root=path.resolve(sdk);
const mode=args.length?args:['WebGPU','WebGL2'];
const assets=Object.fromEntries(await Promise.all(['manifest.json','twin.pack'].map(async f=>[f,await readFile(path.join(data,f))])));
const loaded=JSON.parse(assets['manifest.json']);
assert.ok(loaded.vertical_datum,'acceptance requires terrain-enabled v2 data');
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const exact=(a,b,error,label)=>assert.ok(Math.abs(a-b)<=error,`${label}: ${a} vs ${b}, tolerance ${error}`);
async function until(fn,ms=15000) {
  const end=Date.now()+ms;
  do { const v=await fn();if(v)return v;await sleep(45); } while(Date.now()<end);
  throw Error('Browser condition timed out');
}
await mkdir(out,{recursive:true});
const page='<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1"><style>body{margin:0}canvas{position:fixed;inset:17px 21px;width:calc(100% - 42px);height:calc(100% - 34px)}</style><canvas aria-label="Campus"></canvas>';
const server=http.createServer(async(req,res)=>{
  const name=new URL(req.url,'http://localhost').pathname;
  try {
    if (name==='/') return res.writeHead(200,{'Content-Type':'text/html'}).end(page);
    const bytes=assets[name.slice(1)];
    if (name==='/manifest.json') return res.writeHead(200,{'Content-Type':'application/json'}).end(bytes);
    if (name==='/twin.pack') {
      const range=/^bytes=(\d+)-(\d+)$/.exec(req.headers.range || '');
      if (!range || +range[1]>+range[2] || +range[2]>=bytes.length) return res.writeHead(416).end();
      const [a,b]=range.slice(1).map(Number);
      return res.writeHead(206,{'Content-Range':`bytes ${a}-${b}/${bytes.length}`}).end(bytes.subarray(a,b+1));
    }
    const local=path.resolve(root,'.'+name);
    if (!local.startsWith(root+path.sep)) return res.writeHead(404).end();
    const mime={'.js':'text/javascript','.mjs':'text/javascript','.wasm':'application/wasm'};
    return res.writeHead(200,{'Content-Type':mime[path.extname(local)] ?? 'application/octet-stream'}).end(await readFile(local));
  } catch(e) { if (!res.headersSent) res.writeHead(404);res.end(); }
});
server.listen(0,'127.0.0.1');await once(server,'listening');
try {
  for (const backend of mode) await probe(backend,`http://127.0.0.1:${server.address().port}/`);
} finally { server.closeAllConnections();await new Promise(resolve=>server.close(resolve)); }

async function probe(backend,url) {
  const user=await mkdtemp(path.join(tmpdir(),'campus-camera-'));
  const child=spawn(path.resolve(chrome),['--headless=new','--user-data-dir='+user,'--no-sandbox',
    '--remote-debugging-port=0','--disable-extensions','--no-first-run','--disable-background-networking','about:blank'],{stdio:'ignore'});
  let ws; const errors=[];
  try {
    const port=await until(async()=>{
      try { return (await readFile(path.join(user,'DevToolsActivePort'),'utf8')).split(/\r?\n/)[0]; }
      catch { return null; }
    });
    const debug='http://127.0.0.1:'+port;
    const version=(await (await fetch(debug+'/json/version')).json()).Browser;
    const tab=(await (await fetch(debug+'/json/list')).json()).find(x=>x.type==='page');
    ws=new WebSocket(tab.webSocketDebuggerUrl);
    await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject;});
    let sequence=0;const pending=new Map();
    const cdp=(method,params={})=>new Promise((resolve,reject)=>{
      pending.set(++sequence,{resolve,reject});ws.send(JSON.stringify({id:sequence,method,params}));
    });
    ws.onmessage=e=>{
      const m=JSON.parse(e.data), pair=pending.get(m.id);
      if (pair) { pending.delete(m.id);if(m.error)pair.reject(Error(m.error.message));else pair.resolve(m.result); }
      if(m.method==='Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description);
    };
    const js=async expression=>{
      const r=await cdp('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});
      if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
      return r.result.value;
    };
    const screenshot=async name=>{
      const data=(await cdp('Page.captureScreenshot',{format:'png'})).data;
      await writeFile(path.join(out,`${backend}-${name}.png`),Buffer.from(data,'base64'));
    };
    const metrics=(width,height,mobile)=>cdp('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile});
    const mouse=(type,x,y,extra={})=>cdp('Input.dispatchMouseEvent',{type,x:x+21,y:y+17,...extra});
    const touch=(type,pts)=>cdp('Input.dispatchTouchEvent',{type,touchPoints:pts.map(([x,y],i)=>({x:x+21,y:y+17,id:i+1}))});
    await cdp('Page.enable');await cdp('Runtime.enable');await metrics(780,574,false);
    if(backend==='WebGL2')await cdp('Page.addScriptToEvaluateOnNewDocument',{source:"Object.defineProperty(navigator,'gpu',{value:undefined})"});
    await cdp('Page.navigate',{url});
    await until(()=>js("document.querySelector('canvas')!==null"));
    const [lng,lat]=loaded.origin_lonlat;
    const view={center:[lng-.00045,lat-.0049],zoom:18.7,bearing:-24,pitch:43};
    const init=await js(`(async()=>{
      const canvas=document.querySelector('canvas'), {attach}=await import('/twinview.js');
      window.base=${JSON.stringify(view)};
      window.r=await attach(canvas,{manifestUrl:'/manifest.json',packUrl:'/twin.pack',camera:base,
        cameraLimits:{minZoom:13.5,maxZoom:21,maxPitch:72}});
      window.eventLog=[]; window.frames=0;
      window.releaseSample=null;
      canvas.addEventListener('pointerup',()=>{window.releaseSample=r.getCenter();},{capture:true});
      for(const type of ['move','moveend'])r.on(type,event=>eventLog.push({type,camera:event.camera,t:performance.now()}));
      r.on('click',e=>eventLog.push({type:e.type,point:e.point,lngLat:e.lngLat,pick:r.pick(e.point.x,e.point.y)}));
      r.onFrame(s=>{window.stats=s;frames++;});
      window.settle=async()=>{for(let i=0;i<2;i++)await new Promise(requestAnimationFrame);};
      r.setTime(new Date('2026-06-21T12:00:00+08:00'));
      const after=r.getCamera();
      return {stats,camera:after,at:r.project(base.center),ground:r.groundHeight(base.center)};
    })()`);
    assert.equal(init.stats.backend,backend);
    assert.deepEqual(init.stats.viewportCss,[738,540]);
    assert.deepEqual(init.camera,view);
    assert.ok(Math.abs(init.ground)>1,`test anchor needs nonzero grade: ${init.ground}`);
    const pinned=[287,341];
    const wheelAt=await js(`r.unproject(${pinned.join(',')})`);
    assert.ok(wheelAt && Math.abs(wheelAt[2])>1,JSON.stringify(wheelAt));
    await mouse('mouseWheel',...pinned,{deltaX:0,deltaY:-170});
    await until(()=>js('r.getZoom()>base.zoom+.2'));
    const wheel=await js(`({zoom:r.getZoom(),at:r.project(${JSON.stringify(wheelAt)}),end:eventLog.filter(e=>e.type==='moveend').length})`);
    exact(wheel.at.x,pinned[0],.08,'wheel fixed terrain x');exact(wheel.at.y,pinned[1],.08,'wheel fixed terrain y');

    await js('r.jumpTo({...base,padding:{top:32,bottom:120,left:30,right:12}})');
    const padded=await js('r.project(base.center)');
    exact(padded.x,378,.02,'padding x');exact(padded.y,226,.02,'padding y');
    const fit=await js(`(() => {
      const b=[[base.center[0]-.0011,base.center[1]-.0011],[base.center[0]+.0011,base.center[1]+.0011]];
      r.jumpTo({...base,padding:0});
      const box=r.cameraForBounds(b,{padding:{top:36,bottom:170,left:20,right:36},bearing:31,pitch:45,maxZoom:19.1});
      r.jumpTo(box);
      const sampled=[];
      for(let x=0;x<=8;x++)for(let y=0;y<=8;y++){
        const at=[b[0][0]+(b[1][0]-b[0][0])*x/8,b[0][1]+(b[1][1]-b[0][1])*y/8];
        sampled.push(r.project(at));
      }
      return {box,sampled:sampled.filter(Boolean)};
    })()`);
    assert.equal(fit.box.pitch,45);assert.equal(fit.box.bearing,31);assert.ok(fit.box.zoom<=19.1 && fit.sampled.length>50);
    assert.ok(fit.sampled.every(p=>p.x>=19.9&&p.x<=702.1&&p.y>=35.9&&p.y<=370.1));
    const motion=await js(`(async()=>{
      await settle();
      eventLog.length=0;
      const before=performance.now();
      r.flyTo({...base,curve:1.3,duration:1050,essential:true});
      while(!eventLog.some(e=>e.type==='moveend'))await new Promise(requestAnimationFrame);
      const done=eventLog.at(-1), flyMoves=eventLog.filter(e=>e.type==='move').length;
      eventLog.length=0;
      r.easeTo({bearing:18,pitch:57,duration:800,essential:true});
      while(!eventLog.some(e=>e.type==='moveend'))await new Promise(requestAnimationFrame);
      return {elapsed:done.t-before,flyMoves,final:eventLog.at(-1).camera};
    })()`);
    assert.ok(motion.flyMoves>=2 && motion.elapsed>=1048,JSON.stringify(motion));
    assert.equal(motion.final.bearing,18);assert.equal(motion.final.pitch,57);

    await js('r.jumpTo(base);eventLog.length=0;settle()');
    await mouse('mousePressed',345,298,{button:'left',buttons:1,clickCount:1});
    for(let i=1;i<=4;i++){await mouse('mouseMoved',345+i*13,298+i*4,{button:'left',buttons:1});await sleep(21);}
    await mouse('mouseReleased',397,314,{button:'left',buttons:0,clickCount:1});
    const beforeInertia=await js('releaseSample');
    await until(()=>js("eventLog.some(e=>e.type==='moveend')"));
    const pan=await js('({center:r.getCenter(),clicks:eventLog.filter(e=>e.type==="click").length})');
    assert.notDeepEqual(pan.center,view.center);
    pan.coasted=pan.center.some((value,i)=>Math.abs(value-beforeInertia[i])>1e-8);
    if (!process.env.CAMERA_ALLOW_SLOW_INPUT) assert.ok(pan.coasted,'mouse release should retain recent fast pan velocity');
    assert.equal(pan.clicks,0);
    const rotate=async(button,modifiers)=>{
      await js('r.jumpTo(base)');
      const buttons=button==='left'?1:2;
      await mouse('mousePressed',360,314,{button,buttons,modifiers});
      await mouse('mouseMoved',390,288,{button,buttons,modifiers});
      await mouse('mouseReleased',390,288,{button,buttons:0,modifiers});
      return js('({bearing:r.getBearing(),pitch:r.getPitch()})');
    };
    const right=await rotate('right',0), ctrl=await rotate('left',2);
    assert.notEqual(right.bearing,view.bearing);assert.notEqual(right.pitch,view.pitch);
    assert.deepEqual(ctrl,right);
    await js('r.jumpTo(base);eventLog.length=0;settle()');
    await mouse('mousePressed',322,374,{button:'left',buttons:1,clickCount:1});
    await mouse('mouseReleased',322,374,{button:'left',buttons:0,clickCount:1});
    const click=await js('eventLog.find(e=>e.type==="click")');
    assert.deepEqual(click.point,{x:322,y:374});
    assert.ok(click.lngLat&&Math.abs(click.lngLat[2])>1);
    const projectedClick=await js(`r.project(${JSON.stringify(click.lngLat)})`);
    exact(projectedClick.x,322,.004,'click/height x');exact(projectedClick.y,374,.004,'click/height y');
    await screenshot('desktop');

    await metrics(426,732,true);
    await cdp('Emulation.setTouchEmulationEnabled',{enabled:true,maxTouchPoints:2});
    const resized=await js('r.resize();r.jumpTo(base);r.project(base.center)');
    exact(resized.x,192,.004,'resized x');exact(resized.y,349,.004,'resized y');
    await touch('touchStart',[[100,390],[250,390]]);
    await touch('touchMove',[[70,359],[270,415]]);
    await js('settle()');await touch('touchEnd',[]);
    const pinch=await js('({zoom:r.getZoom(),bearing:r.getBearing()})');
    assert.ok(pinch.zoom>view.zoom+.2 && Math.abs(pinch.bearing-view.bearing)>9,JSON.stringify(pinch));
    await js('r.jumpTo(base);settle()');
    await touch('touchStart',[[100,460],[250,460]]);
    await touch('touchMove',[[100,415],[250,413]]);
    await js('settle()');await touch('touchEnd',[]);
    const tilt=await js('r.getCamera()');
    assert.ok(tilt.pitch>view.pitch+15,JSON.stringify(tilt));
    exact(tilt.zoom,view.zoom,.00001,'two-finger pitch zoom');
    await screenshot('touch-emulation');
    const stats=await js('stats');
    assert.equal(stats.error,null);assert.ok(stats.chunksLoaded>0);
    const dispose=await js(`(() => {
      const c=document.querySelector('canvas'); r.dispose();
      return [c.style.touchAction,c.hasAttribute('tabindex')];
    })()`);
    assert.deepEqual(dispose,['',false]);assert.deepEqual(errors,[]);
    const binary=await readFile(path.join(root,'pkg',backend==='WebGPU'?'webgpu-only':'dual','twinview_bg.wasm'));
    const report={backend,version,terrainDatum:loaded.vertical_datum,wasmSha256:sha(binary),sceneSha256:sha(assets['twin.pack']),
      manifestSha256:sha(assets['manifest.json']),init,wheelAt,wheel,padded,fit:fit.box,motion,pan,right,ctrl,click,resized,pinch,tilt,stats};
    await writeFile(path.join(out,backend+'.json'),JSON.stringify(report,null,2));
    console.log(backend,'wheel / negative-grade click / fit / padded lens / desktop drag / touch / resize passed');
  } catch(e) {
    console.error(backend,e.message,errors.slice(0,5));throw e;
  } finally {
    ws?.close();
    if (child.pid&&child.exitCode===null) {
      if(process.platform==='win32')spawnSync('taskkill',['/PID',String(child.pid),'/T','/F'],{stdio:'ignore'});
      else child.kill();
    }
    await rm(user,{recursive:true,force:true,maxRetries:4,retryDelay:200}).catch(()=>{});
  }
}
