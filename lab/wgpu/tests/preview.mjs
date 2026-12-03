import assert from 'node:assert/strict';
import test from 'node:test';
import {FULL_PACK_LIMIT, packReader, packSpans} from '../web/pack.mjs';
import {START_VIEW, flight, gesture} from '../web/controls.mjs';
import {intervals, makeSearch, placeLabels, projection} from '../web/map.mjs';
import {beijing, isoInBeijing, simulatedLights, timeOnDate} from '../web/time.mjs';

const m = {format:'njupt-twin/1', eager:{offset:0,length:40}, palette:{offset:40,length:42},
  chunks:[{id:'campus',offset:82,length:48}]};
const pack = Uint8Array.from({length:130},(_,i) => i);
test('one exact Range per segment; count actual bytes', async () => {
  const bodies=[], calls=[];
  const loader=packReader('map.pack',m,{onBody: x => bodies.push(x), fetcher:async (_,o)=>{
    const [a,b]=/bytes=(\d+)-(\d+)/.exec(o.headers.Range).slice(1).map(Number);
    calls.push([a,b]);
    return new Response(pack.slice(a,b+1),{status:206,headers:{'Content-Range':`bytes ${a}-${b}/130`}});
  }});
  assert.deepEqual(await loader.read(m.eager),pack.slice(0,40));
  assert.deepEqual(await loader.read(m.palette),pack.slice(40,82));
  assert.deepEqual(calls,[[0,39],[40,81]]);
  assert.deepEqual(bodies.map(b=>[b.mode,b.bytes]),[['range',40],['range',42]]);
});
test('200 means a single full-file request, shared even by concurrent later reads', async () => {
  let calls=0, bodies=[];
  const loader=packReader('map.pack',m,{onBody: r=>bodies.push(r), fetcher:async ()=> {
    calls++;return new Response(pack);
  }});
  assert.deepEqual(await Promise.all([loader.read(m.eager),loader.read(m.palette),loader.read(m.chunks[0])]),
    [pack.slice(0,40),pack.slice(40,82),pack.slice(82,130)]);
  assert.equal(calls,1);
  assert.deepEqual(bodies,[{mode:'full',bytes:130,requested:[0,39]}]);
});
test('do not accept partial 200, mismatched total, arbitrary Range, or oversized body', async () => {
  const response = (body,opts) => packReader('map.pack',m,{fetcher:async ()=>new Response(body,opts)}).read(m.eager);
  await assert.rejects(response(pack.subarray(0,40)),/不完整/);
  await assert.rejects(response(pack.subarray(0,40),{status:206,headers:{'Content-Range':'bytes 0-39/131'}}),/无效/);
  await assert.rejects(response(new Uint8Array(132)),/超过/);
  await assert.rejects(response(pack,{status:200,headers:{'Content-Length':'129'}}),/长度/);
  const loader=packReader('map.pack',m,{fetcher:async ()=>assert.fail('must not fetch')});
  await assert.rejects(loader.read({offset:2,length:42}),/未知/);
  assert.throws(() => packSpans({...m,palette:{offset:41,length:42}}),/分段/);
});
test('reject and cancel fallback when a non-range host serves beyond the bounded size', async () => {
  let cancelled=false;
  const big = {...m,chunks:[...m.chunks,{offset:130,length:FULL_PACK_LIMIT}]};
  const reader=packReader('map.pack',big,{fetcher:async ()=>new Response(new ReadableStream({
    cancel() {cancelled=true;},
  }))});
  await assert.rejects(reader.read(m.eager),/32 MiB/);
  assert.equal(cancelled,true);
});
test('a statically gzipped full response is validated after decoding', async () => {
  const loader=packReader('map.pack',m,{fetcher:async ()=>new Response(pack,{headers:{
    'Content-Length':'12','Content-Encoding':'gzip'},
  })}); // Browser fetch already yields decoded bytes.
  assert.deepEqual(await loader.read(m.eager),pack.slice(0,40));
});
test('quaternion projection agrees with camera right/up and hides what is behind', () => {
  const camera = {position:[0,0,0],quaternion:[0,0,0,1],fov_v_deg:90};
  const project = projection(camera,400,200);
  assert.deepEqual(project([0,0,-10]),[200,100,10]);
  assert.deepEqual(project([1,1,-10]),[210,90,10]);
  assert.equal(project([0,0,2]),null);
  const rolled = projection({...camera,quaternion:[0,0,Math.SQRT1_2,Math.SQRT1_2]},400,200)([1,0,-10]);
  assert.ok(Math.abs(rolled[0]-200)<1e-7 && Math.abs(rolled[1]-110)<1e-7);
});
test('single touch pans; two touches pinch, rotate and tilt without becoming a tap', () => {
  const view = {...START_VIEW,target:[...START_VIEW.target]};
  const initial = {...view,target:[...view.target]};
  gesture(view,[[0,0]],[[20,15]],650);
  assert.ok(view.target[0]<initial.target[0] && view.target[1]>initial.target[1]);
  assert.equal(view.az,initial.az);
  assert.equal(view.elev,initial.elev);
  gesture(view,[[0,0],[100,0]],[[-25,0],[125,0]],650);
  assert.ok(view.radius < initial.radius*.7);
  gesture(view,[[-25,0],[125,0]],[[50,-75],[50,75]],650);
  assert.ok(Math.abs(view.az+Math.PI/2)<1e-9);
  gesture(view,[[50,-75],[50,75]],[[50,-30],[50,120]],650);
  assert.ok(view.elev>initial.elev);
  const pre={...view,target:[...view.target]};
  gesture(view,[[50,-30],[50,120]],[[50,120]],650);
  assert.deepEqual(view,pre);
  assert.deepEqual(flight(initial,view,1),view);
});
test('search finds real authored names, normalized room numbers and building aliases', () => {
  const search = makeSearch({buildings:[{id:'仙林/教3',name:'教3',aliases:['教学楼3'],category:'教学楼'}],
    rooms:[{id:'仙林/教3-601',name:'601',building:0,floor:'6',titleText:'公共教室'}]});
  assert.equal(search('教学楼３')[0].id,'仙林/教3');
  assert.equal(search('教３—６０１')[0].floor,'6');
  assert.equal(search('公共教室')[0].id,'仙林/教3-601');
  assert.deepEqual(search('虚构房间'),[]);
});
test('selection, occupied panels and nearby labels suppress crowding', () => {
  const labels = [
    {name:'占位',id:'occluded',kind:'building',rank:5,anchor:[60,50,30]},
    {name:'教3',id:'main',kind:'building',rank:5,anchor:[200,150,90]},
    {name:'小店',id:'shop',kind:'place',rank:1,anchor:[200,150,70]},
    {name:'操场',id:'field',kind:'place',rank:5,anchor:[260,205,95]},
  ];
  const blocked=[{x0:0,x1:100,y0:0,y1:100}];
  const placed=placeLabels(labels,a=>a,[360,700],blocked,()=>48,'field');
  assert.deepEqual(placed.map(p=>p.label.id),['main']);
});
test('timing measures frame intervals and nearest-rank P95; clock crosses Beijing midnight', () => {
  assert.equal(intervals([]),null);
  assert.equal(intervals([15,20,15,50]).p95_frame_ms,50);
  assert.equal(intervals([25,25]).fps,40);
  assert.deepEqual(beijing('2026-12-03T16:07:15Z'),{date:'2026-12-04',text:'00:07',minute:7});
  assert.equal(timeOnDate('2026-12-04',22*60),'2026-12-04T22:00:00+08:00');
  assert.equal(isoInBeijing('2026-12-04T08:30:00'),'2026-12-04T00:30:00.000Z');
  const rooms=Array.from({length:400},(_,i)=>'仙林/教3-'+i);
  const lights=simulatedLights(rooms);
  assert.ok(lights.length>100 && lights.length<230);
  assert.deepEqual(lights,simulatedLights(rooms));
});
