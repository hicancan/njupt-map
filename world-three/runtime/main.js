import * as THREE from 'three/webgpu';
import { color, mix, positionWorldDirection, smoothstep } from 'three/tsl';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { KTX2Loader } from 'three/addons/loaders/KTX2Loader.js';
import { MeshoptDecoder } from 'meshoptimizer/meshopt_decoder.module.js';
import { addContext } from './context.js';
import { bindBakedLight } from './baked-light.js';

const params = new URLSearchParams(location.search);
const message = document.querySelector('#message');
const report = window.worldThree = {
  ready: false, isolated: crossOriginIsolated, sharedArrayBuffer: typeof SharedArrayBuffer,
  phases: {}, models: [], failed: null, bake: params.get('bake') ?? 'on',
};
const mark = name => { report.phases[name] = Math.round(performance.now() * 10) / 10; };
const nextFrame = () => new Promise(resolve => requestAnimationFrame(resolve));
const manifestURL = new URL('./manifest.json', document.baseURI);

async function asset(ref) {
  const url = new URL(ref.file, manifestURL);
  if (url.origin !== location.origin || !url.pathname.startsWith(new URL('.', manifestURL).pathname)) {
    throw new Error('External scene resource');
  }
  const response = await fetch(url);
  if (!response.ok) throw new Error(ref.file + ': HTTP ' + response.status);
  const bytes = await response.arrayBuffer();
  if (ref.sha256) {
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
    const hash = Array.from(digest, b => b.toString(16).padStart(2, '0')).join('');
    if (hash !== ref.sha256) throw new Error(ref.file + ': SHA-256 mismatch');
  }
  return bytes;
}

function configureLight(scene, camera, options = {}) {
  // Physical daylight in linear space, with a diffuse sky fill and no baked sun.
  const sky = options.sky || '#6ca0d2', horizon = options.horizon || '#e1e9ea';
  scene.backgroundNode = mix(color(horizon), color(sky), smoothstep(0, 0.75, positionWorldDirection.y));
  scene.fog = new THREE.FogExp2(horizon, options.fog ?? 0.0026);
  const hemi = new THREE.HemisphereLight(0xe1efff, 0xd6c5af, options.skyIntensity ?? 1.65);
  const sun = new THREE.DirectionalLight(0xffefd6, options.sunIntensity ?? 3.2);
  const direction = new THREE.Vector3(...(options.sun || [-0.45, 0.86, 0.38])).normalize();
  const focus = options.shadowTarget ? new THREE.Vector3(...options.shadowTarget)
    : camera.getWorldDirection(new THREE.Vector3()).multiplyScalar(24).add(camera.position);
  const radius = options.shadowRadius ?? 46;
  sun.target.position.copy(focus);
  sun.position.copy(focus).addScaledVector(direction, radius * 2.5);
  sun.castShadow = true;
  sun.shadow.mapSize.setScalar(2048);
  Object.assign(sun.shadow.camera, {
    left: -radius, right: radius, top: radius, bottom: -radius,
    near: 0.2, far: radius * 5,
  });
  sun.shadow.camera.updateProjectionMatrix();
  sun.shadow.normalBias = 0.022;
  sun.shadow.bias = -0.00013;
  sun.shadow.radius = 1.25;
  scene.add(hemi, sun, sun.target);
}

function validateCamera(pose) {
  const valid = (v, n) => Array.isArray(v) && v.length === n && v.every(Number.isFinite);
  if (!pose || !valid(pose.position, 3) || !valid(pose.target, 3) || !valid(pose.viewport, 2)
    || !pose.viewport.every(v => Number.isInteger(v) && v > 0)
    || !(0 < pose.vfov && pose.vfov < 180 && 0 < pose.near && pose.near < pose.far)
    || pose.position.every((x, i) => x === pose.target[i])) {
    throw new Error('Invalid fixed camera');
  }
}

