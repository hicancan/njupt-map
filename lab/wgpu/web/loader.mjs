// Importing a module starts its bundle, not any other variant. The scene promise
// is shared by attempts; a backend failure never refetches the eager range.
export async function openRenderer({mode='auto', force, hasGpu, load, scene, canvas, replace, note=()=>{}}) {
  const module = async (variant) => { const m=await load(variant); await m.default(); return m; };
  const firstIsSmall=mode!=='dual', allowGl=mode!=='webgpu-only' && force!=='webgpu';
  async function open(bundle, gl, surface) {
    const m=await bundle;
    const {raw,eager}=await scene;
    const viewer=await m.Viewer.create(surface,raw,eager,gl);
    return {viewer,orbit:m.orbit_camera};
  }
  if(force==='gl' && !allowGl) throw Error('WebGL 2 is not in this distribution.');
  let dual;
  if(hasGpu && force!=='gl') {
    const variant=firstIsSmall?'webgpu-only':'dual';
    const candidate=module(variant);
    if(!firstIsSmall) dual=candidate;
    try { return {...await open(candidate,false,canvas), variant}; }
    catch(e) {
      // Parsing/range failures are not backend failures and must not trigger a
      // second download. The rejected scene promise propagates as-is.
      await scene;
      if(!allowGl) throw e;
      note(String(e)); canvas=replace(canvas);
    }
  } else if(!allowGl) throw Error('WebGPU unavailable on this device or origin.');
  return {...await open(dual||module('dual'),true,canvas),variant:'dual'};
}
