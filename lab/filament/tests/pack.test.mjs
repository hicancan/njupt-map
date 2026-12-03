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
if(root){
  const {lighting,skyKtx,skyAt}=await import('../web/lighting.mjs');
  const m=JSON.parse(await readFile(root+'/manifest.json','utf8')),p=await readFile(root+'/twin.pack');
  const section=s=>decode(p.buffer.slice(p.byteOffset+s.offset,p.byteOffset+s.offset+s.length));
  const eager=section(m.eager),palette=eager.meshes.filter(x=>x.flags&1),coarse=new Set(eager.instances.filter(i=>i.flags&1).map(i=>i.building)),locked=new Set();
  let crowns=0,room=0;
  for(const ch of m.chunks){
    const s=section(ch);const ids=new Set();
    for(const i of s.instances){
      const mesh=i.mesh<palette.length?palette[i.mesh]:s.meshes[i.mesh-palette.length];
      const mat=m.materials[mesh.mat];if(i.building!==65535 && !(i.flags&1))ids.add(i.building);
      if(mat.id==='foliage')crowns++;if(mat.emission==='room'&&i.room!==65535)room++;
    }
    assert.deepEqual([...ids].sort(),[...ch.buildings].sort());
    for (const id of ids){assert.ok(coarse.delete(id),'detail must replace an existing coarse ID');assert.ok(!locked.has(id));locked.add(id);}
  }
  assert.ok(crowns>0);assert.ok(room>0);
  assert.ok([...coarse].every(i=>!locked.has(i)));
  const sky=lighting(solar('2026-09-21T12:00:00+08:00')),night=lighting(solar('2026-09-21T20:00:00+08:00'));assert.ok(sky.ev>night.ev+5);
  assert.notDeepEqual(skyAt(sky,[0,0,1]),skyAt(sky,[0,1,0]));assert.equal(new DataView(skyKtx(sky).buffer).getUint32(52,true),6);
  console.log(JSON.stringify({replacedBuildings:[...locked].map(i=>m.buildings[i]),nonReplacedCoarse:coarse.size,foliageInstances:crowns,roomWindowInstances:room}));
}
