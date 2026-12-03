import {attach, type Camera, type RoomState} from '../web/campus-renderer.js';

async function host(canvas: HTMLCanvasElement, mapCamera: Camera) {
  const renderer = await attach(canvas,{manifestUrl:'./data/manifest.json',packUrl:new URL('./data/twin.pack', location.href)});
  const unsubscribe = renderer.onFrame(s => {
    if (s.fps !== null) canvas.dataset.fps = s.fps.toFixed(1);
  });
  renderer.setCamera(mapCamera);
  renderer.setTime(new Date());
  const rooms = new Map<string, RoomState>([['仙林/教3-601','free']]);
  renderer.setRoomStates(rooms);
  // @ts-expect-error invalid state values must not silently type-check
  renderer.setRoomStates(new Map([['仙林/教3-601','occupied']]));
  const xy = renderer.project([118.93,32.11,10]);
  if (xy) renderer.setHighlight(renderer.pick(xy.x, xy.y).room);
  unsubscribe();
  renderer.dispose();
}
void host;
