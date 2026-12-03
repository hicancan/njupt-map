export const START_VIEW = Object.freeze({target: [-40, -545, 8], az: 0,
  elev: Math.atan2(105,160), radius: Math.hypot(160,105)});
export const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
export const wrap = angle => Math.atan2(Math.sin(angle), Math.cos(angle));

export function pan(view, dx, dy, height) {
  const scale = 2 * view.radius * Math.tan(25 * Math.PI / 180) / Math.max(height, 1);
  const x = dx * scale, y = dy * scale / Math.max(.36, Math.sin(view.elev));
  const a = view.az;
  view.target[0] -= Math.cos(a) * x + Math.sin(a) * y;
  view.target[1] += Math.cos(a) * y - Math.sin(a) * x;
}
const zoom = (view, factor) => { view.radius = clamp(view.radius * factor, 17, 2000); };
const pitch = (view, by) => { view.elev = clamp(view.elev + by, .20, 1.53); };

export function gesture(view, from, to, height, orbit = false) {
  if (from.length !== to.length || !from.length) return;
  const [[x0, y0], [x1, y1]] = [from, to].map(points => points[0]);
  if (from.length === 1) {
    if (orbit) {
      view.az = wrap(view.az - (x1 - x0) * .006);
      pitch(view, (y1 - y0) * .005);
    } else {
      pan(view, x1 - x0, y1 - y0, height);
    }
    return;
  }
  const [dx0, dy0] = [from[1][0] - x0, from[1][1] - y0];
  const [dx1, dy1] = [to[1][0] - x1, to[1][1] - y1];
  const [span0, span1] = [Math.hypot(dx0, dy0), Math.hypot(dx1, dy1)];
  if (span0 >= 12 && span1 >= 12) {
    zoom(view, span0 / span1);
    view.az = wrap(view.az - wrap(Math.atan2(dy1, dx1) - Math.atan2(dy0, dx0)));
  }
  // Common vertical motion changes pitch, not the ground position.
  const midY = (y1 + to[1][1] - y0 - from[1][1]) / 2;
  pitch(view, midY * .004);
}

export function bindControls(canvas, view, {interrupt, pick, home}) {
  const fingers = new Map();
  let previous = [], singleTap, orbit = false;
  const positions = () => [...fingers.values()].slice(0, 2);
  function flush() {
    const next = positions();
    if (next.some((p, i) => p !== previous[i])) {
      gesture(view, previous, next, canvas.clientHeight, orbit);
    }
    previous = next;
  }
  const moved = e => {
    if (!fingers.has(e.pointerId)) return;
    const p = [e.clientX, e.clientY];
    fingers.set(e.pointerId, p);
    if (singleTap && Math.hypot(p[0] - singleTap[0], p[1] - singleTap[1]) > 7) singleTap = null;
    if (e.pointerType !== 'touch') orbit = e.shiftKey || e.buttons === 2;
  };
  canvas.addEventListener('contextmenu', e => e.preventDefault());
  canvas.addEventListener('pointerdown', e => {
    if (e.button !== 0 && e.button !== 2) return;
    interrupt();
    flush();
    canvas.setPointerCapture(e.pointerId);
    const p = [e.clientX, e.clientY];
    if (!fingers.size) singleTap = e.button === 0 ? p : null;
    else singleTap = null;
    fingers.set(e.pointerId, p);
    orbit = e.pointerType !== 'touch' && (e.shiftKey || e.button === 2);
    previous = positions();
  });
  canvas.addEventListener('pointermove', moved);
  function lift(e) {
    if (!fingers.has(e.pointerId)) return;
    if (e.type === 'pointerup') moved(e);
    flush();
    if (e.type === 'pointerup' && fingers.size === 1 && singleTap) {
      const rect = canvas.getBoundingClientRect();
      pick((e.clientX - rect.left) / rect.width, (e.clientY - rect.top) / rect.height);
    }
    fingers.delete(e.pointerId);
    previous = positions();
    singleTap = null;
  }
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) canvas.addEventListener(type, lift);
  canvas.addEventListener('wheel', e => {
    e.preventDefault();
    interrupt();
    zoom(view, Math.exp(clamp(e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? 100 : 1) * .0014, -1, 1)));
  }, {passive: false});
  canvas.addEventListener('keydown', e => {
    const directions = {ArrowLeft: [-30, 0], ArrowRight: [30, 0], ArrowUp: [0, -30], ArrowDown: [0, 30]};
    if (!directions[e.key] && !['+', '=', '-', 'Home'].includes(e.key)) return;
    e.preventDefault();
    interrupt();
    if (directions[e.key]) pan(view, ...directions[e.key], canvas.clientHeight);
    else if (e.key === 'Home') home();
    else zoom(view, e.key === '-' ? 1.13 : .885);
  });
  window.addEventListener('blur', () => {
    fingers.clear();
    previous = [];
    singleTap = null;
  });
  return flush;
}

export function flight(from, to, t) {
  if (t <= 0) return {...from,target:[...from.target]};
  if (t >= 1) return {...to,target:[...to.target]};
  const ease = t * t * (3 - 2 * t);
  const mix = (x, y) => x + (y - x) * ease;
  return {target: from.target.map((v, i) => mix(v, to.target[i])),
    radius: Math.exp(mix(Math.log(from.radius), Math.log(to.radius))),
    elev: mix(from.elev, to.elev), az: wrap(from.az + wrap(to.az - from.az) * ease)};
}
