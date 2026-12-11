// One actual key-driven walk. No player repositioning or modifications to the product assets.
// Only the stationary halfway view may turn briefly to witness a naturally emitted native particle.
import{createRequire}from'node:module';import{resolve,join}from'node:path';import{mkdir,writeFile}from'node:fs/promises';import{pathToFileURL}from'node:url';import{execFileSync}from'node:child_process';import assert from'node:assert/strict';
const e=process.env,app=resolve(e.WORLD_TEST_APP),out=resolve(e.WORLD_EVIDENCE_DIR),stage=resolve(e.WORLD_STAGE);
const {chromium}=createRequire(join(app,'package.json'))('playwright-core'),{serveWorld}=await import(pathToFileURL(join(app,'scripts/smoke/world-origin.mjs')).href);await mkdir(out,{recursive:true});const srv=await serveWorld(stage,join(app,'edgeone.json'));let b,livePage;
const r={release:await(await fetch(srv.origin+'/world/release.json')).json(),steps:[],frames:[],audioContexts:[],errors:[],source:'Native trusted keyboard, fresh isolated memory world; normal native game AudioContext output bus (private virtual OS speaker optional). Halfway only camera direction is observed/adjusted; never move feet.'},save=()=>writeFile(join(out,'admin.json'),JSON.stringify(r,null,2)+'\n');

 const parse=(ss,tag)=>[...ss.matchAll(new RegExp('\\['+tag+'\\] (\\{[^\\r\\n]*\\})','g'))].flatMap(x=>{try{return[JSON.parse(x[1])]}catch{return[]}});
