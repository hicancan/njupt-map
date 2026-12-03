// Flat numeric fixture for runtime-only tests without a compiled Wasm viewer.
import {fov,utm50} from '../web/camera.mjs';
const radians=Math.PI/180, step=1e-5;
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
