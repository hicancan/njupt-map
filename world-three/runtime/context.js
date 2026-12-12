import * as THREE from 'three/webgpu';
import { shopApronMaterial } from './shop-apron.js';
import { paintRisers } from './riser-paint.js';
import { plantForecourt } from './forecourt.js';

export function addContext(scene, data, camera) {
  const p = data.positions_enu;
  if (data.schema !== 'world-three-context/v1' || p.length % 3) throw new Error('Invalid ground');
  const points = new Float32Array(p.length);
  for (let i = 0; i < p.length; i += 3) {
    points[i] = p[i];
    points[i + 1] = p[i + 2];
    points[i + 2] = -p[i + 1];
  }
  const position = new THREE.BufferAttribute(points, 3);
  let triangles = 0;
  for (const group of data.groups) {
    if (!group.indices.length) continue;
    if (group.indices.length % 3 || group.indices.some(i => !Number.isInteger(i)
      || i < 0 || i >= position.count)) throw new Error('Invalid indices: ' + group.id);
    const material = new THREE.MeshStandardMaterial({
      color: group.color, roughness: group.roughness ?? 0.87, flatShading: true,
    });
    const base = shopApronMaterial(group, material, data.shop_apron_enu);
    const split = data.ground_receives_only ? (group.ground_triangles ?? 0) * 3 : 0;
    if (!Number.isInteger(split) || split < 0 || split > group.indices.length) {
      throw new Error('Invalid dry ground range: ' + group.id);
    }
    for (const [indices, casts] of [
      [group.indices.slice(0, split), false], [group.indices.slice(split), true],
    ]) {
      if (!indices.length) continue;
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute('position', position);
      geometry.setIndex(indices);
      geometry.computeVertexNormals();
      const finish = !casts && data.paving_finishes?.find(row => row.material_id === group.id);
      const mesh = new THREE.Mesh(geometry, paintRisers(geometry, group,
        finish ? shopApronMaterial(group, base, finish) : base, data.riser_paint));
      mesh.castShadow = casts;
      mesh.receiveShadow = true;
      mesh.name = group.id;
      scene.add(mesh);
      triangles += indices.length / 3;
    }
  }
  const planted = data.tree_style === 'registered-gate'
    ? plantForecourt(scene, camera, data.trees, data.tree_style) : null;
  return { triangles, ...(planted ? { planted } : {}) };
}
