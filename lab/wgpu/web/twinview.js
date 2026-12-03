import mode from './pkg/mode.js';
import {packReader} from './pack.mjs';
import {createRuntime} from './runtime.mjs';
import {bindCameraInput} from './camera-input.mjs';

const raf = () => new Promise(resolve => requestAnimationFrame(resolve));
const inUse = new WeakSet();
const requestModule = async name => {
  const wasm = await import(`./pkg/${name}/twinview.js`);
  await wasm.default();
  return wasm;
};
function sizeFor(canvas) {
  const rect = canvas.getBoundingClientRect();
  const cssW = Math.max(1,rect.width), cssH = Math.max(1,rect.height);
  const ratio = Math.min(window.devicePixelRatio || 1,1.5,8192/Math.max(cssW,cssH));
  return {cssW,cssH,pxW:Math.max(1,Math.round(cssW*ratio)),pxH:Math.max(1,Math.round(cssH*ratio))};
}

/** Mount a reusable campus map. Disable built-in input for externally driven views. */
export async function attach(canvas, {manifestUrl,packUrl,transparentSky = false,interactive = true,
  camera,cameraLimits} = {}) {
  if (!canvas?.ownerDocument || canvas.tagName !== 'CANVAS') throw new TypeError('expected an HTMLCanvasElement');
  if (inUse.has(canvas)) throw Error('This canvas already has a twinview renderer');
  if (!manifestUrl || !packUrl) throw new TypeError('manifestUrl and packUrl are required');
  if (typeof transparentSky !== 'boolean') throw new TypeError('transparentSky must be a boolean');
  if (typeof interactive !== 'boolean') throw new TypeError('interactive must be a boolean');
  if (location.protocol === 'file:') throw Error('Use HTTPS or localhost, not a local index.html file');
  const epoch = performance.now(), abort = new AbortController();
  const transport = {bytes:0,requests:0,mode:null};
  const get = (url,options) => fetch(url,{...options,signal:abort.signal});
  inUse.add(canvas);
  const scene = (async () => {
    const response = await get(manifestUrl);
    if (!response.ok) throw Error(`Manifest HTTP ${response.status}`);
    const raw = await response.text(), manifest = JSON.parse(raw);
    transport.bytes += new TextEncoder().encode(raw).length;
    const reader = packReader(packUrl,manifest,{fetcher:get,onBody: entry => {
      transport.bytes += entry.bytes;
      transport.requests++;
      transport.mode = entry.mode;
    }});
    return {raw,manifest,reader,eager:await reader.read(manifest.eager)};
  })();
  scene.catch(()=>{});
  let viewer, active;
  try {
    let variant, backend;
    const gpu = isSecureContext && navigator.gpu;
    const small = mode === 'dual' ? 'dual' : 'webgpu-only';
    if (gpu) {
      try {
        const bundle = requestModule(small);
        bundle.catch(()=>{});
        const {raw,eager} = await scene;
        const module = await bundle;
        // A failed adapter/device cannot lock the caller's canvas into WebGPU.
        // No blit or persistent second canvas: promote the surviving device.
        const scratch = canvas.ownerDocument.createElement('canvas');
        const {pxW,pxH} = sizeFor(canvas);
        scratch.width = canvas.width = pxW;
        scratch.height = canvas.height = pxH;
        viewer = await module.Viewer.create(scratch,raw,eager,false,transparentSky);
        viewer.bind_canvas(canvas);
        backend = 'WebGPU'; variant = small;
      } catch (error) {
        await scene;  // bad scene data never downloads the fallback
        viewer?.free?.(); viewer = null;
        if (mode === 'webgpu-only') throw error;
      }
    }
    if (!viewer) {
      if (mode === 'webgpu-only') throw Error('WebGPU unavailable on this browser or origin');
      const bundle = requestModule('dual');
      bundle.catch(()=>{});
      const {raw,eager} = await scene;
      const {pxW,pxH} = sizeFor(canvas);
      canvas.width = pxW; canvas.height = pxH;
      if (transparentSky && !canvas.getContext('webgl2',{alpha:true,premultipliedAlpha:true})
          ?.getContextAttributes()?.alpha) throw Error('WebGL 2 needs an alpha-enabled canvas for transparent sky');
      viewer = await (await bundle).Viewer.create(canvas,raw,eager,true,transparentSky);
      backend = 'WebGL2'; variant = 'dual';
    }
    const {manifest,reader} = await scene;
    let measured = sizeFor(canvas);
    const onResize = () => { measured = sizeFor(canvas); };
    const observer = new ResizeObserver(onResize);
    observer.observe(canvas);
    window.addEventListener('resize',onResize);
    const detach = () => {
      observer.disconnect();
      window.removeEventListener('resize',onResize);
      abort.abort();
      inUse.delete(canvas);
    };
    active = createRuntime({canvas,viewer,manifest,reader,transport,variant,backend,adapter:viewer.adapter(),
      camera,cameraLimits,bindInput:interactive ? handlers=>bindCameraInput(canvas,handlers) : undefined,
      env:{epoch,size:()=>measured,measure:onResize,now:()=>performance.now(),
        reducedMotion:()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches,
        raf:requestAnimationFrame.bind(window),
        cancel:cancelAnimationFrame.bind(window),abort:detach,hidden:()=>document.hidden,
        visibility: listener => {
          document.addEventListener('visibilitychange',listener);
          return () => document.removeEventListener('visibilitychange',listener);
        },
        report:e=>window.reportError ? window.reportError(e) : console.error(e)}});
    active.initial();
    const context = canvas.getContext(backend === 'WebGPU' ? 'webgpu' : 'webgl2');
    const queue = backend === 'WebGPU' && context?.getConfiguration?.()?.device?.queue;
    // Eager reaches a renderer presentation boundary before scheduling any palette or chunk.
    if (queue?.onSubmittedWorkDone) await queue.onSubmittedWorkDone();
    else if (backend === 'WebGL2') context?.finish();
    await raf(); await raf();
    active.start(performance.now()-epoch);
    return active.api;
  } catch (error) {
    if (active) active.dispose(); else { viewer?.free?.(); abort.abort(); inUse.delete(canvas); }
    throw error;
  }
}
