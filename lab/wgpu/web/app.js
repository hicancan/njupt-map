// A 206 with the exact Content-Range is required. A 200 is never consumed.
import init, {Viewer,orbit_camera,supports_webgl} from './pkg/campus_render.js';
const query=new URLSearchParams(location.search), status=document.querySelector('#status'), stats=document.querySelector('#stats');
const state={scene_bytes:0,ranges:[],errors:[]};window.campusMetrics=state;
const fail=e=>{state.errors.push(String(e));status.textContent=String(e);stats.textContent=JSON.stringify(state,null,2);};
let canvas=document.querySelector('canvas');
const data=new URL(query.get('data')||'../data/',location.href),url=new URL('manifest.json',data);
async function segment(url,{offset,length}){
  if(!Number.isSafeInteger(offset)||!Number.isSafeInteger(length)||offset<0||length<32)throw Error('Invalid pack range');
  const end=offset+length-1, r=await fetch(url,{headers:{Range:'bytes='+offset+'-'+end}});
  const cr=r.headers.get('Content-Range'), match=cr?.match(/^bytes (\d+)-(\d+)\/(\d+)$/);
  if(r.status!==206||!match||Number(match[1])!==offset||Number(match[2])!==end||Number(match[3])<=end){await r.body?.cancel();throw Error('Server did not honor single byte range '+offset+'–'+end);}
  const bytes=new Uint8Array(await r.arrayBuffer());if(bytes.length!==length)throw Error('Incomplete pack segment');
  state.scene_bytes+=bytes.length;state.ranges.push([offset,end]);return bytes;
}
const raf=()=>new Promise(r=>requestAnimationFrame(r));
async function main(){
  const t0=performance.now(),bench=query.has('bench');
  const wasm=init();const r=await fetch(url);if(!r.ok)throw Error('Manifest '+r.status);const raw=await r.text(),m=JSON.parse(raw);state.scene_bytes=new TextEncoder().encode(raw).length;
  const pack=new URL(m.pack,url);const eager=await segment(pack,m.eager);await wasm;
  function fit(){const d=Math.min(devicePixelRatio,1.5);canvas.width=bench?960:Math.max(1,Math.round(innerWidth*d));canvas.height=bench?540:Math.max(1,Math.round(innerHeight*d));}fit();
  const selected=query.get('backend'), fallback=supports_webgl();
  state.variant=fallback?'dual':'webgpu-only';
  if(selected==='gl'&&!fallback)throw Error('This WebGPU-only build has no WebGL 2 fallback.');
  const adapters=selected==='gl'?[true]:selected==='webgpu'||!fallback?[false]:[false,true];
  let v=null;for(const gl of adapters){
    try{if(!gl&&!window.isSecureContext)throw Error('WebGPU requires HTTPS or loopback.');v=await Viewer.create(canvas,raw,eager,gl);break;}catch(e){state.errors.push((gl?'WebGL2: ':'WebGPU: ')+String(e));const next=canvas.cloneNode(false);canvas.replaceWith(next);canvas=next;fit();}
  }if(!v)throw Error(state.errors.join('; '));
  state.backend=v.adapter();state.width=canvas.width;state.height=canvas.height;
  const target=[-40,-545,8],fixedRad=Math.hypot(160,105),fixedEl=Math.atan2(105,160);let elev=fixedEl,az=0,radius=fixedRad;
  const time=query.get('time')||'2026-06-21T10:00:00+08:00';if(query.has('lights'))v.lights(Uint32Array.from(JSON.parse(query.get('lights'))));
  let camera,draws;function draw(seconds){camera=orbit_camera(...target,az,elev,radius,canvas.width,canvas.height);draws=v.frame(camera,time,seconds);}
  draw(0);await raf();await raf();state.first_frame_ms=performance.now()-t0;state.first_frame_scene_bytes=state.scene_bytes;
  state.first_frame_resource_body_bytes=performance.getEntriesByType('resource').reduce((s,e)=>s+e.encodedBodySize,0);status.textContent=state.backend;
  state.ready=true;stats.textContent=JSON.stringify(state,null,2);
  const loading=new Set(),failed=new Set();let pending=Promise.resolve();function stream(){
    for(const id of v.needed(camera)){if(loading.has(id)||failed.has(id))continue;loading.add(id);
      pending=pending.then(async()=>{try{const bytes=await segment(pack,m.chunks[id]);v.add(id,bytes);}catch(e){failed.add(id);fail(e);}finally{loading.delete(id);}});}
  }
  const pts=new Map();let diameter=0,avg=[0,0],travel=0;const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
  canvas.oncontextmenu=e=>e.preventDefault();canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);pts.set(e.pointerId,[e.clientX,e.clientY]);travel=0;if(pts.size===2){const [p,q]=[...pts.values()];diameter=Math.hypot(p[0]-q[0],p[1]-q[1]);avg=[(p[0]+q[0])/2,(p[1]+q[1])/2];}};
  function pan(dx,dy){const z=radius*.0015;target[0]+=(-Math.cos(az)*dx+Math.sin(az)*dy)*z;target[1]+=(-Math.sin(az)*dx-Math.cos(az)*dy)*z;}
  canvas.onpointermove=e=>{if(!pts.has(e.pointerId))return;const old=pts.get(e.pointerId),p=[e.clientX,e.clientY],dx=p[0]-old[0],dy=p[1]-old[1];pts.set(e.pointerId,p);travel+=Math.abs(dx)+Math.abs(dy);if(pts.size===2){const[a,b]=[...pts.values()],diam=Math.hypot(a[0]-b[0],a[1]-b[1]),mid=[(a[0]+b[0])/2,(a[1]+b[1])/2];pan(mid[0]-avg[0],mid[1]-avg[1]);radius=clamp(radius*diameter/Math.max(1,diam),3,3000);diameter=diam;avg=mid;}
    else if(e.buttons===2||e.shiftKey){pan(dx,dy);}else{az-=dx*.006;elev=clamp(elev+dy*.005,.03,1.53);}};
  canvas.onpointerup=e=>{if(pts.size===1&&travel<4){const rect=canvas.getBoundingClientRect();status.textContent=v.pick(camera,(e.clientX-rect.left)/rect.width,(e.clientY-rect.top)/rect.height)||'校园地图';}pts.delete(e.pointerId);};canvas.onpointercancel=e=>pts.delete(e.pointerId);
  canvas.onwheel=e=>{e.preventDefault();radius=clamp(radius*Math.exp(e.deltaY*.0014),3,3000);};addEventListener('resize',fit);
  window.campusPick=(x,y)=>v.pick(camera,x,y);window.campusLights=ids=>v.lights(Uint32Array.from(ids));
  const start=performance.now(),samples=[];let last=start;
  for(;;){const now=await raf(),s=(now-start)/1000;if(bench&&s>=30){await pending;const a=[...samples].sort((a,b)=>a-b);Object.assign(state,{done:true,duration_s:s,frames:a.length,average_frame_ms:a.reduce((x,y)=>x+y,0)/a.length,p95_frame_ms:a[Math.ceil(.95*a.length)-1],draw_calls_per_frame:draws});stats.textContent=JSON.stringify(state,null,2);break;}
    if(bench)az=2*Math.PI*s/30;draw(s);stream();samples.push(now-last);last=now;if(!bench&&samples.length>120)samples.shift();
    if(query.has('smoke')&&!loading.size&&s>1){state.done=true;stats.textContent=JSON.stringify(state,null,2);break;}}
}
main().catch(fail);
