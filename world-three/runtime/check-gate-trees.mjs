/** Verify source IDs, root support and deterministic instance batches. */
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import * as THREE from 'three/webgpu';
import { addContext } from './context.js';
import { plantForecourt } from './forecourt.js';

const stage = process.argv[2];
assert(stage, 'Pass the Gate stage');
const load = f => readFile(join(stage,f),'utf8').then(JSON.parse);
const manifest = await load('manifest.json');
const data = await load(manifest.context.file);
const pose = manifest.cameras.nmwai;
const camera = new THREE.PerspectiveCamera(pose.vfov,pose.viewport[0]/pose.viewport[1],pose.near,pose.far);
camera.position.fromArray(pose.position);
camera.lookAt(...pose.target);
const ids = data.trees.map(t => t.source_id);
assert.equal(ids.length,50);
assert.equal(new Set(ids).size,50);
assert.deepEqual(data.tree_exclusions,[]);
const ground = new THREE.Scene();
addContext(ground,{...data,tree_style:undefined,
  groups:data.groups.filter(g => g.id !== 'water').map(g => ({
    ...g, indices:g.indices.slice(0,g.ground_triangles*3),
  })),
},camera);
ground.updateMatrixWorld(true);
const cast = new THREE.Raycaster(new THREE.Vector3(),new THREE.Vector3(0,-1,0),0,2);
for (const {position_enu:[x,n,z],source_id:k} of data.trees) {
  cast.ray.origin.set(x,z+1,-n);
  const hit = cast.intersectObjects(ground.children)[0];
  assert(hit && Math.abs(hit.point.y-z) < .001,'Missing dry TIN support: '+k);
}
function audit() {
  const sc = new THREE.Scene();
  const r = plantForecourt(sc,camera,data.trees,'registered-gate');
  assert.equal(r.near+r.distal+r.verge,50);
  const seen = [[],[]], digest = createHash('sha256');
  for (const m of sc.children) {
    assert(m.isInstancedMesh && m.castShadow && m.receiveShadow);
    const matrix = new THREE.Matrix4(), v = new THREE.Vector3();
    m.userData.treeIndices.forEach((tree,j) => {
      const {position_enu:[x,n,z],crown_m,height_m} = data.trees[tree];
      m.getMatrixAt(j,matrix);
      assert(v.setFromMatrixPosition(matrix).distanceTo(new THREE.Vector3(x,z,-n)) < .0001);
      assert(v.setFromMatrixScale(matrix).distanceTo(new THREE.Vector3(crown_m,height_m,crown_m)) < .0001);
      seen[m.material.map ? 1 : 0].push(tree);
    });
    digest.update(m.instanceMatrix.array);
    for (const attr of Object.values(m.geometry.attributes)) digest.update(attr.array);
  }
  assert.equal(r.batches,sc.children.length);
  const indices = Array.from(data.trees.keys());
  for (const groundOrLeaf of seen) assert.deepEqual(groundOrLeaf.sort((a,b)=>a-b),indices);
  return {...r, instances_sha256:digest.digest('hex')};
}
const result = audit();
assert.deepEqual(result,audit());
console.log(JSON.stringify(result));
