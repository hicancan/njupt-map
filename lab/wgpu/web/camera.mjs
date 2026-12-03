// GeoJSON/MapLibre use WGS84 degrees; the NJTS pack is campus-local EPSG:32650 metres.
const radians = Math.PI / 180;
const a = 6378137, f = 1 / 298.257223563, e2 = f * (2 - f), ep2 = e2 / (1 - e2);
const scale = .9996, e4 = e2 * e2, e6 = e4 * e2;
export const fov = 2 * Math.atan(1/3);
export const meanRadius = 6371008.8; // MapLibre altitude reference; zoom uses 512px Mercator tiles.
const MAX_LAT = 85.051129;
const step = 1e-5;

export function utm50(lon, lat) {
  const L = (lon-117) * radians, t = lat * radians;
  const s = Math.sin(t), c = Math.cos(t), n = a / Math.sqrt(1 - e2 * s * s);
  const T = Math.tan(t)**2, C = ep2 * c*c, A = c*L;
  const M = a *((1-e2/4-3*e4/64-5*e6/256)*t
    -(3*e2/8+3*e4/32+45*e6/1024)*Math.sin(2*t)
    +(15*e4/256+45*e6/1024)*Math.sin(4*t)-35*e6/3072*Math.sin(6*t));
  return [500000+scale*n*(A+(1-T+C)*A**3/6+(5-18*T+T*T+72*C-58*ep2)*A**5/120),
    scale*(M+n*Math.tan(t)*(A*A/2+(5-T+9*C+4*C*C)*A**4/24+(61-58*T+T*T+600*C-330*ep2)*A**6/720))];
}
export const bearingWrap = value => value >= -180 && value < 180 ? value : (value%360+540)%360-180;
export function cameraOptions(input) {
  if (!input || !Array.isArray(input.center) || input.center.length !== 2) {
    throw new TypeError('center must be [longitude, latitude]');
  }
  const [lng, lat] = input.center, {zoom, bearing, pitch} = input;
  if (![lng,lat,zoom,bearing,pitch].every(Number.isFinite)) throw new TypeError('camera values must be finite numbers');
  if (Math.abs(lat) > MAX_LAT || zoom < -2 || zoom > 28 || pitch < 0 || pitch > 85) {
    throw new RangeError('camera outside supported Mercator latitude, zoom or pitch');
  }
  return {center: [bearingWrap(lng), lat], zoom, bearing: bearingWrap(bearing), pitch};
}

export function sceneCamera(view, origin, cssW, cssH, pxW = cssW, pxH = cssH) {
  const [lng,lat] = view.center, [x,y] = utm50(lng,lat), [ox,oy] = origin;
  const e = utm50(lng+step,lat), n = utm50(lng,lat+step);
  // Match longitude/latitude Mercator scale at the center, averaging the tiny
  // difference in UTM's ellipsoidal north-vs-east scale. Account for grid north.
  const mLon = Math.hypot(e[0]-x,e[1]-y)/(step*radians);
  const mLat = Math.hypot(n[0]-x,n[1]-y)*Math.cos(lat*radians)/(step*radians);
  const pixelM = Math.sqrt(mLon*mLat)*2*Math.PI/(512*2**view.zoom);
  const az = -view.bearing*radians - Math.atan2(n[0]-x,n[1]-y);
  const pitch = view.pitch*radians;
  const radius = pixelM*cssH/(2*Math.tan(fov/2));
  const sz = Math.sin(az/2), cz = Math.cos(az/2), sx = Math.sin(pitch/2), cx = Math.cos(pitch/2);
  return {position:[x-ox+radius*Math.sin(az)*Math.sin(pitch),
    y-oy-radius*Math.cos(az)*Math.sin(pitch),radius*Math.cos(pitch)],
    quaternion:[cz*sx,sz*sx,sz*cx,cz*cx], fov_v_deg:fov/radians,
    width:pxW,height:pxH};
}

export function geoScenePoint(point, origin) {
  if (!Array.isArray(point) || point.length !== 3 || !point.every(Number.isFinite)
      || Math.abs(point[1]) > MAX_LAT) throw new TypeError('point must be [longitude, latitude, heightM]');
  const [x,y] = utm50(point[0],point[1]);
  return [x-origin[0],y-origin[1],point[2]];
}

// Public camera controls in the demo are independent of the renderer. Approximate
// geographic offsets are suitable for gestures, not for converting the scene.
export function shiftCenter([lon,lat], east, north) {
  return [bearingWrap(lon + east/(meanRadius*Math.cos(lat*radians)*radians)),
    Math.max(-MAX_LAT,Math.min(MAX_LAT,lat+north/(meanRadius*radians)))];
}
