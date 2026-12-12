// A surface finish only. The welded ground, its original material selection,
// the canopy and the collision model all remain in campus metres.
import * as THREE from 'three/webgpu';
import {
  abs, color, dot, float, floor, fract, fwidth, hash, max, min, mix, positionWorld,
  saturate, smoothstep, step, vec2,
} from 'three/tsl';

// Signed winding in the authored EN plane. A bounding rectangle would leak
// across the angled forecourt and into other stretches of the same material.
function inApron(en, ring) {
  let winding = float(0);
  for (let i = 0; i < ring.length; i++) {
    const [e, n] = ring[i], [x, y] = ring[(i + 1) % ring.length];
    if (n === y) continue;
    const at = en.y.sub(n).mul((x - e) / (y - n)).add(e);
    const crossing = step(float(n), en.y).sub(step(float(y), en.y));
    winding = winding.add(crossing.mul(step(en.x, at)));
  }
  return saturate(abs(winding));
}

export function shopApronMaterial(group, base, apron) {
  if (!apron || group.id !== apron.material_id) return base;
  const {pattern} = apron;
  const rings = apron.rings_en ?? [{outer: apron.ring_en, holes: []}];
  const valid = ring => Array.isArray(ring) && ring.length >= 3 && ring.every(p =>
    Array.isArray(p) && p.length === 2 && p.every(Number.isFinite));
  if (!rings.length || !rings.every(({outer, holes}) => valid(outer) && holes.every(valid))) {
    throw new Error('Invalid shop apron: ' + apron.source_id);
  }
  const {size_m: [width, depth], joint_m: joint, joint_color: grout, variation} = pattern;
  if (!(pattern.kind === 'paving' && joint > 0 && joint < Math.min(width, depth)
      && variation >= 0 && variation < 1)) throw new Error('Invalid paving profile');

  const material = new THREE.MeshStandardNodeMaterial({
    color: base.color, roughness: base.roughness, metalness: base.metalness,
    flatShading: base.flatShading,
  });
  const en = positionWorld.xz.mul(vec2(1, -1));
  const size = vec2(width, depth);
  const origin = apron.origin_en;
  const axis = apron.axis_en;
  const dir = axis ? vec2(...axis) : null;
  const rel = origin ? en.sub(vec2(...origin)) : en;
  const local = dir ? vec2(dot(rel, dir), dot(rel, vec2(dir.y.negate(), dir.x))) : rel;
  const uv = local.div(size);
  const cell = floor(uv);
  // One stable aggregate shade per slab; no per-pixel grit, invented cracks,
  // scratches or painted markings. Keep the joint at the specified width
  // even when it is narrower than one pixel.
  const value = hash(cell.x.mul(4096).add(cell.y).add(8388608)).mul(2).sub(1);
  const pixel = max(fwidth(uv), vec2(.00001));
  const fade = smoothstep(.30, .80, max(pixel.x, pixel.y)).oneMinus();
  const d = abs(fract(uv.add(.5)).sub(.5));
  const half = vec2(joint / 2).div(size);
  const overlap = min(d.add(pixel.mul(.5)), half)
    .sub(max(d.sub(pixel.mul(.5)), half.negate()));
  const mask = saturate(overlap.div(pixel));
  const coverage = mask.x.oneMinus().mul(mask.y.oneMinus()).oneMinus();
  const stone = color(apron.stone_color ?? group.color);
  let field = stone;
  if (apron.inlay) {
    const {centre_m: centre, width_m: width, color: ink} = apron.inlay;
    const t = local.x.sub(centre).abs();
    const w = fwidth(local.x).mul(.5).add(.00001);
    field = mix(color(ink), stone, smoothstep(float(width / 2).sub(w), float(width / 2).add(w), t));
  }
  let inside = float(0);
  for (const {outer, holes} of rings) {
    let hit = inApron(en, outer);
    for (const h of holes) hit = hit.mul(inApron(en, h).oneMinus());
    inside = max(inside, hit);
  }
  const slab = field.mul(value.mul(variation).add(1));
  const tiled = mix(slab, color(grout), coverage);
  material.colorNode = apron.stone_color ?
    mix(color(group.color), mix(field, tiled, fade), inside) :
    mix(stone, tiled, inside.mul(fade));
  return material;
}
