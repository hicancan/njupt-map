import {cameraOptions} from './camera.mjs';

const insetKeys = ['top','right','bottom','left'];
const zero = Object.freeze({top:0,right:0,bottom:0,left:0});
const hard = Object.freeze({minZoom:-2,maxZoom:28,minPitch:0,maxPitch:85});
const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
const copy = ({center, padding, ...view}) => ({
  ...view, center:[...center], ...(padding ? {padding:{...padding}} : {}),
});
const same = (a,b) => a.center[0] === b.center[0] && a.center[1] === b.center[1] &&
  a.zoom === b.zoom && a.bearing === b.bearing && a.pitch === b.pitch &&
  insetKeys.every(key => (a.padding ?? zero)[key] === (b.padding ?? zero)[key]);

function finite(value, label) {
  if (!Number.isFinite(value)) throw new TypeError(`${label} must be a finite number`);
  return value;
}

function insets(padding, base = zero) {
  if (padding === undefined) return base;
  if (typeof padding === 'number') padding = Object.fromEntries(insetKeys.map(k => [k,padding]));
  if (!padding || typeof padding !== 'object' || Array.isArray(padding)) throw new TypeError('invalid camera padding');
  return Object.fromEntries(insetKeys.map(key => {
    const v = padding[key] === undefined ? base[key] : finite(padding[key],key);
    if (v < 0) throw new RangeError('camera padding must be nonnegative');
    return [key,v];
  }));
}
function boundedLimits(update, prior) {
  if (!update || typeof update !== 'object' || Array.isArray(update)) throw new TypeError('invalid camera limits');
  const next = Object.fromEntries(Object.keys(hard).map(k => [k,update[k] === undefined ? prior[k] : finite(update[k],k)]));
  if (next.minZoom < hard.minZoom || next.maxZoom > hard.maxZoom || next.minZoom > next.maxZoom ||
    next.minPitch < hard.minPitch || next.maxPitch > hard.maxPitch || next.minPitch > next.maxPitch) {
    throw new RangeError('invalid camera zoom or pitch limits');
  }
  return next;
}
function updated(prior, update, limits) {
  if (!update || typeof update !== 'object' || Array.isArray(update)) throw new TypeError('invalid camera update');
  const present = key => update[key] !== undefined ? update[key] : prior[key];
  const camera = cameraOptions({center:present('center'),bearing:finite(present('bearing'),'bearing'),
    zoom:clamp(finite(present('zoom'),'zoom'),limits.minZoom,limits.maxZoom),
    pitch:clamp(finite(present('pitch'),'pitch'),limits.minPitch,limits.maxPitch)});
  const padding = insets(update.padding,prior.padding ?? zero);
  if (insetKeys.some(k => padding[k] !== 0)) camera.padding = padding;
  return camera;
}
function viewport({cssW,cssH,pxW,pxH}) {
  return {width:cssW,height:cssH,render_width:pxW,render_height:pxH};
}
function checkLngLat(point) {
  if (!Array.isArray(point) || point.length !== 2 || !point.every(Number.isFinite)
      || Math.abs(point[1]) > 85.051129) throw new TypeError('point must be [longitude, latitude]');
  return point;
}

