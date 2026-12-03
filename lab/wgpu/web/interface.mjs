import {beijing, timeOnDate} from './time.mjs';
import {makeSearch, placeLabels} from './map.mjs';

const q = selector => document.querySelector(selector);
const set = (selector, text) => { q(selector).textContent = text; };
const tag = (name, text) => Object.assign(document.createElement(name), {textContent: text});
const mapLabels = q('#map-labels'), marker = q('#selection-marker'), outline = q('#selection-outline');
const field = q('#search-input'), searchList = q('#search-list'), empty = q('#search-empty');
const output = q('#time-value'), time = q('#time'), now = q('#time-now');
const card = q('#entity-card'), clipboard = q('#copy-text'), copy = q('#copy-metrics');
const bounds = ['#brand','#search','#performance','#startup','#navigation','#entity-card','#timeline'];

async function labelsFor(url, scene) {
  const res = await fetch(url);
  if (!res.ok) throw Error(`标注索引 HTTP ${res.status}`);
  const data = await res.json();
  if (data.version !== 2 || data.buildings.length !== scene.buildings.length
      || data.rooms.length !== scene.rooms.length
      || data.buildings.some((b,i) => b.id !== scene.buildings[i])
      || data.rooms.some((r,i) => r.id !== scene.rooms[i])
      || data.origin.some((n,i) => n !== scene.origin[i])) {
    throw Error('标注索引与当前模型不匹配');
  }
  return data;
}

const floorName = f => /^\d+$/.test(f) ? `第 ${f} 层` : f ? `${f} 层` : '楼层未定位';
const metricsText = p => p === null ? '—' : p.toFixed(1);
const healthSource = s => s.backend;

