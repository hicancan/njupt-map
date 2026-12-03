// Browser pointer/keyboard adapter. The host clock drives it from the renderer's
// frame loop; the camera core owns the terrain movement and all projection.
const radians = Math.PI / 180;
const tolerance = 4;
const decayMs = 180;
const clamp = (n,a,b) => Math.max(a,Math.min(b,n));
const difference = (a,b) => [a[0]-b[0],a[1]-b[1]];
const distance = ([x,y]) => Math.hypot(x,y);
const midpoint = (a,b) => [(a[0]+b[0])/2,(a[1]+b[1])/2];
const angleDelta = (a,b) => Math.atan2(a[0]*b[1]-a[1]*b[0],a[0]*b[0]+a[1]*b[1])/radians;

export function twoFingerMotion(previous, next, towardPitch) {
  const [a,b] = previous, [x,y] = next;
  const old = difference(b,a), span = difference(y,x);
  const da = difference(x,a), db = difference(y,b);
  const from = midpoint(a,b), to = midpoint(x,y);
  const ratio = distance(old) >= 12 && distance(span) >= 12 ? distance(span)/distance(old) : 1;
  const turn = ratio === 1 && (distance(old) < 12 || distance(span) < 12) ? 0 : angleDelta(span,old);
  const vertically = Math.abs(old[1]) < Math.abs(old[0]) && da[1]*db[1] > 0 &&
    Math.abs(da[1]) > Math.abs(da[0])*1.15 && Math.abs(db[1]) > Math.abs(db[0])*1.15 &&
    Math.abs(da[1]-db[1]) < Math.max(5,Math.abs(to[1]-from[1])*.8) &&
    Math.abs(turn) < 8 && Math.abs(Math.log2(ratio)) < .14;
  if (towardPitch || vertically) return {pitch:true,lean:-(to[1]-from[1])*.5};
  return {pitch:false,from,to,turn,zoom:Math.log2(ratio)};
}

export function wheelZoom(dy, mode, viewportHeight) {
  return clamp(-dy*(mode === 1 ? 16 : mode === 2 ? viewportHeight : 1)*.002,-.85,.85);
}
export function inertiaStep(vx,vy,ms) {
  const rate = Math.exp(-ms/decayMs), distance = decayMs*(1-rate);
  return {dx:vx*distance,dy:vy*distance,vx:vx*rate,vy:vy*rate};
}