export function createCameraController({initial, camera, cameraLimits, viewer, verify, changed,
  size, prepared, refresh, presented, now, reducedMotion, report}) {
  let limits = boundedLimits(cameraLimits ?? {},hard);
  let current = updated(initial,camera ?? {},limits), motion = null, moving = false, input = null;
  const listeners = {move:new Set(), moveend:new Set(), click:new Set()};
  function emit(type, data = {}) {
    if (!listeners[type].size) return;
    const event = {type,...data};
    for (const fn of [...listeners[type]]) {
      if (listeners[type].has(fn)) {
        try { fn(event); } catch (error) { report(error); }
      }
    }
  }
  function apply(next) {
    if (same(current,next)) return;
    current = next;
    changed();
    moving = true;
    emit('move',{camera:copy(current)});
  }
  function ended() {
    if (!moving) return;
    moving = false;
    emit('moveend',{camera:copy(current)});
  }
  function endMotion() {
    const prior = motion;
    motion = null;
    prior?.sampler.free();
  }
  function interrupt() {
    if (motion) {
      endMotion();
      ended();
    }
  }
  function stop() {
    endMotion();
    input?.reset();
    ended();
  }
  function immediate(to) {
    stop();
    apply(to);
    ended();
  }
  function start(update, fly) {
    const target = updated(current,update,limits);
    const duration = update.duration === undefined ? undefined : finite(update.duration,'duration');
    const curve = update.curve === undefined ? 1.42 : finite(update.curve,'curve');
    if (duration < 0 || curve <= 0) throw new RangeError('duration must be nonnegative and curve positive');
    if (update.essential !== undefined && typeof update.essential !== 'boolean') throw new TypeError('essential must be a boolean');
    stop();
    if (same(current,target)) return;
    if (duration === 0 || (!update.essential && reducedMotion())) {
      apply(target); ended(); return;
    }
    const sampler = viewer.map_motion(JSON.stringify({
      from:current,to:target,duration,curve,fly,...viewport(size()),
    }));
    const ms = sampler.duration_ms();
    if (ms === 0) {
      sampler.free();
      apply(target); ended(); return;
    }
    motion = {sampler, ms, target, since:now()};
  }
  function adjusted(update, before, after) {
    let to = updated(current,update,limits);
    if (before && after && (!same(current,to) || before[0] !== after[0] || before[1] !== after[1])) {
      const result = JSON.parse(viewer.map_anchor(JSON.stringify({
        ...viewport(size()),from:current,to,before,after,
      })));
      to = updated({...to,padding:undefined},result,limits);
    }
    apply(to);
  }
  function setLimit(name, value) {
    const next = boundedLimits({[name]:value},limits);
    limits = next;
    immediate(updated(current,{},limits));
  }
  function eventSet(type) {
    if (!Object.hasOwn(listeners,type)) throw new TypeError('camera event must be move, moveend, or click');
    return listeners[type];
  }

  const api = {
    jumpTo(update) { verify(); immediate(updated(current,update,limits)); },
    easeTo(update) { verify(); start(update,false); },
    flyTo(update) { verify(); start(update,true); },
    stop() { verify(); stop(); },
    setCamera(value) {
      verify();
      // Keep the external frame-by-frame setter strict and synchronous.
      cameraOptions(value);
      immediate(updated({...current,padding:undefined},value,limits));
    },
    getCamera() { verify(); return copy(current); },
    getCenter() { verify(); return [...current.center]; },
    getZoom() { verify(); return current.zoom; },
    getBearing() { verify(); return current.bearing; },
    getPitch() { verify(); return current.pitch; },
    getMinZoom() { verify(); return limits.minZoom; },
    getMaxZoom() { verify(); return limits.maxZoom; },
    getMinPitch() { verify(); return limits.minPitch; },
    getMaxPitch() { verify(); return limits.maxPitch; },
    setMinZoom(value) { verify(); setLimit('minZoom',value); },
    setMaxZoom(value) { verify(); setLimit('maxZoom',value); },
    setMinPitch(value) { verify(); setLimit('minPitch',value); },
    setMaxPitch(value) { verify(); setLimit('maxPitch',value); },
    steer(turn, lean) {
      verify();
      immediate(updated(current,{bearing:current.bearing + finite(turn,'turn'),
        pitch:current.pitch + finite(lean,'lean')},limits));
    },
    cameraForBounds(bounds, options = {}) {
      verify();
      if (!Array.isArray(bounds) || bounds.length !== 2) throw new TypeError('expected [southwest, northeast] bounds');
      bounds.forEach(checkLngLat);
      const fit = {padding:insets(options.padding)};
      for (const k of ['pitch','bearing','maxZoom']) if (options[k] !== undefined) fit[k] = finite(options[k],k);
      return JSON.parse(viewer.map_bounds(JSON.stringify({current,bounds,options:fit,limits,...viewport(size())})));
    },
    groundHeight(point) {
      verify();
      return viewer.map_height(...checkLngLat(point)) ?? null;
    },
    unproject(x,y,height) {
      verify();
      finite(x,'x'); finite(y,'y');
      if (height !== undefined) finite(height,'height');
      const {model, size:{cssW,cssH}} = prepared();
      return JSON.parse(viewer.map_unproject(model,cssW,cssH,x,y,height));
    },
    resize() { verify(); refresh(); },
    on(type, callback) {
      verify();
      if (typeof callback !== 'function') throw new TypeError('expected a camera callback');
      const set = eventSet(type);
      set.add(callback);
      return () => set.delete(callback);
    },
    off(type, callback) { verify(); eventSet(type).delete(callback); },
  };
  return {api,
    model(measured) {
      return viewer.map_camera(JSON.stringify(current),measured.cssW,measured.cssH,measured.pxW,measured.pxH);
    },
    bind(bindInput) {
      input = bindInput?.({
        read:()=>current, apply:adjusted, interrupt, end:()=>{if (!motion) ended();},
        click: (x,y,originalEvent) => emit('click',{point:{x,y},lngLat:presented(x,y),originalEvent}),
      });
    },
    tick(time) {
      const active = motion;
      if (active) {
        const elapsed = time - active.since;
        if (elapsed >= active.ms) {
          endMotion();
          apply(active.target);
          if (!motion) ended();
        } else {
          const sampled = JSON.parse(active.sampler.at(Math.max(0,elapsed)));
          apply(updated({...current,padding:undefined},sampled,limits));
        }
      }
      input?.tick(time);
    },
    dispose() {
      endMotion();
      input?.dispose();
      for (const callbacks of Object.values(listeners)) callbacks.clear();
    },
  };
}
