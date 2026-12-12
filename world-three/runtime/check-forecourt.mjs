/**
 * Verify the frozen P4 seats and the two levels of the canopy asset.
 * Run: node world-three/runtime/check-forecourt.mjs build/world-three/checkpoint/static
 */
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { join } from 'node:path';
import * as THREE from 'three/webgpu';
import { addContext } from './context.js';
import { plantForecourt } from './forecourt.js';

const stage = process.argv[2];
assert(stage, 'Pass the static directory containing manifest.json');
const read = file => readFile(join(stage, file), 'utf8').then(JSON.parse);
const manifest = await read('manifest.json');
const data = await read(manifest.context.file);
const pose = Object.values(manifest.cameras).find(c => c.id === 'P4');
const camera = new THREE.PerspectiveCamera(pose.vfov, pose.viewport[0]/pose.viewport[1], pose.near, pose.far);
camera.position.fromArray(pose.position);
camera.lookAt(...pose.target);

const terrain = new THREE.Scene();
// Only the grass batch supports these seats. Do not create unrelated browser
// resources (e.g. the library's canvas mural) during this Node raycast.
addContext(terrain, {...data, groups: data.groups.filter(g => g.id === 'grass')}, camera);
const grass = terrain.getObjectByName('grass');
const anchors = data.trees.flatMap((t, i) => t.rule === 'forecourt' ? [i] : []);
assert.equal(anchors.length, 28, 'Changed P4 seat set');
const verge = anchors.filter(i => data.trees[i].species === 'broadleaf');
assert.deepEqual(verge.map(i => data.trees[i].source_id),
  [...'BCDE'].map(id => '仙林/greens/088/south/' + id));
assert.equal(anchors.filter(i => data.trees[i].height_m >= 7).length, 24);
assert.equal(new Set(anchors.map(i => data.trees[i].position_enu.slice(0, 2).join(','))).size, anchors.length,
  'Duplicate forecourt seat');
const ray = new THREE.Raycaster(new THREE.Vector3(), new THREE.Vector3(0, -1, 0), 0, 2);
for (const i of anchors) {
  const [east, north, up] = data.trees[i].position_enu;
  ray.ray.origin.set(east, up + 1, -north);
  const hit = ray.intersectObject(grass)[0];
  assert(hit && Math.abs(hit.point.y - up) < .001, 'No matching grass under seat ' + i);
}

function audit() {
  const scene = new THREE.Scene();
  const report = plantForecourt(scene, camera, data.trees);
  assert.equal(report.near, 19);
  assert.equal(report.distal, 5);
  assert.equal(report.verge, 4);
  assert.equal(scene.children.length, 6, 'Expected near/distal/verge wood and leaves only');
  const model = createHash('sha256'), placements = createHash('sha256');
  const batches = {wood: [], leaves: []};
  const m = new THREE.Matrix4();
  const vec = new THREE.Vector3();
  for (const mesh of scene.children) {
    assert(mesh.isInstancedMesh && mesh.castShadow && mesh.receiveShadow);
    const indices = mesh.userData.treeIndices;
    assert.equal(indices.length, mesh.count);
    const { attributes, index } = mesh.geometry;
    model.update(index.array);
    placements.update(mesh.instanceMatrix.array);
    for (const attr of Object.values(attributes)) model.update(attr.array);
    if (mesh.material.map) {
      batches.leaves.push(...indices);
      model.update(mesh.material.map.image.data);
      const pos = attributes.position;
      let radius = 0, top = 0;
      for (let j = 0; j < pos.count; j++) {
        radius = Math.max(radius, Math.hypot(pos.getX(j), pos.getZ(j)));
        top = Math.max(top, pos.getY(j));
      }
      assert(Math.abs(radius - .5) < 1e-6 && Math.abs(top - 1) < 1e-6, 'Unnormalized crown');
    } else {
      batches.wood.push(...indices);
    }
    indices.forEach((i, row) => {
      const {position_enu: [e, n, u], crown_m, height_m} = data.trees[i];
      mesh.getMatrixAt(row, m);
      assert(vec.setFromMatrixPosition(m).distanceTo(new THREE.Vector3(e, u, -n)) < .0001,
        'Position changed at seat ' + i);
      assert(vec.setFromMatrixScale(m).distanceTo(new THREE.Vector3(crown_m, height_m, crown_m)) < .0001,
        'Scale changed at seat ' + i);
    });
  }
  for (const part of Object.values(batches)) assert.deepEqual(part.sort((a, b) => a - b), anchors);
  return {...report, modelSha256: model.digest('hex'), matricesSha256: placements.digest('hex')};
}
const before = structuredClone(data.trees);
const a = audit();
assert.deepEqual(a, audit(), 'Non-repeatable geometry, matrices, or atlas');
assert.deepEqual(data.trees, before, 'Mutated source data');
assert.throws(() => plantForecourt(new THREE.Scene(), camera, [
  {...data.trees[anchors[0]], height_m: 1},
]), /Unsupported forecourt plant/);
console.log(JSON.stringify(a));
