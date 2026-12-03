import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {batch,decode,fromCamera,orbit,solar,visible} from '../web/pack.mjs';
assert.throws(()=>decode(new ArrayBuffer(21)));
const noon=solar('2026-06-21T12:00:00+08:00');assert.ok(noon[2]>.97);
assert.ok(solar('2026-06-21T00:00:00+08:00')[2]<0);
assert.throws(()=>solar('2026-06-21T12:00:00'));
assert.deepEqual(fromCamera({position:[0,0,3],quaternion:[0,0,0,1],fov_v_deg:50,width:128,height:72}).at,[0,0,2]);
assert.ok(visible([-128,-640,0,-512],orbit(),16/9));
assert.ok(!visible([-128,-20640,0,-20512],orbit(),16/9));
const root=process.argv[2];if(root){
  const m=JSON.parse(await readFile(root+'/manifest.json','utf8')),pack=await readFile(root+'/twin.pack');
  const get=s=>decode(pack.buffer.slice(pack.byteOffset+s.offset,pack.byteOffset+s.offset+s.length));
  const eager=get(m.eager),pal=eager.meshes.filter(x=>x.flags&1);let batches=0,roomGlass=0,tris=0;
  for(const [j,s] of [eager,...m.chunks.map(get)].entries()){
    const bins=batch(s,pal,j===0,new Set(Array.from({length:m.rooms.length},(_,k)=>k)));
    batches+=bins.length;for(const b of bins){assert.ok(b.ix.every(i=>i<b.vb.length/13));assert.ok(b.vb.every(Number.isFinite));if(b.glow&&m.materials[b.mat].emission==='room')roomGlass++;tris+=b.ix.length/3;}
  }
  console.log(JSON.stringify({batches,triangles:tris,room_emissive_batches:roomGlass,chunks:m.chunks.length}));
}
