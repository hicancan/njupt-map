import assert from 'node:assert/strict';
import test from 'node:test';
import {deflateRawSync, deflateSync, gzipSync} from 'node:zlib';
import {FULL_PACK_LIMIT, packReader, packSpans} from '../web/pack.mjs';
import {START_VIEW, flight, gesture} from '../web/controls.mjs';
import {intervals, makeSearch, placeLabels, projection} from '../web/map.mjs';
import {beijing, isoInBeijing, simulatedLights, timeOnDate} from '../web/time.mjs';

function section(instances) {
  const bytes = Buffer.alloc(32 + 32*instances);
  bytes.write('NJTS'); bytes.writeUInt32LE(instances,8);
  return bytes;
}
function fixture(wires, raw) {
  let offset=0;
  const spans=wires.map((bytes,i)=>{
    const s={offset,length:bytes.length,raw_length:raw[i]};
    offset+=s.length;return s;
  });
  return {format:'njupt-twin/2',pack:'twin.pack',eager:spans[0],palette:spans[1],chunks:spans.slice(2)};
}
const raw = [section(2),section(0),section(1)];
const parts = raw.map(bytes=>deflateRawSync(bytes));
const pack = Buffer.concat(parts), m = fixture(parts,raw.map(bytes=>bytes.length));
const spans = [m.eager,m.palette,...m.chunks];
const bounds = ({offset,length})=>[offset,offset+length-1];
const range = (start,end,size=pack.length)=>({status:206,headers:{'Content-Range':`bytes ${start}-${end}/${size}`}});

test('one exact Range per segment; report wire bytes rather than NJTS sizes', async () => {
  const bodies=[], calls=[];
  const loader=packReader('twin.pack',m,{onBody: x => bodies.push(x), fetcher:async (_,o)=>{
    const [a,b]=/^bytes=(\d+)-(\d+)$/.exec(o.headers.Range).slice(1).map(Number);
    calls.push([a,b]);
    return new Response(pack.subarray(a,b+1),range(a,b));
  }});
  assert.deepEqual(await Promise.all(spans.map(s=>loader.read(s))),raw.map(r=>new Uint8Array(r)));
  assert.deepEqual(calls,spans.map(bounds));
  assert.deepEqual(bodies.map(b=>[b.mode,b.bytes]),parts.map(p=>['range',p.length]));
  assert.ok(m.eager.length<32 && m.palette.length<32);
});
test('one bounded 200 still decodes exactly the same v2 ranges', async () => {
  let calls=0, bodies=[];
  const loader=packReader('twin.pack',m,{onBody: r=>bodies.push(r), fetcher:async ()=> {
    calls++;return new Response(pack);
  }});
  assert.deepEqual(await Promise.all(spans.map(s=>loader.read(s))),raw.map(r=>new Uint8Array(r)));
  assert.equal(calls,1);
  assert.deepEqual(bodies,[{mode:'full',bytes:pack.length,requested:bounds(m.eager)}]);
  const strict=packReader('twin.pack',m,{requireRange:true,fetcher:async ()=>new Response(pack)});
  await assert.rejects(strict.read(m.eager),/HTTP 200/);
});
test('reject partial 200, wrong total, arbitrary span and recoded body', async () => {
  const response = (body,opts) => packReader('twin.pack',m,{fetcher:async ()=>new Response(body,opts)}).read(m.eager);
  await assert.rejects(response(parts[0]),/不完整/);
  await assert.rejects(response(parts[0],range(...bounds(m.eager),pack.length+1)),/无效/);
  await assert.rejects(response(Buffer.concat([pack,Buffer.alloc(1)])),/超过/);
  await assert.rejects(response(pack,{headers:{'Content-Length':String(pack.length-1)}}),/长度/);
  await assert.rejects(response(pack,{headers:{'Content-Encoding':'gzip'}}),/再压缩/);
  const loader=packReader('twin.pack',m,{fetcher:async ()=>assert.fail('must not fetch')});
  await assert.rejects(loader.read({...m.eager,raw_length:m.eager.raw_length+1}),/未知/);
  await assert.rejects(loader.read({...m.eager,offset:2}),/未知/);
  assert.throws(() => packSpans({...m,format:'njupt-twin/1'}),/格式/);
  assert.throws(() => packSpans({...m,palette:{...m.palette,offset:m.palette.offset+1}}),/分段/);
  assert.throws(() => packSpans({...m,palette:{...m.palette,raw_length:undefined}}),/分段/);
  assert.throws(() => packSpans({...m,palette:{...m.palette,raw_length:FULL_PACK_LIMIT+1}}),/分段/);
});
test('reject and cancel a non-range host before taking an oversized body', async () => {
  let cancelled=false;
  const big = {...m,chunks:[...m.chunks,{offset:pack.length,length:FULL_PACK_LIMIT,raw_length:48}]};
  const reader=packReader('twin.pack',big,{fetcher:async ()=>new Response(new ReadableStream({
    cancel() {cancelled=true;},
  }))});
  await assert.rejects(reader.read(m.eager),/32 MiB/);
  assert.equal(cancelled,true);
});
test('refuse corrupted, truncated, concatenated and wrapped streams or incorrect decoded size', async () => {
  const invalid=[
    [Buffer.from([255,255]),raw[0].length],
    [parts[0].subarray(0,-1),raw[0].length],
    [Buffer.concat([parts[0],parts[1]]),raw[0].length],
    [deflateSync(raw[0]),raw[0].length],
    [gzipSync(raw[0]),raw[0].length],
    [parts[0],raw[0].length-1],
    [parts[0],raw[0].length+1],
    [deflateRawSync(Buffer.alloc(raw[0].length)),raw[0].length],
  ];
  for (const [bytes,length] of invalid) {
    const candidate=fixture([bytes,...parts.slice(1)],[length,...raw.slice(1).map(x=>x.length)]);
    const result=packReader('twin.pack',candidate,{fetcher:async ()=>new Response(bytes,
      range(0,bytes.length-1,bytes.length+parts[1].length+parts[2].length))}).read(candidate.eager);
    await assert.rejects(result,/解压失败/);
  }
});
test('unsupported raw deflate reports a clear error before a pack request', async t => {
  t.mock.method(globalThis,'DecompressionStream',()=> { throw Error('unsupported'); });
  const reader=packReader('twin.pack',m,{fetcher:async ()=>assert.fail('must not fetch')});
  await assert.rejects(reader.read(m.eager),/不支持 deflate-raw/);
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
