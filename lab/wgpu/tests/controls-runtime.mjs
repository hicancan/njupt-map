import {sceneCamera} from './camera-model-mock.mjs';
import assert from 'node:assert/strict';
import test from 'node:test';
import {createRuntime} from '../web/runtime.mjs';

test('presentation calls coalesce without reloading scene data or overwriting room/time state', () => {
  let draw;
  const calls=[];
  const scene = {
    buildings:['仙林/教3','仙林/图书馆'],rooms:['仙林/教3-601'],
    origin_easting_northing:[682095.93,3554259.07], origin_lonlat:[118.93,32.11],
    palette:{},chunks:[],
  };
  const runtime = createRuntime({
    canvas:{width:0,height:0},manifest:scene,transport:{requests:1,bytes:0,mode:'range'},
    reader:{read:()=>assert.fail('presentation controls must not fetch data')},
    backend:'WebGPU',adapter:'test',variant:'webgpu-only',
    viewer:{
      map_camera:(view,w,h,pw,ph)=>JSON.stringify(sceneCamera(JSON.parse(view),scene.origin_easting_northing,w,h,pw,ph)),
      frame:(_,time)=>calls.push(['draw',time]),
      needed:()=>[], set_hidden:ids=>calls.push(['hidden',...ids]),
      set_appearance:value=>calls.push(['appearance',value]),
      set_building_view:(scale,fade)=>calls.push(['presentation',scale,fade]),
      room_states:(ids,states)=>calls.push(['rooms',[...ids],[...states]]),
    },
    env:{now:()=>10,epoch:0,size:()=>({cssW:500,cssH:250,pxW:500,pxH:250}),
      raf:fn=>{draw=fn;return 1;},cancel:()=>{},abort:()=>{},hidden:()=>false,report:e=>assert.fail(e)},
  });
  runtime.initial();runtime.start(5);
  const r=runtime.api, iso='2026-12-15T12:00:00.000Z';
  r.setTime(new Date(iso));
  r.setRoomStates(new Map([['仙林/教3-601','lit']]));
  r.setHidden(['仙林/教3','仙林/教3','仙林/教3-601','未知']);
  r.setAppearance('dark');
  for (let i=0;i<150;i++) { r.setFlatten(1-i/180);r.setFade(i/150); }
  r.setFlatten(.14);r.setFade(1);
  assert.equal(calls.length,1,'setters must not synchronously repaint or reconfigure');
  draw(25);
  assert.deepEqual(calls.slice(1),[
    ['hidden',0],['appearance',2],['presentation',.14,1],['rooms',[0],[1]],['draw',iso],
  ]);
  r.setHidden(['仙林/教3']);r.setFlatten(.14);r.setFade(1);r.setAppearance('dark');
  draw(41);
  assert.deepEqual(calls.at(-1),['draw',iso]);
  r.setHidden([]);r.setAppearance('auto');r.setFlatten(1);r.setFade(0);
  draw(57);
  assert.deepEqual(calls.slice(-4),[['hidden'],['appearance',0],['presentation',1,0],['draw',iso]]);
  assert.throws(()=>r.setHidden(['仙林/教3',12]),TypeError);
  assert.throws(()=>r.setAppearance('follow-system'),TypeError);
  assert.throws(()=>r.setFlatten(NaN),RangeError);
  assert.throws(()=>r.setFade(2),RangeError);
  r.dispose();
});
