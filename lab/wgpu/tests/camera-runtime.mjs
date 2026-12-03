import assert from 'node:assert/strict';
import test from 'node:test';
import {createCameraController} from '../web/camera-controller.mjs';
import {inertiaStep,twoFingerMotion,wheelZoom} from '../web/camera-input.mjs';

const base = {center:[118.932,32.11],zoom:16,bearing:-24,pitch:42};
function fixture({reduced=false} = {}) {
  const calls=[];
  let now=10;
  const viewer={
    map_camera:(pose,...size)=>JSON.stringify({pose:JSON.parse(pose),size}),
    map_motion: json=>{
      const r=JSON.parse(json);
      calls.push(['motion',r]);
      return {duration_ms:()=>r.duration ?? 500,free:()=>calls.push(['free']),
        at:t=>JSON.stringify({...r.from,bearing:r.from.bearing+(r.to.bearing-r.from.bearing)*t/(r.duration ?? 500)})};
    },
    map_bounds: json=>{
      const r=JSON.parse(json); calls.push(['bounds',r]);
      return JSON.stringify(r.current);
    },
    map_anchor: json=>{
      const r=JSON.parse(json); calls.push(['anchor',r]);
      return JSON.stringify(r.to);
    },
    map_height: (lng,lat)=>lng > 120 ? undefined : -13,
    map_unproject: (model,w,h,x,y,z)=>JSON.stringify([base.center[0],base.center[1],z ?? -13]),
  };
  const size={cssW:800,cssH:600,pxW:1200,pxH:900};
  const make=createCameraController({initial:base,cameraLimits:{minZoom:13.5,maxZoom:21,maxPitch:72},viewer,
    verify:()=>{},changed:()=>calls.push(['changed']),size:()=>size,
    prepared:()=>({model:'camera',size}),presented:()=>[...base.center,-13],
    refresh:()=>calls.push(['resize']),now:()=>now,reducedMotion:()=>reduced,report:e=>assert.fail(e)});
  let input;
  make.bind(data=>{
    input=data;
    return {tick:()=>{},reset:()=>{},dispose:()=>calls.push(['input disposed'])};
  });
  return {...make,input,calls,advance:dt=>{now+=dt;make.tick(now);}};
}

test('partial jump, persistent padding, terrain, bounds and camera constraints',()=>{
  const {api,calls}=fixture();
  const events=[];
  const off=api.on('move',e=>events.push(e.type));
  api.on('moveend',e=>events.push(e.type));
  api.jumpTo({bearing:360,padding:{left:90,top:20}});
  api.jumpTo({padding:{right:40}});
  assert.deepEqual(api.getCamera(),{...base,bearing:0,padding:{top:20,right:40,bottom:0,left:90}});
  assert.deepEqual(events,['move','moveend','move','moveend']);
  api.jumpTo({padding:0});
  assert.equal(api.getCamera().padding,undefined);
  api.setMinPitch(5); api.steer(15,-100);
  assert.equal(api.getBearing(),15); assert.equal(api.getPitch(),5);
  api.setMaxPitch(68); api.steer(0,100);
  assert.equal(api.getPitch(),68); assert.equal(api.getMaxPitch(),68);
  api.setMinZoom(17); assert.equal(api.getZoom(),17);
  api.setMaxZoom(20); api.jumpTo({zoom:22}); assert.equal(api.getZoom(),20);
  assert.throws(()=>api.setMinZoom(22),RangeError);
  assert.throws(()=>api.jumpTo({padding:-4}),RangeError);
  assert.throws(()=>api.setCamera({...base,pitch:90}),RangeError);
  assert.throws(()=>api.jumpTo({center:[0,86]}),RangeError);
  assert.equal(api.groundHeight(base.center),-13); assert.equal(api.groundHeight([121,40]),null);
  assert.equal(api.unproject(120,340)[2],-13); assert.equal(api.unproject(120,340,7)[2],7);
  const area=[[118.9,32],[118.94,32.12]];
  api.cameraForBounds(area,{padding:30,bearing:45,pitch:51,maxZoom:19});
  assert.deepEqual(calls.at(-1)[1].options,{padding:{top:30,right:30,bottom:30,left:30},bearing:45,pitch:51,maxZoom:19});
  off(); api.resize(); api.jumpTo({pitch:51});
  assert.equal(events.at(-1),'moveend'); assert.deepEqual(calls.at(-2),['resize']);
});

test('frame-driven animations, dispatch, interruption and listener cleanup',()=>{
  const {api,calls,input,advance,dispose}=fixture();
  const seen=[];
  const finish=e=>seen.push([e.type,e.camera.bearing]);
  api.on('move',finish);api.on('moveend',finish);
  api.flyTo({bearing:16,curve:1.3,duration:300,essential:true});
  assert.equal(calls[0][1].curve,1.3);
  advance(150); assert.equal(api.getBearing(),-4);
  advance(150); assert.equal(api.getBearing(),16);
  assert.deepEqual(seen,[['move',-4],['move',16],['moveend',16]]);
  api.easeTo({bearing:40,duration:120});advance(60);
  assert.equal(api.getBearing(),28);
  input.interrupt();advance(100);
  assert.equal(api.getBearing(),28);assert.deepEqual(seen.at(-1),['moveend',28]);
  input.apply({},[100,200],[125,210]);
  assert.equal(calls.at(-1)[0],'anchor');
  const pointer={pointerId:2};
  const picked=[];
  const off=api.on('click',e=>picked.push(e));
  input.click(80,70,pointer);off();input.click(40,40,pointer);
  assert.deepEqual(picked,[{type:'click',point:{x:80,y:70},lngLat:[...base.center,-13],originalEvent:pointer}]);
  api.off('moveend',finish);
  dispose();assert.equal(calls.at(-1)[0],'input disposed');
});

test('reduced motion, two-finger axes, wheel units and inertia sample independently',()=>{
  const {api,calls}=fixture({reduced:true});
  api.flyTo({zoom:18,duration:700});assert.equal(api.getZoom(),18);assert.equal(calls.length,1);
  api.easeTo({bearing:35,duration:700,essential:true});assert.equal(calls.at(-1)[0],'motion');
  assert.equal(twoFingerMotion([[130,250],[290,250]],[[129,226],[290,228]],false).lean,11.5);
  const pinch=twoFingerMotion([[130,250],[290,250]],[[104,224],[307,276]],false);
  assert.equal(pinch.pitch,false);assert.ok(pinch.zoom>.35);assert.ok(Math.abs(pinch.turn)>12);
  assert.equal(wheelZoom(1,1,580),wheelZoom(16,0,580));
  const a=inertiaStep(1,-2,120),b=inertiaStep(1,-2,60),c=inertiaStep(b.vx,b.vy,60);
  assert.ok(Math.abs(a.dx-b.dx-c.dx)<1e-10);assert.equal(Math.sign(a.dy),-1);
});