async function start() {
  const renderer = new THREE.WebGPURenderer({
    antialias: true, alpha: false, forceWebGL: params.get('backend') === 'webgl2',
  });
  const loading = fetch(manifestURL).then(r => {
    if (!r.ok) throw new Error('manifest.json HTTP ' + r.status);
    return r.json();
  });
  await renderer.init();
  report.backend = renderer.backend.isWebGPUBackend ? 'webgpu' : 'webgl2';
  if (params.get('backend') === 'webgpu' && report.backend !== 'webgpu') {
    throw new Error('WebGPU requested; no adapter');
  }
  mark('renderer');
  const manifest = await loading;
  const cameras = Array.isArray(manifest.cameras)
    ? Object.fromEntries(manifest.cameras.map(c => [c.id, c])) : manifest.cameras;
  const id = params.get('camera') ?? Object.keys(cameras)[0];
  const pose = cameras[id];
  validateCamera(pose);
  const [width, height] = pose.viewport;
  const camera = new THREE.PerspectiveCamera(pose.vfov, width / height, pose.near, pose.far);
  camera.position.fromArray(pose.position);
  camera.lookAt(...pose.target);
  camera.updateMatrixWorld();
  Object.assign(report, { camera: id, pose, source_commit: manifest.source_commit });
  renderer.setSize(width, height, false);
  renderer.setPixelRatio(1);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.toneMapping = THREE.NeutralToneMapping;
  renderer.toneMappingExposure = manifest.light?.exposure ?? 1;
  document.body.append(renderer.domElement);

  const scene = new THREE.Scene();
  configureLight(scene, camera, { ...manifest.light, ...pose.light });
  const ktx = new KTX2Loader().setTranscoderPath(new URL('./basis/', manifestURL).href)
    .setWorkerLimit(2).detectSupport(renderer);
  const loader = new GLTFLoader().setKTX2Loader(ktx).setMeshoptDecoder(MeshoptDecoder);
  const failures = [];
  loader.manager.onError = url => failures.push(url);
  const applicable = r => !r.cameras || r.cameras.includes(id);
  const refs = manifest.models.filter(applicable);
  if (!refs.length) throw new Error('No models for ' + id);
  const context = manifest.context && applicable(manifest.context)
    ? asset(manifest.context).then(raw => JSON.parse(new TextDecoder().decode(raw))) : null;
  const [ground, models] = await Promise.all([context, Promise.all(refs.map(async ref => {
    const bytes = await asset(ref);
    const gltf = await loader.parseAsync(bytes, new URL('.', manifestURL).href);
    if (ref.position) gltf.scene.position.fromArray(ref.position);
    let receivers = 0;
    gltf.scene.traverse(node => {
      if (node.isMesh) {
        if (bindBakedLight(renderer, node, report.bake)) receivers++;
        node.castShadow = !node.material.transparent;
        node.receiveShadow = true;
      }
    });
    return { scene: gltf.scene, file: ref.file, bytes: bytes.byteLength, receivers };
  }))]);
  if (failures.length) throw new Error('Media failed: ' + failures.join(', '));
  if (ground) report.context = addContext(scene, ground, camera);
  for (const {scene: model, ...data} of models) {
    scene.add(model);
    report.models.push(data);
  }
  mark('loaded');
  renderer.info.autoReset = false;
  renderer.info.reset();
  renderer.render(scene, camera);
  report.drawCalls = renderer.info.render.drawCalls;
  report.triangles = renderer.info.render.triangles;
  report.textures = renderer.info.memory.textures;
  mark('submitted');
  await nextFrame();
  // The first WebGPU submission creates the shadow attachment. Wait for a
  // second draw on both backends before taking either side of the A/B.
  renderer.render(scene, camera);
  message.hidden = true;
  await nextFrame();
  mark('presented');
  report.ready = true;
  dispatchEvent(new Event('world-three-ready'));
}
start().catch(error => {
  report.failed = String(error);
  console.error(error);
  message.hidden = false;
  message.textContent = '场景加载失败\n' + report.failed;
});
