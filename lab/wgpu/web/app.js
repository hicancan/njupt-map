// A 206 with the exact Content-Range is required. A 200 is never consumed.
import mode from './pkg/mode.js';
import {openRenderer} from './loader.mjs';
const query=new URLSearchParams(location.search), status=document.querySelector('#status'), stats=document.querySelector('#stats');
const state={scene_bytes:0,ranges:[],errors:[],fallback_reasons:[],requested_variants:[],loaded_chunks:[]};window.campusMetrics=state;
const fail=e=>{state.fatal=true;state.errors.push(String(e));status.textContent=String(e);stats.textContent=JSON.stringify(state,null,2);};
let canvas=document.querySelector('canvas');
const data=new URL(query.get('data')||'../data/',location.href),url=new URL('manifest.json',data);
async function segment(url,{offset,length}){
  if(!Number.isSafeInteger(offset)||!Number.isSafeInteger(length)||offset<0||length<32||!Number.isSafeInteger(offset+length))throw Error('Invalid pack range');
  const end=offset+length-1, r=await fetch(url,{headers:{Range:'bytes='+offset+'-'+end}});
  const cr=r.headers.get('Content-Range'), match=cr?.match(/^bytes (\d+)-(\d+)\/(\d+)$/);
  if(r.status!==206||!match||Number(match[1])!==offset||Number(match[2])!==end||Number(match[3])<=end){await r.body?.cancel();throw Error('Server did not honor single byte range '+offset+'–'+end);}
  const bytes=new Uint8Array(await r.arrayBuffer());if(bytes.length!==length)throw Error('Incomplete pack segment');
  state.scene_bytes+=bytes.length;state.ranges.push([offset,end]);return bytes;
}
const raf=()=>new Promise(r=>requestAnimationFrame(r));
async function main(){
  const entry=performance.now(), bench=query.has('bench'), proof=query.has('proof');
  const scene=(async()=>{
    const r=await fetch(url);if(!r.ok)throw Error('Manifest '+r.status);
    const raw=await r.text(),m=JSON.parse(raw);
    state.manifest_bytes=new TextEncoder().encode(raw).length; state.scene_bytes=state.manifest_bytes;
    const pack=new URL(m.pack,url),eager=await segment(pack,m.eager);
    return {raw,m,pack,eager};
  })();
  // Handle an early scene rejection even while the runtime is compiling.
  scene.catch(()=>{});
  function fit(){const d=Math.min(devicePixelRatio,1.5);canvas.width=(bench||proof)?960:Math.max(1,Math.round(innerWidth*d));canvas.height=(bench||proof)?540:Math.max(1,Math.round(innerHeight*d));}fit();
  const {viewer:v,orbit:orbit_camera,variant}=await openRenderer({
    mode,force:query.get('backend'),hasGpu:!!(isSecureContext && navigator.gpu),
    load:variant=>{state.requested_variants.push(variant);return import('./pkg/'+variant+'/campus_render.js');},
    scene,canvas,replace:old=>{canvas=old.cloneNode(false);old.replaceWith(canvas);fit();return canvas;},
    note:message=>state.fallback_reasons.push(message),
  });
  const {m,pack}=await scene;state.variant=variant;
  state.backend=v.adapter();state.width=canvas.width;state.height=canvas.height;
  const target=[-40,-545,8],fixedRad=Math.hypot(160,105),fixedEl=Math.atan2(105,160);let elev=fixedEl,az=0,radius=fixedRad;
  const time=query.get('time')||'2026-06-21T10:00:00+08:00';if(query.has('lights'))v.lights(Uint32Array.from(JSON.parse(query.get('lights'))));
  let camera,draws;function draw(seconds){camera=orbit_camera(...target,az,elev,radius,canvas.width,canvas.height);draws=v.frame(camera,time,seconds);}
  const gl=state.backend.startsWith('Gl:');
  const context=canvas.getContext(gl?'webgl2':'webgpu');
  const queue=!gl && context?.getConfiguration?.()?.device?.queue;
  state.presentation_clock=queue?.onSubmittedWorkDone?'GPU queue completion + two animation frames':
    gl && context?.finish?'GL finish + two animation frames':'two animation frames (no GPU fence exposed)';
  const paint=async()=>{
    if(queue?.onSubmittedWorkDone)await queue.onSubmittedWorkDone();
    else if(gl&&context?.finish)context.finish();
    await raf();await raf();
  };
  draw(0);await paint();
  state.first_frame_ms=performance.now();state.first_frame_from_js_ms=state.first_frame_ms-entry;
  state.first_frame_scene_bytes=state.scene_bytes;state.first_frame_range_count=state.ranges.length;
  const firstResources=[...performance.getEntriesByType('navigation'),...performance.getEntriesByType('resource')];
  state.first_frame_resources=firstResources.map(r=>({url:new URL(r.name).pathname,body:r.encodedBodySize,transfer:r.transferSize}));
  state.first_frame_resource_body_bytes=firstResources.reduce((n,r)=>n+r.encodedBodySize,0);
  state.first_frame_transfer_bytes=firstResources.reduce((n,r)=>n+r.transferSize,0);
  status.textContent=state.backend;state.ready=true;stats.textContent=JSON.stringify(state,null,2);
  state.priority=Array.from(v.priority(),i=>m.chunks[i].id);
  // External visual regression can hold the same camera, water time and scene at
  // the two presentation boundaries without changing production benchmark clocks.
  if(proof){state.proof_phase='eager';await new Promise(r=>window.campusAdvance=r);}
  const start=performance.now(),samples=[],drawSamples=[];let last=start,active=null,palette=false,started=false;
  const failed=new Set();
  async function streamOne(){
    const id=v.needed(camera).find(i=>!failed.has(i));
    if(id===undefined)return;
    const chunk=m.chunks[id];
    try {
      if(!palette) { v.set_palette(await segment(pack,m.palette));palette=true; }
      const bytes=await segment(pack,chunk);v.add(id,bytes);state.loaded_chunks.push(chunk.id);
      if(!started && v.detail_in_view(id,camera)) {
        started=true; draw(0);await paint();
        state.first_detail_visible_ms=performance.now();
        state.first_detail_after_eager_ms=state.first_detail_visible_ms-state.first_frame_ms;
        state.first_detail_chunk=chunk.id;state.first_detail_scene_bytes=state.scene_bytes;
        if(proof)state.proof_phase='detail';
      }
    } catch(e){failed.add(id);throw e;}
  }
  function stream(){
    if(active||state.fatal)return;
    active=streamOne().catch(fail).finally(()=>active=null);
  }
  const pts=new Map();let diameter=0,avg=[0,0],travel=0;const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
  canvas.oncontextmenu=e=>e.preventDefault();canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);pts.set(e.pointerId,[e.clientX,e.clientY]);travel=0;if(pts.size===2){const [p,q]=[...pts.values()];diameter=Math.hypot(p[0]-q[0],p[1]-q[1]);avg=[(p[0]+q[0])/2,(p[1]+q[1])/2];}};
  function pan(dx,dy){const z=radius*.0015;target[0]+=(-Math.cos(az)*dx+Math.sin(az)*dy)*z;target[1]+=(-Math.sin(az)*dx-Math.cos(az)*dy)*z;}
  canvas.onpointermove=e=>{if(!pts.has(e.pointerId))return;const old=pts.get(e.pointerId),p=[e.clientX,e.clientY],dx=p[0]-old[0],dy=p[1]-old[1];pts.set(e.pointerId,p);travel+=Math.abs(dx)+Math.abs(dy);if(pts.size===2){const[a,b]=[...pts.values()],diam=Math.hypot(a[0]-b[0],a[1]-b[1]),mid=[(a[0]+b[0])/2,(a[1]+b[1])/2];pan(mid[0]-avg[0],mid[1]-avg[1]);radius=clamp(radius*diameter/Math.max(1,diam),3,3000);diameter=diam;avg=mid;}
    else if(e.buttons===2||e.shiftKey){pan(dx,dy);}else{az-=dx*.006;elev=clamp(elev+dy*.005,.03,1.53);}};
  canvas.onpointerup=e=>{if(pts.size===1&&travel<4){const rect=canvas.getBoundingClientRect();status.textContent=v.pick(camera,(e.clientX-rect.left)/rect.width,(e.clientY-rect.top)/rect.height)||'校园地图';}pts.delete(e.pointerId);};canvas.onpointercancel=e=>pts.delete(e.pointerId);
  canvas.onwheel=e=>{e.preventDefault();radius=clamp(radius*Math.exp(e.deltaY*.0014),3,3000);};addEventListener('resize',fit);
  window.campusPick=(x,y)=>v.pick(camera,x,y);window.campusLights=ids=>v.lights(Uint32Array.from(ids));
  if(proof){
    while(!state.first_detail_chunk&&!state.fatal&&v.needed(camera).length){await streamOne();}
    state.done=true;return;
  }
  stream();
  for(;;) {
    const now=await raf(); const s=(now-start)/1000;
    if(state.fatal)break;
    samples.push(now-last);drawSamples.push(draws);last=now;
    if(bench && s>=30){
      // Stop sampling at the boundary, not after fetching remaining tiles.
      const sorted=[...samples].sort((a,b)=>a-b);
      const result={duration_s:s,frames:sorted.length,average_frame_ms:samples.reduce((a,b)=>a+b,0)/samples.length,
        p95_frame_ms:sorted[Math.ceil(.95*sorted.length)-1],draw_calls_per_frame:drawSamples.reduce((a,b)=>a+b,0)/drawSamples.length,
        chunks_at_end:state.loaded_chunks.length,scene_bytes_at_end:state.scene_bytes};
      if(active)await active;Object.assign(state,result,{done:true});stats.textContent=JSON.stringify(state,null,2);break;
    }
    // Keep the initial camera still until the first detailed presentation.
    if(bench && state.first_detail_chunk)az=2*Math.PI*s/30;
    draw(state.first_detail_chunk?s:0);
    if(query.has('smoke') && state.first_detail_chunk){state.done=true;stats.textContent=JSON.stringify(state,null,2);break;}
    if(!bench&&samples.length>120){samples.shift();drawSamples.shift();}
    stream();
  }
}
main().catch(fail);
