// Node 22+. All probes run serially against the included site and a fresh, isolated
// Chrome profile per case. No user Chrome profile or shared debugging port is used.
import assert from 'node:assert/strict';
import {spawn,spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {mkdtemp,readFile,writeFile,mkdir,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const [, ,chromeArg,data,site,out,...requested]=process.argv;
if(!out)throw Error('Usage: node tests/browser-smoke.mjs CHROME DATA SITE OUT [bench proof missing refused]');
const chrome=path.resolve(chromeArg),root=fileURLToPath(new URL('../',import.meta.url));
const cases=requested.length?requested:['bench','proof','missing','refused'];
for(const c of cases) assert.ok(['bench','proof','missing','refused'].includes(c),'invalid case');
await mkdir(out,{recursive:true});
const manifest=JSON.parse(await readFile(path.join(data,'manifest.json'),'utf8'));
assert.equal(manifest.format,'njupt-twin/2');
const manifestBytes=(await readFile(path.join(data,'manifest.json'))).length;
const start=Date.now(),sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function until(fn,limit=15000,interval=100){
  const end=Date.now()+limit;let last;
  while(Date.now()<end){try{const v=await fn();if(v)return v;}catch(e){last=e;}await sleep(interval);}
  throw Error('Timed out'+(last?': '+last:''));
}
const host=spawn(process.execPath,[path.join(root,'serve.mjs'),path.resolve(data),'0','127.0.0.1',path.resolve(site)],{stdio:['ignore','pipe','inherit']});
const lookup=path.resolve(out);
try {
  const port=String((await Promise.race([once(host.stdout,'data'),once(host,'exit').then(()=>{throw Error('host exited');})]))[0]).trim().split(/\s+/).pop();
  for(const c of cases)await probe(c,'http://127.0.0.1:'+port+'/');
} finally {host.kill();}
async function probe(c,url){
  const profile=await mkdtemp(path.join(tmpdir(),'campus-probe-'));
  const proc=spawn(chrome,['--headless=new','--user-data-dir='+profile,'--remote-debugging-port=0','--remote-debugging-address=127.0.0.1','--no-first-run','--no-default-browser-check','--disable-extensions','--disable-background-networking','--window-size=960,540','about:blank'],{stdio:'ignore'});
  let ws;
  try{
    const port=await until(async()=>(await readFile(path.join(profile,'DevToolsActivePort'),'utf8')).split(/\r?\n/)[0]);
    const base='http://127.0.0.1:'+port,version=await (await fetch(base+'/json/version')).json();
    const tab=await until(async()=>(await (await fetch(base+'/json/list')).json()).find(t=>t.type==='page'));
    ws=new WebSocket(tab.webSocketDebuggerUrl);
    await new Promise((ok,err)=>{ws.onopen=ok;ws.onerror=err;});
    let seq=0;const jobs=new Map(),network=[],problems=[];
    const command=(method,params={})=>new Promise((ok,no)=>{const id=++seq;jobs.set(id,[ok,no]);ws.send(JSON.stringify({id,method,params}));});
    ws.onmessage=event=>{
      const r=JSON.parse(event.data);
      if(r.id){const [ok,no]=jobs.get(r.id)||[];jobs.delete(r.id);if(r.error)no?.(Error(r.error.message));else ok?.(r.result);}
      if(r.method==='Network.responseReceived' && r.params.response.url.startsWith(url)){
        const {response:q}=r.params;
        const headers=Object.fromEntries(Object.entries(q.headers).map(([key,value])=>[key.toLowerCase(),value]));
        network.push({path:new URL(q.url).pathname,status:q.status,range:headers['content-range']||null,
          length:Number(headers['content-length'])||null,encoding:headers['content-encoding']||'identity'});
      }
      if(r.method==='Runtime.exceptionThrown')problems.push(r.params.exceptionDetails.exception?.description||r.params.exceptionDetails.text);
    };
    const evaluate=async(expression)=>{const v=await command('Runtime.evaluate',{expression,returnByValue:true});if(v.exceptionDetails)throw Error(v.exceptionDetails.text);return v.result.value;};
    await command('Page.enable');await command('Runtime.enable');await command('Network.enable');
    await command('Network.setCacheDisabled',{cacheDisabled:true});
    await command('Emulation.setDeviceMetricsOverride',{width:960,height:540,deviceScaleFactor:1,mobile:false});
    if(c==='missing') await command('Page.addScriptToEvaluateOnNewDocument',{source:"Object.defineProperty(navigator,'gpu',{value:undefined});window.campusProbe='missing'"});
    if(c==='refused') await command('Page.addScriptToEvaluateOnNewDocument',{source:"Object.defineProperty(navigator.gpu,'requestAdapter',{value:async()=>null});window.campusProbe='refused'"});
    if(c==='proof') await command('Page.addScriptToEvaluateOnNewDocument',{source:"addEventListener('DOMContentLoaded',()=>document.querySelector('aside').style.display='none')"});
    const capture=async(label)=>{const im=await command('Page.captureScreenshot',{format:'png'});await writeFile(path.join(lookup,label+'.png'),Buffer.from(im.data,'base64'));};
    const phase=c==='bench'?'bench':c==='proof'?'proof':'smoke';
    await command('Page.navigate',{url:url+'?'+phase+'=1'});
    if(c==='proof'){
      const status=await until(()=>evaluate("window.campusMetrics?.fatal ? 'fatal' : window.campusMetrics?.proof_phase"));
      if(status==='eager'){await capture('proof-eager');await evaluate('window.campusAdvance()');}
    }
    const result=await until(async()=>{
      const s=await evaluate('window.campusMetrics?.done||window.campusMetrics?.fatal ? window.campusMetrics:null');
      return s||false;
    },90000,300);
    const {ready,done,variant,priority,loaded_chunks,first_detail_chunk,first_frame_range_count,ranges}=result;
    if(c==='proof') await capture('proof-detail');
    result.pick=done?await evaluate('window.campusPick(.5,.56)'):null;
    if(done)await capture(c);
    result.probe=await evaluate('window.campusProbe||null');
    Object.assign(result,{case:c,browser:version.Browser,network,exceptions:problems,started_utc:new Date(start).toISOString()});
    await writeFile(path.join(lookup,c+'.json'),JSON.stringify(result,null,2)+'\n');
    assert.ok(ready&&done&&!result.fatal,JSON.stringify(result.errors));
    assert.deepEqual(problems,[]);assert.deepEqual(result.errors,[]);
    if(c==='missing'||c==='refused')assert.equal(result.probe,c);
    assert.equal(priority.length,manifest.chunks.length);assert.equal(new Set(priority).size,priority.length);
    assert.equal(first_frame_range_count,1);assert.equal(first_detail_chunk,loaded_chunks[0]);
    assert.ok(result.first_detail_visible_ms>result.first_frame_ms);
    const ends=s=>[s.offset,s.offset+s.length-1];
    assert.deepEqual(ranges.slice(0,2),[ends(manifest.eager),ends(manifest.palette)]);
    assert.deepEqual(ranges.slice(2),loaded_chunks.map(id=>ends(manifest.chunks.find(ch=>ch.id===id))));
    const packs=network.filter(r=>r.path.endsWith('.pack'));
    assert.ok(packs.every(r=>r.status===206));assert.equal(packs.length,ranges.length);
    assert.deepEqual(packs.map(p=>p.range.split('/')[0]),ranges.map(r=>'bytes '+r.join('-')));
    assert.deepEqual(packs.map(p=>p.length),ranges.map(([a,b])=>b-a+1));
    assert.ok(packs.every(p=>p.encoding==='identity'));
    assert.equal(result.first_frame_scene_bytes, manifestBytes+packs[0].length);
    assert.equal(result.first_frame_eager_wire_bytes, manifest.eager.length);
    assert.equal(result.first_frame_decoded_eager_bytes, manifest.eager.raw_length);
    assert.deepEqual(result.first_frame_resources.filter(r=>r.url.endsWith('.pack')).map(r=>r.body),[packs[0].length]);
    const variants=c==='missing'?['dual']:c==='refused'?['webgpu-only','dual']:['webgpu-only'];
    assert.deepEqual(result.requested_variants,variants);assert.deepEqual(network.filter(r=>r.path.endsWith('.wasm')).map(r=>r.path.split('/')[2]),variants);
    assert.equal(variant,variants.at(-1));
    assert.equal(result.backend.startsWith('Gl:'),['missing','refused'].includes(c));assert.equal(result.fallback_reasons.length,c==='refused'?1:0);
    console.log(c,variant,result.backend,'first',result.first_frame_ms,'detail',first_detail_chunk,result.first_detail_visible_ms,'chunks',loaded_chunks.length);
  } finally {
    ws?.close();
    if(proc.pid&&proc.exitCode===null) {
      if(process.platform==='win32') spawnSync('taskkill',['/PID',String(proc.pid),'/T','/F'],{stdio:'ignore'});
      else proc.kill();
    }
    await rm(profile,{recursive:true,force:true,maxRetries:4,retryDelay:200}).catch(()=>{});
  }
}
