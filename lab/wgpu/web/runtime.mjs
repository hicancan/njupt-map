import {geoScenePoint, shiftCenter} from './camera.mjs';
import {createCameraController} from './camera-controller.mjs';
import {intervals, projection} from './map.mjs';

const NONE = 0xffffffff;
const modes = new Map([['lit',1],['free',2],['busy',3]]);
const appearances = new Map([['auto',0],['light',1],['dark',2]]);
function unit(value, name) {
  if (!Number.isFinite(value) || value < 0 || value > 1) {
    throw new RangeError(`${name} must be a finite number in [0, 1]`);
  }
  return value;
}
const noHit = () => ({building:null,room:null});
export function createRuntime({canvas,viewer,manifest,reader,transport,variant,backend,adapter,
  camera: initialCamera,cameraLimits,bindInput,env}) {
  const origin = [...manifest.origin_easting_northing];
  const buildings = Object.freeze([...manifest.buildings]), rooms = Object.freeze([...manifest.rooms]);
  const buildingIndex = new Map(buildings.map((id,i)=>[id,i]));
  const roomIndex = new Map(rooms.map((id,i)=>[id,i]));
  const loaded = [], listeners = new Set(), samples = [];
  const started = env.epoch ?? env.now();
  let time = new Date().toISOString(), sceneJSON, toScreen, size, prior = null, fps = null, lastSample = -Infinity;
  let lastStats = null, first = null, firstDetail = null, drawnJSON, error = null, streaming = false;
  let checkedCamera, hasPalette = false, requestId, dead = false, presentedId = null;
  const resetTiming = () => { samples.length=0; prior=null; fps=null; lastSample=-Infinity; };
  const stopObservingVisibility = env.visibility?.(resetTiming);
  let roomModes = new Map(), nextRoomModes = null, highlight = null, changedHighlight = false;
  let hidden = new Set(), nextHidden = null;
  let appearance = 0, flatten = 1, fade = 0, appearanceDirty = false, buildingViewDirty = false;

  const verify = () => { if (dead) throw Error('Renderer is disposed'); };
  function measure() {
    const next = env.size(canvas);
    if (!size || next.cssW !== size.cssW || next.cssH !== size.cssH
        || next.pxW !== size.pxW || next.pxH !== size.pxH) {
      size = next;
      if (canvas.width !== next.pxW) canvas.width = next.pxW;
      if (canvas.height !== next.pxH) canvas.height = next.pxH;
      sceneJSON = null;
    }
    return size;
  }
  const camera = createCameraController({
    initial:{center:shiftCenter(manifest.origin_lonlat,-40,-545),zoom:17.2,bearing:0,pitch:51},
    camera:initialCamera,cameraLimits,viewer,verify,changed:()=>{ sceneJSON=null; },
    size:measure,prepared:()=>{ prepare(); return {model:sceneJSON,size}; },
    refresh:()=>{ env.measure?.(); measure(); },
    presented:(x,y)=>{
      const {cssW,cssH} = measure();
      return drawnJSON ? JSON.parse(viewer.map_unproject(drawnJSON,cssW,cssH,x,y)) : null;
    },
    now:env.now,reducedMotion:env.reducedMotion ?? (()=>false),report:env.report,
  });
  camera.bind(bindInput);
  function prepare() {
    measure();
    if (!sceneJSON) {
      sceneJSON = camera.model(size);
      toScreen = projection(JSON.parse(sceneJSON),size.cssW,size.cssH);
    }
  }
  function notify(now) {
    if (now - lastSample > 240) { fps = intervals(samples); lastSample = now; }
    lastStats = Object.freeze({
      fps:fps?.fps ?? null,p95FrameMs:fps?.p95_frame_ms ?? null,
      sampleFrames:fps?.sample_frames ?? 0,backend,adapter,variant,
      chunksLoaded:loaded.length,chunksTotal:manifest.chunks.length,packMode:transport.mode,
      packRequests:transport.requests,sceneBytes:transport.bytes,
      firstFrameMs:first,firstDetailMs:firstDetail,
      viewportCss:Object.freeze([size.cssW,size.cssH]),renderSize:Object.freeze([size.pxW,size.pxH]),
      sceneTime:time,error,
    });
    for (const callback of listeners) {
      try { callback(lastStats); } catch(e) { env.report(e); }
    }
  }
  async function stream() {
    if (streaming || dead || error || !drawnJSON || drawnJSON === checkedCamera) return;
    const current = drawnJSON;
    try {
      const id = viewer.needed(current)[0];
      if (id === undefined) { checkedCamera = current; return; }
      streaming = true;
      if (!hasPalette) {
        const palette = await reader.read(manifest.palette);
        if (dead) return;
        viewer.set_palette(palette);
        hasPalette = true;
      }
      const bytes = await reader.read(manifest.chunks[id]);
      if (dead) return;
      viewer.add(id,bytes);
      loaded.push(id);
      if (firstDetail === null && viewer.detail_in_view(id,drawnJSON)) presentedId = id;
    } catch(e) {
      if (!dead) error = String(e);
    } finally { streaming = false; }
  }
  function draw(now, initial = false) {
    if (dead) return;
    try {
      camera.tick(now);
      if (dead) return;
      prepare();
      if (nextHidden) {
        viewer.set_hidden(Uint32Array.from(nextHidden));
        hidden = nextHidden;
        nextHidden = null;
      }
      if (appearanceDirty) {
        viewer.set_appearance(appearance);
        appearanceDirty = false;
      }
      if (buildingViewDirty) {
        viewer.set_building_view(flatten,fade);
        buildingViewDirty = false;
      }
      if (nextRoomModes) {
        viewer.room_states(Uint32Array.from(nextRoomModes.keys()),Uint8Array.from(nextRoomModes.values()));
        roomModes = nextRoomModes;
        nextRoomModes = null;
      }
      if (changedHighlight) {
        viewer.highlight(buildingIndex.get(highlight) ?? NONE,roomIndex.get(highlight) ?? NONE);
        changedHighlight = false;
      }
      // The caller can call setCamera 120 times/s, but this is the only work site.
      viewer.frame(sceneJSON,time,Math.max(0,(now-started)/1000));
      drawnJSON = sceneJSON;
      if (initial) return;
      if (presentedId !== null && firstDetail === null && viewer.detail_in_view(presentedId,drawnJSON)) {
        firstDetail = now-started;
        presentedId = null;
      }
      if (env.hidden()) {
        resetTiming();
      } else {
        if (prior !== null && now > prior) {
          samples.push(now-prior);
          if (samples.length > 120) samples.shift();
        }
        prior = now;
      }
      notify(now);
      stream();
      if (!dead) requestId = env.raf(draw);
    } catch(e) {
      if (initial) throw e;
      error = String(e);
      notify(now);
    }
  }

  function dispose() {
    if (dead) return;
    dead = true;
    if (requestId != null) env.cancel(requestId);
    camera.dispose();
    stopObservingVisibility?.();
    env.abort();
    viewer.free?.();
    listeners.clear();
  }
  const api = {
    scene: Object.freeze({buildings,rooms,origin:Object.freeze(origin)}),
    ...camera.api,
    setTime(date) {
      verify();
      if (Object.prototype.toString.call(date) !== '[object Date]' || !Number.isFinite(date.getTime())) {
        throw new TypeError('time must be a valid Date');
      }
      time = date.toISOString();
    },
    setRoomStates(states) {
      verify();
      if (Object.prototype.toString.call(states) !== '[object Map]') throw new TypeError('expected a room-state Map');
      const next = new Map();
      for (const [id,state] of states) {
        if (!modes.has(state)) throw new TypeError('room state must be lit, free or busy');
        const idx = roomIndex.get(id);
        if (idx !== undefined) next.set(idx,modes.get(state));
      }
      const target = nextRoomModes || roomModes;
      if (target.size === next.size && [...next].every(([id,s])=>target.get(id) === s)) return;
      nextRoomModes = next;
    },
    setHidden(ids) {
      verify();
      if (!Array.isArray(ids) || !ids.every(id=>typeof id === 'string')) throw new TypeError('expected an array of building IDs');
      const next = new Set(ids.map(id=>buildingIndex.get(id)).filter(id=>id !== undefined));
      const target = nextHidden || hidden;
      if (target.size !== next.size || [...next].some(id=>!target.has(id))) nextHidden=next;
    },
    setAppearance(mode) {
      verify();
      if (!appearances.has(mode)) throw new TypeError('appearance must be auto, light, or dark');
      const next = appearances.get(mode);
      if (next !== appearance) { appearance=next; appearanceDirty=true; }
    },
    setFlatten(scale) {
      verify();
      const next = unit(scale,'flatten scale');
      if (next !== flatten) { flatten=next; buildingViewDirty=true; }
    },
    setFade(amount) {
      verify();
      const next = unit(amount,'fade amount');
      if (next !== fade) { fade=next; buildingViewDirty=true; }
    },
    setHighlight(id) {
      verify();
      if (id !== null && !buildingIndex.has(id) && !roomIndex.has(id)) return false;
      if (id !== highlight) { highlight=id; changedHighlight=true; }
      return true;
    },
    pick(x,y) {
      verify();
      const {cssW,cssH} = measure();
      if (!Number.isFinite(x) || !Number.isFinite(y) || !drawnJSON
          || x < 0 || y < 0 || x >= cssW || y >= cssH) return noHit();
      return JSON.parse(viewer.pick_entity(drawnJSON,x/cssW,y/cssH));
    },
    project(point) {
      verify();
      if (Array.isArray(point) && point.length === 2) {
        const z = camera.api.groundHeight(point);
        if (z === null) return null;
        point = [...point,z];
      }
      prepare();
      const p = toScreen(geoScenePoint(point,origin));
      return p ? {x:p[0],y:p[1],depthM:p[2]} : null;
    },
    onFrame(callback) {
      verify();
      if (typeof callback !== 'function') throw new TypeError('expected a frame callback');
      listeners.add(callback);
      if (lastStats) callback(lastStats);
      return () => listeners.delete(callback);
    },
    dispose,
  };
  return {api,
    initial() { draw(env.now(),true); },
    start(firstFrameMs) { first=firstFrameMs; notify(env.now()); requestId=env.raf(draw); },
    dispose};
}
