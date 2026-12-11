// Actual native game + keys/relative mouse. Only Lua observer is read-only; no self-teleport, camera commands, or entity injection.
import {createRequire}from'node:module';import{resolve,join}from'node:path';import{mkdir,writeFile}from'node:fs/promises';import{pathToFileURL}from'node:url';import assert from'node:assert/strict';
const E=process.env,app=resolve(E.WORLD_TEST_APP),dir=resolve(E.WORLD_STAGE),out=resolve(E.WORLD_EVIDENCE_DIR);
const {serveWorld}=await import(pathToFileURL(join(app,'scripts/smoke/world-origin.mjs')).href);
const {chromium}=createRequire(join(app,'package.json'))('playwright-core');await mkdir(out,{recursive:true});
const s=await serveWorld(dir,join(app,'edgeone.json'));let b;const r={steps:[],errors:[],capture:[],source:'unmodified native engine, separate read-only observer; fresh memory volume'};
const save=()=>writeFile(join(out,'walk.json'),JSON.stringify(r,null,2)+'\n');
try{b=await chromium.launch({executablePath:resolve(E.WORLD_CHROMIUM),args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});r.browser=b.version();const sys=await b.newBrowserCDPSession();r.gpu=(await sys.send('SystemInfo.getInfo')).gpu.auxAttributes.glRenderer;await sys.detach();
 const c=await b.newContext({viewport:{width:800,height:480},locale:'zh-CN'}),p=await c.newPage(),cd=await c.newCDPSession(p);p.on('pageerror',e=>r.errors.push(String(e)));await p.goto(s.origin+'/world/'+(E.WORLD_STILLS==='1'?'?stills':''),{waitUntil:'domcontentloaded'});
 const rows=async()=>p.evaluate(()=>[...(window.output||'').matchAll(/\[life-review\] (\{[^\r\n]*\})/g)].flatMap(m=>{try{return[JSON.parse(m[1])]}catch{return[]}}));
 const latest=async()=>{const a=await rows();return a.at(-1)};const mark=async(label)=>{const a=await latest();r.steps.push({label,...a});await save();console.log(label,JSON.stringify([a?.player,a?.people?.length,a?.player_foot]));return a};
 const cap=async(label)=>{const frame=await cd.send('Page.captureScreenshot',{format:'jpeg',quality:89,fromSurface:true,captureBeyondViewport:false});await writeFile(join(out,label+'.jpg'),Buffer.from(frame.data,'base64'));r.capture.push(label);await save()};
 const wait=ms=>p.waitForTimeout(ms);
 const go=async(key,dt)=>{await p.keyboard.down(key);try{await wait(dt)}finally{await p.keyboard.up(key)}await wait(650)};
 const ang=v=>Math.atan2(Math.sin(v),Math.cos(v));
 let cursor={x:400,y:240};const look=async(mx,my=0)=>{cursor.x=Math.max(5,Math.min(795,cursor.x+mx));cursor.y=Math.max(5,Math.min(475,cursor.y+my));await p.mouse.move(cursor.x,cursor.y,{steps:4});await wait(850)};
 const fresh=async start=>{for(let k=0;k<18;k++){const a=await latest();if(a?.clock>start+.2)return a;await wait(180)}return latest()};
 const scene=async()=>{const a=await latest();const pp=a.player;const seen=(Array.isArray(a.people)?a.people:[]).map(o=>{const v=o.pos,dx=v.x-pp.x,dz=v.z-pp.z,dist=Math.hypot(dx,dz);return {...o,distance:dist,heading:Math.atan2(-dx,dz),off:ang(Math.atan2(-dx,dz)-a.yaw)}});return {a,seen:seen.sort((a,b)=>a.distance-b.distance)}};
 const aim=async(type,label)=>{
   // Candidate movement is never scripted by the observer. Frame selection can use an
   // explicitly separate photo-only orientation after native pointer interaction.
   await look(-48,32);await wait(700);await mark('trusted relative mouse');
   for(let k=0;k<11;k++){let q=await scene();if(q.seen.some(o=>o.kind.endsWith(type)))break;await wait(700);}
   const before=await scene(),count=async()=>p.evaluate(t=>(window.output||'').split('[life-camera] '+t).length-1,type);
   const n=await count();await p.keyboard.press('KeyT');await wait(500);await p.keyboard.type('/life'+(type==='cycle'?'cycle':'walker'),{delay:80});await p.keyboard.press('Enter');await wait(750);
   for(let i=0;i<15&&(await count())===n;i++)await wait(250);
   await wait(1800);const after=await scene(),target=after.seen.find(o=>o.kind.endsWith(type));
   const framed=(await count())>n&&target&&Math.abs(target.off)<.36&&Math.abs(after.a.pitch)<.55;
   (r.photoViews??=[]).push({label,usedPhotoOnlyCommand:(await count())>n,target:target||null,from:before.a.player,to:after.a.player});
   await cap(label+(framed?'':'-unconfirmed'));return !!framed};
 try{
 await p.waitForFunction(()=>window.drawn&&/\[life-review\]/.test(window.output),null,{timeout:100000});
 await wait(3000);const first=await mark(E.WORLD_STILLS==='1'?'automatic camera initial witness':'spawn');assert.ok(first.player);await cap(E.WORLD_STILLS==='1'?'retake-start':'at-gate');const player=p.locator('#canvas');await player.focus();
 if(E.WORLD_STILLS==='1'){
   r.photoOnly=true;r.stills=true;
   for(const kind of ['walker','cycle']){await p.waitForFunction(kind=>(window.output||'').includes('[life-still] '+kind),kind,{timeout:70000});await cap('close-'+kind);await mark('photo-only native '+kind);}
 }else{
 const retake=async(command,check)=>{await p.keyboard.press('KeyT');await wait(500);await p.keyboard.type('/'+command,{delay:75});await p.keyboard.press('Enter');await p.waitForFunction(q=>(window.output||'').includes('[life-retake] '+q),command,{timeout:15000});await wait(1500);const a=await latest();assert.ok(check(a),'restored wrong camera');return mark('restored former on-foot witness, not a new route');};
 if(E.WORLD_PHOTO_RETAKE==='1'){
    r.photoOnly=true;await retake('lifepathview',a=>a.player_foot==='campus:path'&&Math.abs(a.player.x-22.73)<.3);
 }else{
 // Real W along Dingxin Avenue, until just south of the alternate service road. The first axial travel stays as authored.
 for(let i=0;i<5;i++){const a=await latest();if(a.player.z>=-790)break;await go('KeyW',1400);}
 const moved=await mark('walk on Dingxin');r.walkMeters=Math.hypot(moved.player.x-first.player.x,moved.player.z-first.player.z);

 if(E.WORLD_STROLL==='1'){
    // The verified public bend: north on Dingxin, then west on service asphalt, then the narrow sidewalk.
    // No yaw/feet injection; recheck native pose after every human key pulse.
    const axis=async(dim,goal,tol)=>{for(let i=0;i<20;i++){await wait(540);const st=await latest(),v=goal-st.player[dim];if(Math.abs(v)<=tol)return;
       assert.ok(Math.abs(st.yaw)<.02,'refuse an unregistered diagonal');
       const key=dim==='x'?(v>0?'KeyD':'KeyA'):(v>0?'KeyW':'KeyS');
       await go(key,Math.max(100,Math.min(1700,Math.abs(v)*(Math.abs(v)>6?185:137))));}
       throw Error('input could not settle on '+dim+' '+goal);};
    await axis('z',-782.45,.85);await mark('road center');await axis('x',22.9,.55);const bend=await mark('public bend before turning south');assert.ok(bend.player_foot?.includes('asphalt'),'not on the registered service road');
    await axis('z',-792.7,1.0);const foot=await mark('on authored pedestrian way 2638');assert.ok(foot.player_foot?.includes('path'),'not on authored walking surface');
 }
 }
 await p.mouse.click(400,240);await wait(650);r.pointer=await p.evaluate(()=>document.pointerLockElement?.id||null);
 r.walkerInFront=await aim('walker','walkway-neighbor');await mark('turn toward a nearby walker');
 if(r.photoOnly){await wait(4200);await cap('walker-after-yield');await mark('before moving photo camera back to road');const rider=(await scene()).seen.filter(o=>o.kind.endsWith('cycle'))[0],east=!rider||rider.pos.x>36;await retake(east?'liferoadview':'lifebendview',a=>a.player_foot==='campus:asphalt'&&Math.abs(a.player.x-(east?49:22.73))<.3);}
 r.cycleInFront=await aim('cycle','passing-bicycle');await mark('turn toward service-road rider');
 await wait(1600);await cap('road-after');}r.rows=await rows();r.nativeErrors=await p.evaluate(()=>(window.output||'').split('\n').filter(x=>/(ERROR\[|ModError|ScriptError|invalid GL|gltf loader|has no texture)/i.test(x)).slice(-30));
 r.cold=s.transfers.filter(t=>t.status===200).reduce((v,t)=>v+t.bytes,0);r.drawnMs=await p.evaluate(()=>window.drawn);r.status='captured; inspect actual images';
 if(!r.photoOnly)assert.ok(r.walkMeters>1);assert.ok(r.rows.some(v=>Array.isArray(v.people)&&v.people.some(o=>o.kind==='campus_life:walker')));assert.ok(r.rows.some(v=>Array.isArray(v.people)&&v.people.some(o=>o.kind==='campus_life:cycle')));
 }catch(e){r.terminal=await p.evaluate(()=>String(window.output||'').slice(-9000));r.failure=String(e);await cap('failure').catch(()=>{});throw e}
}finally{await save();await b?.close();await s.close()}
