// A small host application exercising the renderer's public interface.
import {attach} from './twinview.js';
import {bindControls, clamp} from './controls.mjs';
import {fov, meanRadius, shiftCenter, bearingWrap} from './camera.mjs';
import {isoInBeijing, simulatedLights} from './time.mjs';

const q = s => document.querySelector(s);
const query = new URLSearchParams(location.search);
const canvas = q('canvas'), startup = q('#startup'), status = q('#status');
const directory = new URL(query.get('data') || './data/',location.href);
const root = directory.pathname.endsWith('/') ? directory : new URL(directory.href+'/');
const url = name => new URL(name,root);
const state = {ready:false,labels_loaded:false,selection:null,visible_labels:0};
function announce(text, kind) {
  startup.hidden = false;
  startup.dataset.kind = kind;
  status.textContent = text;
}
function metresPerPixel({center,zoom}) {
  return 2*Math.PI*meanRadius*Math.cos(center[1]*Math.PI/180)/(512*2**zoom);
}
const angle = d => d * Math.PI / 180;

async function demo() {
  const renderer = await attach(canvas,{manifestUrl:url('manifest.json'),packUrl:url('twin.pack'),interactive:false});
  // Diagnostic handle for the integration tests; the renderer itself installs no globals.
  window.campusDemo = {renderer,state};
  const base = renderer.getCamera();
  const roomStates = new Map([...simulatedLights(renderer.scene.rooms)].map(i => [renderer.scene.rooms[i],'lit']));
  renderer.setRoomStates(roomStates);
  const uiState = {
    ready:true,simulated_room_lights:roomStates.size,
    firstResources:[...performance.getEntriesByType('navigation'),...performance.getEntriesByType('resource')]
      .map(e => ({path:new URL(e.name).pathname,body:e.encodedBodySize,transfer:e.transferSize})),
  };
  Object.assign(state,uiState);
  let flight, ui, chosenTime = query.has('time') ? new Date(isoInBeijing(query.get('time'))) : null;
  let clock = new Date(), clockSecond = -1;
  const home = () => go({...base,center:[...base.center]});
  const go = to => {
    flight = {from:renderer.getCamera(),to,started:performance.now(),
      duration:matchMedia('(prefers-reduced-motion: reduce)').matches ? 1 : 760};
  };
  let lastStats;
  const controller = {
    time: () => chosenTime ?? clock, liveTime: () => chosenTime === null,
    setTime: iso => {
      chosenTime = iso ? new Date(iso) : null;
      clock = new Date();
      renderer.setTime(chosenTime ?? clock);
    },
    focus: (center,radius) => {
      const d = Math.max(1,canvas.clientHeight / Math.max(1,canvas.clientWidth) * .75);
      const height = Math.max(1,canvas.clientHeight);
      const mpp = radius * d * 2 * Math.tan(fov/2)/height;
      const zoom = Math.log2(2*Math.PI*meanRadius*Math.cos(angle(center[1]))/(512*mpp));
      go({center,zoom:clamp(zoom,14,22),bearing:renderer.getCamera().bearing,pitch:40});
    },
    roomState(id,value) {
      if (value) roomStates.set(id,value);
      else roomStates.delete(id);
      renderer.setRoomStates(roomStates);
    },
    currentState: id => roomStates.get(id) || '',
    metrics: () => ({...lastStats,capturedAt:new Date().toISOString(),frameIntervalSource:'requestAnimationFrame',nightWindows:'demo'}),
    home,
  };
  // Feed a transform rather than letting pointer handlers own the engine camera.
  const v = {target:[0,0,0],az:0,elev:1,radius:100};
  const pointer = bindControls(canvas,v,{interrupt:()=>{flight=null;},
    pick:(x,y)=>ui?.pick(renderer.pick(x*canvas.clientWidth,y*canvas.clientHeight)),home});
  const tick = () => {
    const now = performance.now();
    if (!chosenTime && (Math.floor(Date.now()/1000) !== clockSecond)) {
      clock = new Date(); clockSecond = Math.floor(clock.getTime()/1000);
      renderer.setTime(clock);
    }
    const before = renderer.getCamera();
    if (flight) {
      const raw = clamp((now-flight.started)/flight.duration,0,1), a = raw*raw*(3-2*raw);
      const {from,to}=flight, lerp=(x,y)=>x+(y-x)*a;
      renderer.setCamera({center:[from.center[0]+bearingWrap(to.center[0]-from.center[0])*a,lerp(from.center[1],to.center[1])],
        zoom:lerp(from.zoom,to.zoom),pitch:lerp(from.pitch,to.pitch),
        bearing:from.bearing+bearingWrap(to.bearing-from.bearing)*a});
      if (raw === 1) flight=null;
    }
    const current = flight ? renderer.getCamera() : before;
    const radius = clamp(metresPerPixel(current)*Math.max(1,canvas.clientHeight)/(2*Math.tan(fov/2)),30,1800);
    Object.assign(v,{target:[0,0,0],az:-angle(current.bearing),elev:Math.PI/2-angle(current.pitch),radius});
    pointer();
    if (v.target[0] || v.target[1] || v.radius !== radius
        || v.az !== -angle(current.bearing) || v.elev !== Math.PI/2-angle(current.pitch)) {
      renderer.setCamera({center:shiftCenter(current.center,v.target[0],v.target[1]),
        zoom:clamp(current.zoom+Math.log2(radius/v.radius),14,22),
        bearing:-v.az*180/Math.PI,pitch:clamp(90-v.elev*180/Math.PI,0,85)});
    }
    ui?.update(now,renderer.getCamera());
  };
  if (chosenTime) renderer.setTime(chosenTime);
  renderer.onFrame(stats => {
    lastStats = stats;
    state.stats = stats;
    state.backend = stats.backend;
    state.adapter = stats.adapter;
    if (stats.error) announce(stats.error,'warning');
    tick();
  });
  startup.hidden = true;
  if (!isSecureContext) announce('当前使用 WebGL2；WebGPU 需要 HTTPS 或 localhost。','warning');
  const {mount} = await import('./interface.mjs');
  ui = mount({state,renderer,labelsUrl:url('labels.json'),controller});
  q('#interface').dataset.ready = 'true';
  addEventListener('pagehide', e => { if (!e.persisted) renderer.dispose(); });
}

demo().catch(e => {
  state.error = String(e);
  announce('预览载入失败：'+String(e),'error');
});