export function bindCameraInput(canvas,{read,apply,interrupt,end,click},now = () => performance.now()) {
  const owner = canvas.ownerDocument.defaultView ?? window;
  const listeners = new AbortController();
  const opts = {signal:listeners.signal};
  const pointers = new Map();
  let previous = [], starts = [], kind = null, drag = false, wheel = null, wheelEnd = 0;
  let samples = [], coast = null, lastTouchTap = null, gestureMode = null;
  const previousTouchAction = canvas.style.touchAction, previousTabIndex = canvas.getAttribute('tabindex');
  canvas.style.touchAction = 'none';
  if (previousTabIndex === null) canvas.tabIndex = 0;

  const on = (name, fn, extra) => canvas.addEventListener(name,fn,{...opts,...extra});
  const rect = () => canvas.getBoundingClientRect();
  const position = e => {
    const r = rect();
    return [e.clientX-r.left,e.clientY-r.top];
  };
  const points = () => [...pointers.values()].map(p=>p.point);
  const captured = id => {
    try { if (canvas.hasPointerCapture(id)) canvas.releasePointerCapture(id); } catch (_) { /* detached */ }
  };
  const record = (p,time) => {
    if (samples.length && samples.at(-1).time === time) samples.pop();
    samples.push({p,time});
    samples = samples.filter(sample=>time-sample.time <= 140).slice(-10);
  };
  function rebase() {
    previous = points();
    starts = previous;
    gestureMode = null;
    samples = [];
  }
  function reset() {
    const ids = [...pointers.keys()];
    pointers.clear();
    ids.forEach(captured);
    rebase();
    kind = null;
    drag = false;
    coast = wheel = lastTouchTap = null;
    wheelEnd = 0;
  }
  function pivot() {
    const r = rect(), p = read().padding;
    return [(r.width+(p?.left ?? 0)-(p?.right ?? 0))/2,
      (r.height+(p?.top ?? 0)-(p?.bottom ?? 0))/2];
  }
  function adjustZoom(p, delta) {
    apply({zoom:read().zoom+delta},p,p);
  }
  function flush() {
    const next = points();
    if (!next.length || next.length !== previous.length || next.every((p,i)=>p===previous[i])) return;
    if (!drag && !next.some((p,i)=>distance(difference(p,starts[i])) >= tolerance)) return;
    if (!drag) drag = true;
    if (next.length === 2) {
      const m = twoFingerMotion(previous,next,gestureMode === 'pitch');
      if (gestureMode === null) gestureMode = m.pitch ? 'pitch' : 'pinch';
      const v = read();
      if (gestureMode === 'pitch') {
        apply({pitch:v.pitch+(m.lean ?? 0)});
      } else {
        // Once classified as pinch, don't switch to pitch merely because a
        // subsequent sample has the same vertical movement on both contacts.
        const a = midpoint(previous[0],previous[1]), b = midpoint(next[0],next[1]);
        apply({zoom:v.zoom+(m.zoom ?? 0),bearing:v.bearing+(m.turn ?? 0)},a,b);
      }
    } else if (kind === 'rotate') {
      const [dx,dy] = difference(next[0],previous[0]), center = pivot();
      const turn = Math.abs(previous[0][1]-center[1]) > 100 ?
        angleDelta([previous[0][0]-center[0],next[0][1]-center[1]],difference(next[0],center)) :
        dx*.8*(next[0][1]<center[1] ? -1 : 1);
      const v = read();
      apply({bearing:v.bearing+turn,pitch:v.pitch-dy*.5});
    } else {
      apply({},previous[0],next[0]);
    }
    previous = next;
  }
  function pointerDown(e) {
    const touch = e.pointerType === 'touch';
    if ((e.button !== 0 && e.button !== 2) || pointers.size >= 2 ||
        (pointers.size && (!touch || [...pointers.values()].some(p=>!p.touch)))) return;
    e.preventDefault();
    interrupt();
    coast = wheel = null;
    wheelEnd = 0;
    flush();
    if (!pointers.size) {
      const rotate = !touch && (e.button === 2 || e.ctrlKey);
      kind = rotate ? 'rotate' : 'pan';
      drag = false;
      if (!touch && e.button === 0) canvas.focus({preventScroll:true});
    } else {
      drag = true;
      lastTouchTap = null;
    }
    pointers.set(e.pointerId,{point:position(e),touch});
    try { canvas.setPointerCapture(e.pointerId); } catch (_) { /* detached or synthetic event */ }
    rebase();
    if (pointers.size === 1 && kind === 'pan') record(points()[0],now());
  }
  function pointerMove(e) {
    const p = pointers.get(e.pointerId);
    if (!p) return;
    const at = position(e);
    if (p.point[0] !== at[0] || p.point[1] !== at[1]) {
      p.point = at;
      if (pointers.size === 1 && kind === 'pan') record(at,now());
    }
  }
  function pointerFinish(e) {
    const pointer = pointers.get(e.pointerId);
    if (!pointer) return;
    const time = now(), release = e.type === 'pointerup';
    if (release) {
      pointerMove(e);
      flush();
    }
    pointers.delete(e.pointerId);
    captured(e.pointerId);
    if (pointers.size) {
      rebase();
      kind = 'pan';
      record(points()[0],time);
      return;
    }
    if (release && drag && kind === 'pan' && samples.length > 1 && time - samples.at(-1).time < 135) {
      const a = samples[0], b = samples.at(-1), dt = b.time-a.time;
      if (dt > 0) {
        const [dx,dy] = difference(b.p,a.p);
        const norm = Math.max(1,distance([dx/dt,dy/dt])/2.2);
        const [vx,vy] = [dx/(dt*norm),dy/(dt*norm)];
        if (distance([vx,vy]) > .09) coast = {vx,vy,since:time,p:pointer.point};
      }
    }
    if (release && !drag && kind === 'pan' && e.button === 0) {
      const p = pointer.point, r = rect();
      if (p[0] >= 0 && p[1] >= 0 && p[0] < r.width && p[1] < r.height) {
        if (pointer.touch && lastTouchTap && time-lastTouchTap.time < 320 && distance(difference(p,lastTouchTap.p)) < 24) {
          adjustZoom(p,1); lastTouchTap = null;
        } else {
          lastTouchTap = pointer.touch ? {p,time} : null;
          click(...p,e);
        }
      }
    }
    rebase();
    kind = null;
    drag = false;
    if (!coast) end();
  }
  on('pointerdown',pointerDown);
  on('pointermove',pointerMove);
  for (const event of ['pointerup','pointercancel','lostpointercapture']) on(event,pointerFinish);
  on('contextmenu', e=>e.preventDefault());
  on('wheel',e=>{
    e.preventDefault();
    if (pointers.size || !e.deltaY) return;
    interrupt(); coast = null;
    const p = position(e), d = wheelZoom(e.deltaY,e.deltaMode,rect().height);
    wheel = {p,delta:clamp((wheel?.delta ?? 0)+d,-1.75,1.75)};
    wheelEnd = now()+100;
  },{passive:false});
  on('dblclick',e=>{
    if (e.button !== 0 || e.ctrlKey) return;
    e.preventDefault();
    interrupt(); coast = null;
    adjustZoom(position(e),e.shiftKey ? -1 : 1);
    end();
  });
  on('keydown',e=>{
    const arrows = {ArrowLeft:[-60,0],ArrowRight:[60,0],ArrowUp:[0,-60],ArrowDown:[0,60]};
    const delta = arrows[e.key];
    if (e.altKey || e.metaKey || e.ctrlKey || (!delta && !['+','=','-'].includes(e.key))) return;
    e.preventDefault();
    interrupt(); coast = null;
    const p = pivot();
    if (delta && e.shiftKey) {
      const v = read();
      apply({bearing:v.bearing+delta[0]*.1,pitch:v.pitch-delta[1]*.1});
    } else if (delta) {
      apply({},p,[p[0]-delta[0],p[1]-delta[1]]);
    } else adjustZoom(p,e.key === '-' ? -1 : 1);
    end();
  });
  owner.addEventListener('blur',()=>{reset();end();},opts);
  return {
    tick(time) {
      flush();
      if (wheel) {
        const {p,delta} = wheel;
        wheel = null;
        adjustZoom(p,delta);
      }
      if (wheelEnd && time >= wheelEnd) { wheelEnd=0; end(); }
      if (coast) {
        const dt = clamp(time-coast.since,0,32);
        const step = inertiaStep(coast.vx,coast.vy,dt);
        const [x,y] = coast.p;
        if (dt) apply({},coast.p,[x+step.dx,y+step.dy]);
        coast = {vx:step.vx,vy:step.vy,since:time,p:coast.p};
        if (distance([coast.vx,coast.vy]) < .015) { coast=null; end(); }
      }
    },
    reset,
    dispose() {
      listeners.abort(); reset();
      canvas.style.touchAction = previousTouchAction;
      if (previousTabIndex === null) canvas.removeAttribute('tabindex');
    },
  };
}
