import {sceneCamera} from './camera-model-mock.mjs';
import test from 'node:test';
import assert from 'node:assert/strict';
import {cameraOptions,geoScenePoint,utm50} from '../web/camera.mjs';
import {projection} from '../web/map.mjs';
import {createRuntime} from '../web/runtime.mjs';

function engine() {
  const calls=[], handlers=new Map();
  let frame=0, t=100, aborts=0;
  const m={origin_easting_northing:utm50(118.93,32.11),origin_lonlat:[118.93,32.11],
    buildings:['仙林/教3'], rooms:['仙林/教3-601','仙林/教3-602'],
    palette:{offset:32,length:32},chunks:[{offset:64,length:32},{offset:96,length:32}]};
  const ready=new Set();
  let blocked;
  const reader={read:async s=>{
    calls.push(['read',s.offset]);
    if (s.offset===64) await new Promise(resolve=>{blocked=resolve;});
    return new Uint8Array(32);
  }};
  const viewer={
    map_camera:(view,w,h,pw,ph)=>JSON.stringify(sceneCamera(JSON.parse(view),m.origin_easting_northing,w,h,pw,ph)),
    frame:(p,iso)=>calls.push(['draw',JSON.parse(p),iso]),
    needed:()=>Uint32Array.from([0,1].filter(i=>!ready.has(i))),
    set_palette:()=>calls.push(['palette']),
    add:id=>{calls.push(['add',id]);ready.add(id);},
    detail_in_view:()=>true,
    room_states:(i,s)=>calls.push(['rooms',[...i],[...s]]),
    highlight:(b,r)=>calls.push(['highlight',b,r]),
    pick_entity:(_,x,y)=>JSON.stringify(x<.5?{building:'仙林/教3',room:'仙林/教3-601'}:{building:'仙林/教3',room:null}),
    free:()=>calls.push(['free']),
  };
  const runtime=createRuntime({canvas:{width:0,height:0},viewer,manifest:m,reader,
    transport:{requests:1,bytes:40,mode:'range'},backend:'WebGPU',adapter:'Gpu',variant:'webgpu-only',
    env:{epoch:80,now:()=>t,hidden:()=>false,size:()=>({cssW:900,cssH:600,pxW:1350,pxH:900}),
      raf:fn=>{handlers.set(++frame,fn);return frame;},cancel:id=>handlers.delete(id),
      abort:()=>aborts++,report:e=>assert.fail(e)}});
  const tick=async(dt=16)=>{
    assert.equal(handlers.size,1);
    const [id,cb]=handlers.entries().next().value;
    handlers.delete(id);
    t+=dt;cb(t);
    for (let i=0;i<6;i++) await Promise.resolve();
  };
  return {viewer,runtime,api:runtime.api,calls,tick,handlers,unblock:()=>blocked(),assertAborted:()=>assert.equal(aborts,1)};
}
test('public data bridge coalesces frame-frequency cameras and one concurrent chunk',async()=>{
  const {runtime,api,calls,tick,handlers,unblock,assertAborted}=engine();
  runtime.initial();runtime.start(18);
  assert.deepEqual(calls.map(c=>c[0]),['draw']);
  let info;
  const off=api.onFrame(stats=>{info=stats;});
  assert.equal(info.firstFrameMs,18);
  const a={center:[118.932,32.115],zoom:18,bearing:90,pitch:55};
  for (let i=0;i<500;i++) api.setCamera({...a,zoom:17+i/1000});
  api.setCamera(a);
  assert.deepEqual(api.getCamera(),a);
  assert.equal(handlers.size,1);
  assert.equal(calls.length,1,'setCamera must not rerender or fetch');
  assert.ok(Math.abs(api.project([...a.center,0]).x-450)<1e-6);
  await tick();
  assert.deepEqual(calls.filter(c=>c[0]==='read').map(c=>c[1]),[32,64]);
  await tick();
  assert.deepEqual(calls.filter(c=>c[0]==='read').map(c=>c[1]),[32,64]);
  unblock(); await tick();
  await tick(300);
  await tick();
  assert.deepEqual(calls.filter(c=>c[0]==='read').map(c=>c[1]),[32,64,96]);
  assert.equal(info.chunksLoaded,2);
  assert.equal(info.backend,'WebGPU');
  assert.equal(api.pick(190,300).room,'仙林/教3-601');
  assert.equal(api.pick(520,300).room,null);
  assert.deepEqual(api.pick(910,300),{building:null,room:null});
  off();api.dispose();api.dispose();assertAborted();
  assert.equal(handlers.size,0);
  assert.throws(()=>api.setCamera(a),/disposed/);
});
test('room mode and highlight replacement use canonical ids; identical setters do not upload',async()=>{
  const {runtime,api,calls,tick,unblock}=engine();
  runtime.initial();runtime.start(20);
  api.setRoomStates(new Map([['仙林/教3-601','lit'],['外校/102','busy']]));
  api.setRoomStates(new Map([['仙林/教3-601','busy'],['仙林/教3-602','free']]));
  assert.equal(api.setHighlight('不存在'),false);
  assert.equal(api.setHighlight('仙林/教3-601'),true);
  assert.equal(api.setHighlight('仙林/教3-601'),true);
  const day = new Date('2026-12-03T12:00:00+08:00');
  api.setTime(day);
  assert.throws(()=>api.setTime('2026-12-03'),TypeError);
  await tick();
  await tick();
  assert.deepEqual(calls.filter(c=>c[0]==='rooms'),[['rooms',[0,1],[3,2]]]);
  assert.deepEqual(calls.filter(c=>c[0]==='highlight'),[['highlight',0xffffffff,0]]);
  assert.equal(calls.findLast(c=>c[0]==='draw')[2],day.toISOString());
  api.setRoomStates(new Map());api.setHighlight(null);await tick();
  assert.deepEqual(calls.filter(c=>c[0]==='rooms').at(-1),['rooms',[],[]]);
  assert.deepEqual(calls.filter(c=>c[0]==='highlight').at(-1),['highlight',0xffffffff,0xffffffff]);
  unblock();api.dispose();
});
test('MapLibre camera conventions and campus UTM projection',()=>{
  const o=utm50(118.93,32.11);
  const g=geoScenePoint([118.93,32.11,10],o);
  assert.deepEqual(g,[0,0,10]);
  const camera=values=>sceneCamera(cameraOptions({center:[118.93,32.11],zoom:18,bearing:0,pitch:0,...values}),o,1000,600);
  const a=projection(camera({}),1000,600), b=projection(camera({bearing:90}),1000,600);
  const north=geoScenePoint([118.93,32.1104,0],o), east=geoScenePoint([118.9304,32.11,0],o);
  assert.ok(a(north)[1]<300&&Math.abs(a(north)[0]-500)<.05);
  assert.ok(a(east)[0]>500&&Math.abs(a(east)[1]-300)<.05);
  assert.ok(b(east)[1]<300&&Math.abs(b(east)[0]-500)<.05);
  const c=projection(camera({pitch:60}),1000,600);
  assert.ok(c([0,0,10])[1]<300);
  assert.ok(Math.hypot(a([0,0,0])[0]-500,a([0,0,0])[1]-300)<1e-7);
  const z=projection(camera({zoom:19}),1000,600);
  assert.ok(Math.abs((z(east)[0]-500)/(a(east)[0]-500)-2)<1e-10);
  assert.throws(()=>camera({pitch:91}),RangeError);
});
