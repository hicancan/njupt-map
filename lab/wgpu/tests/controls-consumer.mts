import {attach, type EntityId} from '../web/campus-renderer.js';

async function roomHost(canvas: HTMLCanvasElement, excluded: readonly EntityId[]) {
  const r = await attach(canvas,{manifestUrl:'data/manifest.json',packUrl:'data/twin.pack',transparentSky:true});
  r.setHidden(excluded);
  r.setFlatten(.14);
  r.setFade(1);
  r.setAppearance('dark');
  // @ts-expect-error auto/light/dark are the only supported appearances
  r.setAppearance('dusk');
  r.dispose();
}
void roomHost;