try{
 b=await chromium.launch({executablePath:resolve(e.WORLD_CHROMIUM),ignoreDefaultArgs:['--mute-audio'],args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});r.browser=b.version();const bcdp=await b.newBrowserCDPSession();r.gpu=(await bcdp.send('SystemInfo.getInfo')).gpu.auxAttributes.glRenderer;await bcdp.detach();
 const ctx=await b.newContext({viewport:{width:800,height:480},locale:'zh-CN'});await ctx.addInitScript({path:new URL('./output_mix.js',import.meta.url).pathname});const p=livePage=await ctx.newPage(),cd=await ctx.newCDPSession(p);p.on('pageerror',x=>r.errors.push(String(x)));p.setDefaultTimeout(15000);
 await cd.send('WebAudio.enable').catch(()=>{});for(const event of ['WebAudio.contextCreated','WebAudio.contextChanged'])cd.on(event,x=>{r.audioContexts.push({event,at:Date.now(),state:x.context?.contextState,sampleRate:x.context?.sampleRate});});
 const get=()=>p.evaluate(()=>window.output||'');const rows=async()=>parse(await get(),'life-review');const latest=async()=>(await rows()).at(-1);
 const shot=async(name)=>{const x=await cd.send('Page.captureScreenshot',{format:'jpeg',quality:90,fromSurface:true,captureBeyondViewport:false});await writeFile(join(out,name+'.jpg'),Buffer.from(x.data,'base64'));};
 const mark=async name=>{const q=await latest();r.steps.push({name,wall:Date.now(),...q});await save();console.log(name,JSON.stringify([q.player,q.player_foot]));return q};
 let pending=[];cd.on('Page.screencastFrame',q=>{cd.send('Page.screencastFrameAck',{sessionId:q.sessionId}).catch(()=>{});const n=String(r.frames.length).padStart(3,'0');if(r.frames.length<180){const file='nature-'+n+'.jpg';r.frames.push({file,stamp:q.metadata.timestamp});pending.push(writeFile(join(out,file),Buffer.from(q.data,'base64')));}});
 r.navigate=Date.now();await p.goto(srv.origin+'/world/?activity',{waitUntil:'domcontentloaded'});await p.waitForFunction(()=>window.drawn&&/\[life-review\]/.test(window.output),null,{timeout:100000});const canvas=p.locator('#canvas');await canvas.focus();await p.keyboard.press('Shift',{delay:100});for(const end=Date.now()+20000;;){const q=await latest();if(q?.player_foot==='campus:asphalt'&&q.player.y===-16.5)break;if(Date.now()>end)throw Error('spawn did not settle on released asphalt');await p.waitForTimeout(240);}await mark('South Gate actual spawn');await shot('gate');
 const axis=async(dim,goal,tol)=>{let stall=0;
 for(let n=0;n<24;n++){await p.waitForTimeout(400);const a=await latest(),v=goal-a.player[dim];if(Math.abs(v)<=tol)return;
  assert.ok(Math.abs(a.yaw)<.03,'unregistered camera heading while moving: '+a.yaw);const sign=v>0;const key=dim==='x'?(sign?'KeyD':'KeyA'):(sign?'KeyW':'KeyS');
  const ms=Math.max(Math.abs(v)<.65?80:130,Math.min(6900,Math.abs(v)*(Math.abs(v)>6?178:138)));
  await p.keyboard.down(key);try{await p.waitForTimeout(ms);}finally{await p.keyboard.up(key);}
  await p.waitForTimeout(850);let q=await latest();if(Math.abs(q.player[dim]-a.player[dim])<.07)stall++;else stall=0;if(stall>3)throw Error('no reliable native progress on '+dim);
  const bad=(await rows()).filter(w=>w.clock>=a.clock&&w.clock<=q.clock&&w.player_foot&&!['campus:asphalt','campus:path','campus:paving'].includes(w.player_foot));if(bad.length)throw Error('decline unsupported foot surface: '+JSON.stringify(bad[0]));
 }throw Error('could not safely settle axis '+dim+' at '+goal)};
 await axis('z',-783.35,.53);await mark('turn west on public asphalt');await axis('x',-9,3.05);await mark('stop on Xuedian Road');
 await cd.send('Page.startScreencast',{format:'jpeg',quality:86,maxWidth:800,maxHeight:480,everyNthFrame:2});
 const captures=new Set();for(const until=Date.now()+56000;Date.now()<until;){const log=await get();for(const ev of parse(log,'route-frame'))if(!captures.has(ev.kind)){captures.add(ev.kind);r['witness_'+ev.kind]={wall:Date.now(),...ev};await shot(ev.kind+'-actual');}const re=parse(log,'route-resume');if(re.length){r.resume=re.at(-1);break;}await p.waitForTimeout(120);}
 await cd.send('Page.stopScreencast');await Promise.all(pending);if(e.PULSE_SERVER)r.sinkInputs=execFileSync('pactl',['-s',e.PULSE_SERVER,'list','short','sink-inputs'],{encoding:'utf8'}).trim();
 if(!r.resume)throw Error('camera phase did not return to original heading; do not continue by guessing');
 await axis('x',-55,.48);await mark('west turn for Administration');await axis('z',-809,.47);await mark('public sidewalk outside Administration');await shot('administration-turn');let last=await latest();
 for(let i=0;i<9&&last.player.x> -57.05;i++){
   assert.equal(last.player_foot,'campus:path');assert.ok(Math.abs(last.yaw)<.03);
   await p.keyboard.down('Shift');await p.keyboard.down('KeyA');try{await p.waitForTimeout(150);}finally{await p.keyboard.up('KeyA');await p.keyboard.up('Shift');}
   await p.waitForTimeout(1250);const q=await latest();assert.ok(q.player.x>=-58.1&&q.player.y===-16.5&&q.player_foot==='campus:path','outside verified paving: '+JSON.stringify(q.player));last=q;
 }
 const final=await mark('last physically reached paved sample');assert.equal(final.player_foot,'campus:path');
 r.doorDistance=Math.hypot(final.player.x+66.85228392737918,final.player.z+809.0654923981056);
 await p.waitForTimeout(2700);await shot('administration-approach');r.completed=true;
}catch(err){r.error=String(err);process.exitCode=1;}finally{const p=livePage;try{if(!p)throw Error('no active game output');
 const log=await p.evaluate(()=>window.output||'');r.rows=parse(log,'life-review');r.particles=parse(log,'route-particle');r.sounds=parse(log,'route-sound');r.terrainMs=await p.evaluate(()=>window.drawn);r.native=log.split('\n').filter(l=>/ERROR\[|ModError|Failed to (init|open).*sound|audio.*(fail|disabled)|sound.*(fail|dummy)/i.test(l)).slice(-25);r.transfer=srv.transfers.filter(t=>t.status===200).reduce((s,t)=>s+t.bytes,0);r.finished=Date.now();
 const captured=await p.evaluate(async()=>{let out=[];for(const rc of window.campusMix?.values()||[]){const st=Date.now();if(rc.rec.state==='recording')await new Promise(ok=>{rc.rec.onstop=ok;rc.rec.stop()});const blob=new Blob(rc.chunks,{type:rc.rec.mimeType});const bytes=new Uint8Array(await blob.arrayBuffer());let b='';for(let i=0;i<bytes.length;i+=16384)b+=String.fromCharCode(...bytes.subarray(i,i+16384));out.push({start:rc.start,end:st,sourceNodes:rc.nodes,rate:rc.context.sampleRate,state:rc.context.state,mime:blob.type,data:btoa(b)});}return out});
 r.audioOutputs=[];for(const q of captured){const {data,...meta}=q;const name='actual-game-output-'+r.audioOutputs.length+'.webm';await writeFile(join(out,name),Buffer.from(data,'base64'));r.audioOutputs.push({name,...meta});}
}catch(e){r.outputReadError=String(e);}await save();await b?.close();await srv.close();}
