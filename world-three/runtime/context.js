import * as THREE from 'three/webgpu';
import { shopApronMaterial } from './shop-apron.js';
import { paintRisers } from './riser-paint.js';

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
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', position);
    geometry.setIndex(group.indices);
    geometry.computeVertexNormals();
    const material = new THREE.MeshStandardMaterial({
      color: group.color, roughness: group.roughness ?? 0.87, flatShading: true,
    });
    const base = shopApronMaterial(group, material, data.shop_apron_enu);
    const mesh = new THREE.Mesh(geometry, paintRisers(geometry, group, base, data.riser_paint));
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    mesh.name = group.id;
    scene.add(mesh);
    triangles += group.indices.length / 3;
  }
  return { triangles };
}
