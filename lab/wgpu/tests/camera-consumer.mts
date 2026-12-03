import {attach, type Camera, type CameraBounds, type CameraEvents} from '../web/twinview.js';

declare const canvas: HTMLCanvasElement;
const sdk = await attach(canvas,{manifestUrl:'map/manifest.json',packUrl:'map/twin.pack',
  camera:{center:[118.93,32.11],zoom:16.05,bearing:-24,pitch:52},
  cameraLimits:{minZoom:13.5,maxZoom:21,maxPitch:72}});
const start: Camera = sdk.getCamera();
const bounds: CameraBounds = [[118.929,32.109],[118.931,32.111]];
const fit = sdk.cameraForBounds(bounds,{maxZoom:19.1,padding:{top:70,bottom:272,left:28,right:64},
  pitch:44,bearing:start.bearing});
if (fit) sdk.flyTo({center:fit.center,zoom:fit.zoom,bearing:-27,pitch:44,curve:1.3,duration:1050,essential:true});
sdk.easeTo({bearing:0,pitch:52,duration:800});
sdk.jumpTo({center:[118.93,32.11],padding:30});
sdk.steer(12,-3);
const click = (event:CameraEvents['click']) => {
  const {building,room} = sdk.pick(event.point.x,event.point.y);
  if (event.lngLat) sdk.project(event.lngLat);
  return building ?? room;
};
const unplug = sdk.on('click',click);
sdk.on('moveend', event=>sdk.project(event.camera.center));
sdk.off('click',click);
sdk.unproject(50,60,8);
sdk.groundHeight(sdk.getCenter());
sdk.setMinZoom(sdk.getZoom());
sdk.setMaxPitch(sdk.getPitch());
sdk.setMaxZoom(sdk.getMaxZoom());
sdk.setMinPitch(sdk.getMinPitch());
sdk.stop();
sdk.resize();
unplug();
sdk.dispose();
