// Camera-to-world quaternion, local -Z forward and +Y up, matching the renderer.
export function projection(camera, width, height) {
  const {position: [ex, ey, ez], quaternion: q, fov_v_deg} = camera;
  const size = Math.hypot(...q), [x,y,z,w] = q.map(v => v / size);
  const right = [1-2*(y*y+z*z), 2*(x*y+z*w), 2*(x*z-y*w)];
  const up = [2*(x*y-z*w), 1-2*(x*x+z*z), 2*(y*z+x*w)];
  const back = [2*(x*z+y*w), 2*(y*z-x*w), 1-2*(x*x+y*y)];
  const scale = height / (2 * Math.tan(fov_v_deg * Math.PI / 360));
  const xScale = scale * (camera.width && camera.height ? width*camera.height/(height*camera.width) : 1);
  const [ox,oy] = camera.center_offset ?? [0,0];
  return ([px,py,pz]) => {
    const a = px-ex, b = py-ey, c = pz-ez;
    const depth = -(a*back[0]+b*back[1]+c*back[2]);
    if (!(depth >= .5 && depth <= 6000)) return null;
    return [width*(1+ox)/2 + (a*right[0]+b*right[1]+c*right[2])*xScale/depth,
      height*(1+oy)/2 - (a*up[0]+b*up[1]+c*up[2])*scale/depth, depth];
  };
}

export const normalize = value => String(value ?? '').normalize('NFKC').toLowerCase()
  .replace(/[\s·.／/－—:：_-]+/g, '');

export function makeSearch({buildings, rooms}) {
  const indexed = [
    ...buildings.map(b => ({
      ...b, type: 'building', title: b.name || b.id.split('/').slice(1).join(' / '),
      keys: [b.name, b.id, ...b.aliases],
    })),
    ...rooms.map(r => {
      const b = buildings[r.building], title = `${b.name || b.id.split('/').at(-1)} · ${r.name}`;
      return {...r, title, type: 'room', keys: [r.name, r.id, r.titleText, title,
        ...b.aliases.map(a => a + r.name)]};
    }),
  ].map(row => ({...row, keys: row.keys.map(normalize).filter(Boolean)}));
  return (value, limit = 7) => {
    const q = normalize(value);
    if (!q) return [];
    return indexed.flatMap(row => {
      const n = Math.min(...row.keys.map(k => k === q ? 0 : k.startsWith(q) ? 1 : k.includes(q) ? 2 : 100));
      return n < 100 ? [{n, row}] : [];
    }).sort((a,b) => a.n-b.n || (a.row.type === 'room') - (b.row.type === 'room')
      || a.row.title.length - b.row.title.length || a.row.id.localeCompare(b.row.id, 'zh-CN'))
      .slice(0,limit).map(v => v.row);
  };
}

const collision = (a,b) => a.x0 < b.x1 && a.x1 > b.x0 && a.y0 < b.y1 && a.y1 > b.y0;
export function placeLabels(labels, project, size, blocked, measure, selected) {
  const [w,h] = size, mobile = w < 590, midX = w / 2, midY = h / 2;
  const candidates = [];
  for (const label of labels) {
    if (label.id === selected || !label.name || !label.anchor) continue;
    const p = project(label.anchor);
    if (!p) continue;
    const [x,y,depth] = p, publicPlace = label.rank >= 3;
    const limit = label.kind === 'place' ? (publicPlace ? 475 : 264) : (label.rank >= 3 ? 1100 : 620);
    if (depth > limit || x < 5 || x > w - 5 || y < 22 || y > h - 2) continue;
    const width = measure(label), pad = mobile ? 5 : 7;
    const box = {x0: x-width/2-pad, x1: x+width/2+pad, y0: y-23-pad/2, y1: y+pad/2};
    if (box.x0 < 0 || box.x1 > w || blocked.some(r => collision(r,box))) continue;
    const centre = Math.abs((x - midX) / w) + Math.abs((y - midY) / h);
    const priority = label.rank * 70 + (label.kind === 'building' ? 105 : 0) - depth * .15 - centre * 34;
    candidates.push({label, x: Math.round(x - width/2), y: Math.round(y - 21), box, priority});
  }
  candidates.sort((a,b) => b.priority-a.priority || a.label.id.localeCompare(b.label.id));
  const used = [], accepted = [];
  let places = 0;
  for (const c of candidates) {
    if (c.label.kind === 'place' && places >= (mobile ? 8 : 20)) continue;
    if (used.some(b => collision(c.box,b))) continue;
    used.push(c.box);
    accepted.push(c);
    if (c.label.kind === 'place') places++;
    if (accepted.length >= (mobile ? 17 : 44)) break;
  }
  return accepted;
}

export function intervals(samples) {
  if (!samples.length) return null;
  const sorted = [...samples].sort((a,b) => a-b);
  const mean = samples.reduce((n, x) => n+x, 0) / samples.length;
  return {fps: 1000 / mean, mean_frame_ms: mean, p95_frame_ms: sorted[Math.ceil(.95*sorted.length)-1],
    sample_frames: sorted.length};
}
