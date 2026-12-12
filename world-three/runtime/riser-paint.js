// Original vector mural, viewed from the foot. The horizontal stone is not
// part of its UV chart: each row occupies exactly one vertical rise.
import * as THREE from 'three/webgpu';

function mural({sky, bands, ribbon, clouds, cloud, doves, dove}) {
  const sheet = document.createElement('canvas');
  sheet.width = 1024;
  sheet.height = 384;
  const ctx = sheet.getContext('2d', {alpha: false});
  ctx.setTransform(sheet.width, 0, 0, -sheet.height, 0, sheet.height);
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, 1, 1);
  // Each cubic control station is [height, left, right]. Overpaint from
  // the far edge inward so no blue sampling cracks form between bands.
  for (let i = 0; i < bands.length; i++) {
    const edge = ([h, a, b]) => [a + (b - a) * i / bands.length, h];
    const right = ([h, , b]) => [b, h];
    ctx.beginPath();
    ctx.moveTo(...edge(ribbon[0]));
    for (let j = 1; j < ribbon.length; j += 3) {
      ctx.bezierCurveTo(...edge(ribbon[j]), ...edge(ribbon[j+1]), ...edge(ribbon[j+2]));
    }
    ctx.lineTo(...right(ribbon.at(-1)));
    for (let j = ribbon.length - 2; j >= 2; j -= 3) {
      ctx.bezierCurveTo(...right(ribbon[j]), ...right(ribbon[j-1]), ...right(ribbon[j-2]));
    }
    ctx.fillStyle = bands[i];
    ctx.fill();
  }
  ctx.fillStyle = cloud;
  for (const [u, v, span] of clouds) {
    ctx.save();
    ctx.translate(u,v);
    ctx.scale(span, span);
    for (const [x, y, rx, ry] of [[0,0,.5,.061], [-.28,.041,.142,.091],
      [-.086,.079,.174,.124], [.102,.044,.128,.092], [.266,.022,.153,.059],
      [-.087,-.074,.244,.038]]) {
      ctx.beginPath();
      ctx.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }
  // White dove silhouettes. Wing and forked tail are proportions, not decals.
  ctx.fillStyle = dove;
  for (const [u, v, span, angle] of doves) {
    ctx.save();
    ctx.translate(u,v);
    ctx.scale(span, span*1.9);
    ctx.rotate(angle*Math.PI/180);
    ctx.beginPath();
    ctx.moveTo(.54,.074);
    ctx.bezierCurveTo(.42,.083,.43,.219,.245,.13);
    ctx.lineTo(.145,.08);
    ctx.bezierCurveTo(-.13,.098,-.11,.31,-.417,.392);
    ctx.quadraticCurveTo(-.335,.141,-.146,.001);
    ctx.lineTo(-.473,.022);
    ctx.lineTo(-.369,-.065);
    ctx.lineTo(-.452,-.159);
    ctx.lineTo(-.107,-.101);
    ctx.bezierCurveTo(.077,-.18,.265,-.053,.351,.024);
    ctx.fill();
    ctx.restore();
  }
  const map = new THREE.CanvasTexture(sheet);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = map.wrapT = THREE.ClampToEdgeWrapping;
  map.anisotropy = 4;
  return map;
}

export function paintRisers(geometry, group, stone, paint) {
  if (!paint || group.id !== paint.material_id) return stone;
  const {rows, triangles} = paint;
  const selected = new Set(triangles);
  if (!rows.length || triangles.length !== 2 * rows.length || selected.size !== triangles.length) {
    throw new Error('Incomplete mural');
  }
  const uv = new THREE.BufferAttribute(new Float32Array(geometry.attributes.position.count * 2), 2);
  rows.forEach((row, i) => {
    for (let c = 0; c < 4; c++) uv.setXY(row[c], c % 2, (i + (c >> 1)) / rows.length);
  });
  // Partition only the GPU draw list. The support prefix, positions, winding,
  // authored index arrays and per-fragment illumination remain unchanged.
  const plain = [], colored = [];
  for (let i = 0; i < group.indices.length; i += 3) {
    const bucket = selected.has(i / 3) ? colored : plain;
    bucket.push(group.indices[i], group.indices[i+1], group.indices[i+2]);
  }
  if (colored.length !== triangles.length * 3 || triangles.some(t => t < group.ground_triangles)) {
    throw new Error('Invalid riser selection');
  }
  geometry.setAttribute('uv', uv);
  geometry.setIndex(plain.concat(colored));
  geometry.addGroup(0, plain.length, 0);
  geometry.addGroup(plain.length, colored.length, 1);
  const finish = stone.clone();
  finish.color.set(0xffffff);
  finish.map = mural(paint);
  return [stone, finish];
}
