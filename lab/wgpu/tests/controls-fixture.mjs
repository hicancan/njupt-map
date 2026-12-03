// Minimal compressed scene with nonzero bases, one bound room, tagged context and untagged foliage.
import {deflateRawSync} from 'node:zlib';

const E=682095.93, N=3554259.068;
export const physicalOrigin=[118.93,32.11];
const colors=[
  ['grass','#557636','grass'],['structure','#ca4638','plain'],
  ['context','#aa83ce','plain'],['glass','#415057','glass'],
  ['tree','#357c29','foliage'],['water','#327081','water'],
];
const materials=colors.map(([id,base_color,kind])=>({
  id,base_color,roughness:.75,metallic:0,pattern:{kind},emission:id==='glass'?'room':null,
}));
function mesh(material, faces) {
  const vertices=[],indices=[];
  for (const [normal,...quad] of faces) {
    const at=vertices.length;
    for (const p of quad) vertices.push([p,normal]);
    indices.push(at,at+1,at+2,at,at+2,at+3);
  }
  return {vertices,indices,material};
}
const top=(x,y,z)=>[[0,0,1],[-x,-y,z],[x,-y,z],[x,y,z],[-x,y,z]];
const front=(x,y,z,h)=>[[0,-1,0],[-x,y,z],[x,y,z],[x,y,h],[-x,y,h]];
function block(x,y,z,mat) {
  return mesh(mat,[top(x,y,z),front(x,-y,0,z),
    [[0,1,0],[x,y,0],[-x,y,0],[-x,y,z],[x,y,z]],
    [[-1,0,0],[-x,y,0],[-x,-y,0],[-x,-y,z],[-x,y,z]],
    [[1,0,0],[x,-y,0],[x,y,0],[x,y,z],[x,-y,z]],
  ]);
}
const terr=mesh(0,[top(164,135,4)]);
const a=block(7,6,16,1), b=block(6,7,11,1), c=block(5,6,16,2);
const windowPane=mesh(3,[front(2,-6.06,6,11)]);
const leaf=block(2.7,2.7,13,4), water=mesh(5,[top(13,6,4.055)]);
const none=65535;
const instance=(mesh,x,y,z,building=none,room=none,flags=0)=>({mesh,x,y,z,building,room,flags});
const eager=[
  instance(0,0,0,0),instance(1,-12,6,4,0,none,1),instance(2,13,9,4,1,none,1),
  instance(3,31,7,4,none,none,2), instance(4,-31,8,4), instance(5,0,-20,0),
];
const detail=[instance(0,-12,6,4,0),instance(1,-12,6,4,0,0)];
function section(meshes,instances) {
  const nv=meshes.reduce((n,q)=>n+q.vertices.length,0), ni=meshes.reduce((n,q)=>n+q.indices.length,0);
  const vs=32+24*meshes.length, ix=vs+16*nv, ins=ix+4*ni;
  const b=Buffer.alloc(ins+32*instances.length);
  b.write('NJTS');
  [meshes.length,instances.length,nv,ni].forEach((n,i)=>b.writeUInt32LE(n,4+4*i));
  let v0=0,i0=0;
  for (const [i,m] of meshes.entries()) {
    const a=32+24*i;
    for (const [j,n] of [v0,m.vertices.length,i0,m.indices.length].entries()) b.writeUInt32LE(n,a+4*j);
    b.writeFloatLE(.01,a+16);b.writeUInt16LE(m.material,a+20);
    for (const [[x,y,z],norm] of m.vertices) {
      const d=vs+16*v0++;
      for (const [k,q] of [x,y,z].entries()) b.writeInt16LE(Math.round(q*100),d+2*k);
      norm.forEach((q,k)=>b.writeInt8(q*127,d+6+k));b.writeUInt8(255,d+9);
      b.writeInt16LE(Math.round(x*64),d+10);b.writeInt16LE(Math.round(y*64),d+12);
    }
    for (const q of m.indices) b.writeUInt32LE(q,ix+4*i0++);
  }
  for (const [k,i] of instances.entries()) {
    const p=ins+32*k;
    [i.x,i.y,i.z].forEach((v,j)=>b.writeFloatLE(v,p+4*j));b.writeInt16LE(32767,p+18);
    [i.mesh,i.building,i.room,i.flags].forEach((v,j)=>b.writeUInt16LE(v,p+20+2*j));
  }
  return b;
}
export function fixture() {
  const raw=[section([terr,a,b,c,leaf,water],eager),section([],[]),section([a,windowPane],detail)];
  const parts=raw.map(bytes=>deflateRawSync(bytes));
  let offset=0;
  const [initial,palette,chunk]=parts.map((b,i)=> {
    const s={offset,length:b.length,raw_length:raw[i].length};offset+=b.length;return s;
  });
  const manifest={format:'njupt-twin/2',crs:'EPSG:32650',pack:'twin.pack',
    origin_easting_northing:[E,N],origin_lonlat:physicalOrigin,eager:initial,
    palette:{...palette,count:0},chunks:[{...chunk,id:'0_0',bounds:[-64,-64,64,64],buildings:[0]}],
    buildings:['test/A','test/B'],rooms:['test/A-101'],materials};
  return {manifest,pack:Buffer.concat(parts)};
}
