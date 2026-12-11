// Actual native game + keys/relative mouse. Only Lua observer is read-only; no self-teleport, camera commands, or entity injection.
import {createRequire}from'node:module';import{resolve,join}from'node:path';import{mkdir,writeFile}from'node:fs/promises';import{pathToFileURL}from'node:url';import assert from'node:assert/strict';
const E=process.env,app=resolve(E.WORLD_TEST_APP),dir=resolve(E.WORLD_STAGE),out=resolve(E.WORLD_EVIDENCE_DIR);
const {serveWorld}=await import(pathToFileURL(join(app,'scripts/smoke/world-origin.mjs')).href);
const {chromium}=createRequire(join(app,'package.json'))('playwright-core');await mkdir(out,{recursive:true});
const s=await serveWorld(dir,join(app,'edgeone.json'));let b;const r={steps:[],errors:[],capture:[],source:'unmodified native engine, separate read-only observer; fresh memory volume'};
const save=()=>writeFile(join(out,'walk.json'),JSON.stringify(r,null,2)+'\n');
try{b=await chromium.launch({executablePath:resolve(E.WORLD_CHROMIUM),args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});r.browser=b.version();const sys=await b.newBrowserCDPSession();r.gpu=(await sys.send('SystemInfo.getInfo')).gpu.auxAttributes.glRenderer;await sys.detach();
 const c=await b.newContext({viewport:{width:800,height:480},locale:'zh-CN'}),p=await c.newPage(),cd=await c.newCDPSession(p);p.on('pageerror',e=>r.errors.push(String(e)));await p.goto(s.origin+'/world/',{waitUntil:'domcontentloaded'});
 const rows=async()=>p.evaluate(()=>[...(window.output||'').matchAll(/\[life-review\] (\{[^\r\n]*\})/g)].flatMap(m=>{try{return[JSON.parse(m[1])]}catch{return[]}}));
 const latest=async()=>{const a=await rows();return a.at(-1)};const mark=async(label)=>{const a=await latest();r.steps.push({label,...a});await save();console.log(label,JSON.stringify([a?.player,a?.people?.length]));return a};
 const cap=async(label)=>{const frame=await cd.send('Page.captureScreenshot',{format:'jpeg',quality:89,fromSurface:true,captureBeyondViewport:false});await writeFile(join(out,label+'.jpg'),Buffer.from(frame.data,'base64'));r.capture.push(label);await save()};
 const wait=ms=>p.waitForTimeout(ms);
 const go=async(key,dt)=>{await p.keyboard.down(key);try{await wait(dt)}finally{await p.keyboard.up(key)}await wait(650)};
 const ang=v=>Math.atan2(Math.sin(v),Math.cos(v));
 const look=async(mx,my=0)=>{await cd.send('Input.dispatchMouseEvent',{type:'mouseMoved',x:400,y:240,movementX:Math.round(mx),movementY:Math.round(my),modifiers:0,buttons:0});await wait(850)};
 const fresh=async start=>{for(let k=0;k<18;k++){const a=await latest();if(a?.clock>start+.2)return a;await wait(180)}return latest()};
 const scene=async()=>{const a=await latest();const pp=a.player;const seen=(Array.isArray(a.people)?a.people:[]).map(o=>{const v=o.pos,dx=v.x-pp.x,dz=v.z-pp.z,dist=Math.hypot(dx,dz);return {...o,distance:dist,heading:Math.atan2(-dx,dz),off:ang(Math.atan2(-dx,dz)-a.yaw)}});return {a,seen:seen.sort((a,b)=>a.distance-b.distance)}};
 let calibrated=0;
 const aim=async(type,label)=>{for(let k=0;k<6;k++){const {a,seen}=await scene(),choice=seen.filter(o=>o.kind.endsWith(type)&&o.distance>2)[0];if(!choice)break;
   if(Math.abs(choice.off)<.17){await wait(850);await cap(label);return true}
   const amount=calibrated?Math.max(-230,Math.min(230,choice.off/calibrated)):Math.sign(-choice.off)*65;
   await look(amount);const v=await fresh(a.clock),dy=ang(v.yaw-a.yaw);if(Math.abs(dy)>.02&&Math.abs(dy)<2.9)calibrated=dy/amount;
 }await cap(label+'-unconfirmed');return false};
 try{
 await p.waitForFunction(()=>window.drawn&&/\[life-review\]/.test(window.output),null,{timeout:100000});
 await wait(3000);const first=await mark('spawn');assert.ok(first.player);await cap('at-gate');const player=p.locator('#canvas');await player.focus();
 // Real W along Dingxin Avenue, until just south of the alternate service road. The first axial travel stays as authored.
 for(let i=0;i<5;i++){const a=await latest();if(a.player.z>=-790)break;await go('KeyW',1400);}
 const moved=await mark('walk on Dingxin');r.walkMeters=Math.hypot(moved.player.x-first.player.x,moved.player.z-first.player.z);
 await p.mouse.click(400,240);await wait(650);r.pointer=await p.evaluate(()=>document.pointerLockElement?.id||null);
 r.walkerInFront=await aim('walker','walkway-neighbor');await mark('turn toward a nearby walker');
 r.cycleInFront=await aim('cycle','passing-bicycle');await mark('turn toward service-road rider');
 await wait(1600);await cap('road-after');r.rows=await rows();r.nativeErrors=await p.evaluate(()=>(window.output||'').split('\n').filter(x=>/(ERROR\[|ModError|ScriptError|invalid GL|gltf loader|has no texture)/i.test(x)).slice(-30));
 r.cold=s.transfers.filter(t=>t.status===200).reduce((v,t)=>v+t.bytes,0);r.drawnMs=await p.evaluate(()=>window.drawn);r.status='captured; inspect actual images';
 assert.ok(r.walkMeters>1);assert.ok(r.rows.some(v=>Array.isArray(v.people)&&v.people.some(o=>o.kind==='campus_life:walker')));assert.ok(r.rows.some(v=>Array.isArray(v.people)&&v.people.some(o=>o.kind==='campus_life:cycle')));
 }catch(e){r.terminal=await p.evaluate(()=>String(window.output||'').slice(-9000));r.failure=String(e);await cap('failure').catch(()=>{});throw e}
}finally{await save();await b?.close();await s.close()}