export function mount({state, renderer, labelsUrl, controller}) {
  let data, search, matches = [], active = 0, selected, lastLabels = -1000, lastMetrics = -1000;
  let isoDay = '', lastMinute = -1;
  const buildingById = new Map();
  const labelPool = [], labels = [];
  const measureCtx = document.createElement('canvas').getContext('2d'), measured = new Map();
  const measure = label => {
    const key = label.kind + label.name;
    if (!measured.has(key)) {
      measureCtx.font = `${label.kind === 'place' ? 10 : 11}px system-ui, "Microsoft YaHei", "PingFang SC", sans-serif`;
      measured.set(key, Math.ceil(Math.min(148, measureCtx.measureText(label.name).width + 12)));
    }
    return measured.get(key);
  };
  const shape = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  shape.setAttribute('fill-rule','evenodd');
  const roomShape = shape.cloneNode();
  roomShape.classList.add('room');
  outline.replaceChildren(shape, roomShape);

  set('#backend', healthSource(state));
  q('#backend').title = state.adapter || state.backend;
  q('#home').disabled = now.disabled = time.disabled = copy.disabled = false;
  q('#home').onclick = () => { choose(null, false); controller.home(); };
  q('#close-card').onclick = () => choose(null, false);
  q('#room-state').onchange = e => { if (selected?.type === 'room') controller.roomState(selected.id,e.target.value); };
  now.onclick = () => { controller.setTime(null); syncTime(); };
  time.oninput = () => {
    const d = beijing(controller.time());
    controller.setTime(timeOnDate(d.date, Number(time.value)));
    syncTime();
  };
  function syncTime() {
    const d = beijing(controller.time());
    if (isoDay !== d.date || lastMinute !== d.minute) {
      output.textContent = d.text;
      output.dateTime = timeOnDate(d.date,d.minute);
      output.title = d.date + ' 北京时间';
      time.value = d.minute;
      time.setAttribute('aria-valuetext', d.text + ' 北京时间');
      isoDay = d.date; lastMinute = d.minute;
    }
    const mode = controller.liveTime();
    set('#time-mode', mode ? '跟随现在' : '手动');
    now.setAttribute('aria-pressed', String(mode));
  }
  syncTime();
  q('#performance').title = '最近一段实际浏览器动画帧；切到后台会重新采样。';
  copy.onclick = async () => {
    const metrics = controller.metrics();
    const json = JSON.stringify(metrics, null, 2);
    const report = q('#copy-status');
    clipboard.hidden = true;
    report.hidden = false;
    try {
      if (!navigator.clipboard) throw Error('clipboard unavailable');
      await navigator.clipboard.writeText(json);
      report.textContent = '已复制';
    } catch {
      report.textContent = '请手动复制下方 JSON';
      clipboard.value = json;
      clipboard.hidden = false;
      clipboard.focus();
      clipboard.select();
    }
  };

  function closeResults() {
    searchList.hidden = empty.hidden = true;
    field.setAttribute('aria-expanded', 'false');
    field.removeAttribute('aria-activedescendant');
  }
  function renderResults(reset = true) {
    if (!search || !field.value.trim()) { closeResults(); return; }
    if (reset) {
      matches = search(field.value);
      active = 0;
      searchList.replaceChildren(...matches.map((m, i) => {
        const li = tag('li','');
        li.id = 'search-option-' + i;
        li.setAttribute('role','option');
        li.append(tag('span',m.title), tag('small',m.type === 'room' ? floorName(m.floor) : m.category || '建筑'));
        li.onpointerdown = e => e.preventDefault();
        li.onclick = () => choose(m,true);
        return li;
      }));
    }
    searchList.hidden = !matches.length;
    empty.hidden = !!matches.length;
    field.setAttribute('aria-expanded', String(!!matches.length));
    if (matches.length) {
      [...searchList.children].forEach((li, i) => li.setAttribute('aria-selected', String(i === active)));
      field.setAttribute('aria-activedescendant', searchList.children[active].id);
      if (!reset) searchList.children[active].scrollIntoView({block: 'nearest'});
    } else {
      field.removeAttribute('aria-activedescendant');
      empty.textContent = '没有匹配的楼名或已收录的房号';
    }
  }
  field.oninput = () => renderResults();
  field.onfocus = () => renderResults();
  field.onkeydown = e => {
    if (e.isComposing) return;
    if (e.key === 'Escape') { closeResults(); field.blur(); }
    if (matches.length && ['ArrowDown','ArrowUp'].includes(e.key) && !searchList.hidden) {
      e.preventDefault();
      active = (active + (e.key === 'ArrowDown' ? 1 : -1) + matches.length) % matches.length;
      renderResults(false);
    }
  };
  q('#search-form').onsubmit = e => {
    e.preventDefault();
    if (matches.length && !searchList.hidden) choose(matches[active],true);
  };
  document.addEventListener('pointerdown', e => { if (!q('#search').contains(e.target)) closeResults(); });
  document.addEventListener('keydown', e => {
    if (e.key === '/' && !e.ctrlKey && !e.metaKey && !['INPUT','TEXTAREA'].includes(e.target.tagName) && !field.disabled) {
      e.preventDefault(); field.focus();
    } else if (e.key === 'Escape' && e.target !== field) choose(null,false);
  });

  function building(id) {
    const b = buildingById.get(id);
    return {id, name: id.split('/').slice(1).join(' / '), ...b, type: 'building'};
  }
  function choose(item, fly) {
    selected = item;
    renderer.setHighlight(item?.id ?? null);
    state.selection = item ? {id: item.id, type: item.type, floor: item.floor || null} : null;
    card.hidden = !item;
    q('#room-demo').hidden = item?.type !== 'room';
    if (item?.type === 'room') q('#room-state').value = controller.currentState(item.id);
    if (!item) {
      marker.hidden = true;
      shape.removeAttribute('d');
      roomShape.removeAttribute('d');
      return;
    }
    const b = item.type === 'room' ? data.buildings[item.building] : item;
    set('#entity-kicker', item.type === 'room' ? `${b.name || '建筑'} · ${floorName(item.floor)}` : item.category || '建筑');
    set('#entity-title', item.type === 'room' ? item.name + (item.titleText ? ` · ${item.titleText}` : '') : item.title || item.name || item.id);
    set('#entity-description', item.type === 'room'
      ? item.anchor ? '按地图楼层标记位置；外观预览不含室内网格。' : '只定位到所在楼，缺少可展示的室内位置。'
      : item.levels > 0 ? `地图记录 · 地上 ${item.levels} 层` : '地图记录');
    if (fly && b.anchor) {
      const point = item.type === 'room' && item.anchor ? item.anchor : b.anchor;
      const radius = item.type === 'room' ? Math.max(43,b.radius*.72) : b.radius;
      controller.focus([point[0],point[1]],radius);
      field.value = item.title || item.name;
      closeResults();
      field.blur();
    }
  }

  labelsFor(labelsUrl, renderer.scene).then(index => {
    data = index;
    for (const b of data.buildings) {
      buildingById.set(b.id,b);
      if (b.name) labels.push({...b, kind: 'building'});
    }
    for (const p of data.places) {
      if (p.anchor) labels.push({...p, kind: 'place'});
    }
    search = makeSearch(data);
    field.disabled = false;
    state.labels_loaded = true;
    state.label_counts = {buildings: labels.filter(p => p.kind === 'building').length,
      places: data.places.length, mapped_place_labels: labels.filter(p => p.kind === 'place').length,
      rooms: data.rooms.length};
    if (selected?.type === 'building') choose(building(selected.id), false);
  }).catch(error => {
    state.labels_error = String(error);
    field.placeholder = '未载入标注索引';
    field.title = String(error);
  });

  function path(rings, z, project) {
    return (rings || []).map(ring => {
      const points = ring.map(([x,y]) => project([x,y,z]));
      if (points.some(x => !x)) return '';
      return `M ${points.map(([x,y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' L ')} Z`;
    }).join(' ');
  }
  function projectSelection(project, width, height) {
    if (!selected) return;
    const b = selected.type === 'room' ? data.buildings[selected.building] : selected;
    const anchor = selected.anchor || b.anchor;
    const p = anchor && project(anchor);
    marker.hidden = !p || p[0] < 0 || p[1] < 25 || p[0] > width || p[1] > height;
    shape.setAttribute('d', b.anchor ? path(b.outline, b.anchor[2] - .55, project) : '');
    roomShape.setAttribute('d', selected.type === 'room' && selected.anchor
      ? path(selected.outline, selected.anchor[2], project) : '');
    if (!marker.hidden) {
      marker.textContent = selected.type === 'room' ? `${b.name || '房间'} ${selected.name}` : selected.title || selected.name;
      marker.style.transform = `translate(${Math.round(p[0])}px, ${Math.round(p[1]-25)}px) translateX(-50%)`;
    }
  }
  function overlay(ms) {
    const w = mapLabels.clientWidth, h = mapLabels.clientHeight;
    if (!w || !h) return;
    const project = point => {
      const s = renderer.project(point);
      return s ? [s.x,s.y,s.depthM] : null;
    };
    projectSelection(project,w,h);
    if (ms - lastLabels < 85) return;
    lastLabels = ms;
    const panels = bounds.flatMap(s => {
      const el = q(s);
      if (el.hidden || !el.getClientRects().length) return [];
      const r = el.getBoundingClientRect();
      return [{x0:r.left-4,y0:r.top-4,x1:r.right+4,y1:r.bottom+4}];
    });
    if (!marker.hidden) {
      const r = marker.getBoundingClientRect();
      panels.push({x0:r.left-6,y0:r.top-6,x1:r.right+6,y1:r.bottom+6});
    }
    const activeLabels = placeLabels(labels,project,[w,h],panels,measure,selected?.id);
    for (const [i, l] of activeLabels.entries()) {
      if (!labelPool[i]) {
        labelPool[i] = tag('span',''); labelPool[i].className = 'map-label'; mapLabels.append(labelPool[i]);
      }
      const node = labelPool[i];
      node.hidden = false;
      node.textContent = l.label.name;
      node.dataset.kind = l.label.kind;
      node.style.transform = `translate(${l.x}px,${l.y}px)`;
    }
    for (let i=activeLabels.length; i<labelPool.length; i++) labelPool[i].hidden = true;
    state.visible_labels = activeLabels.length;
  }
  return {
    pick(hit) {
      const r = hit.room ? data?.rooms.find(row => row.id === hit.room) : null;
      choose(r ? {...r,type:'room'} : hit.building ? building(hit.building) : null,false);
    },
    update(ms, view) {
      overlay(ms);
      if (ms-lastMetrics < 450) return;
      lastMetrics = ms;
      syncTime();
      q('#north-arrow').style.transform = `rotate(${-view.bearing}deg)`;
      const m = controller.metrics();
      set('#fps', metricsText(m.fps));
      set('#p95', metricsText(m.p95FrameMs));
      set('#chunk-count', `${m.chunksLoaded} / ${m.chunksTotal} 块`);
    },
  };
}
