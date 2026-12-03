const SHIFT = 8 * 3600000;
const hhmm = (h, m) => [h, m].map(v => String(v).padStart(2, '0')).join(':');
export function beijing(instant) {
  const d = new Date(new Date(instant).getTime() + SHIFT);
  const date = d.toISOString().slice(0, 10), hour = d.getUTCHours(), min = d.getUTCMinutes();
  return {date, text: hhmm(hour, min), minute: 60 * hour + min};
}
export function timeOnDate(date, minute) {
  return `${date}T${hhmm(Math.floor(minute / 60), minute % 60)}:00+08:00`;
}
export function isoInBeijing(value) {
  const iso = /T\d\d:\d\d(?::\d\d)?$/.test(value) ? value + '+08:00' : value;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) throw Error('时间参数需要 ISO 日期与时间');
  return date.toISOString();
}
// A stable visual demo, not room occupancy. The renderer controls the fade with
// solar elevation, so moving the time slider never needs a geometry re-upload.
export function simulatedLights(rooms) {
  return Uint32Array.from(rooms.flatMap((room, i) => {
    let hash = 2166136261;
    for (const c of room) hash = Math.imul(hash ^ c.codePointAt(0), 16777619);
    return (hash >>> 0) % 5 < 2 ? [i] : [];
  }));
}
