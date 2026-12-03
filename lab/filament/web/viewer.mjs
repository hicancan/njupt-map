import {lighting,skyKtx} from './lighting.mjs';
import {decode,batch,orbit,solar,visible,fromCamera} from './pack.mjs';
const params=new URLSearchParams(location.search), cv=document.querySelector('canvas'), label=document.querySelector('output');
let F=window.Filament; const manifestURL=new URL('./data/manifest.json',location.href);
const ready=()=>new Promise(ok=>F.init([],ok)), progress={sections:[],errors:[],first_frame_ms:null};
window.twin={progress};
const fail=e=>{progress.errors.push(String(e.stack||e));label.textContent=String(e.message||e);console.error(e)};
const kinds=['plain','tile','brick','stone','paving','asphalt','grass','glass','metal','water','foliage','bark'];
const linear=c=>{let v=parseInt(c,16)/255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4};
const rgb=s=>[s.slice(1,3),s.slice(3,5),s.slice(5,7)].map(linear);
const wait=()=>new Promise(r=>requestAnimationFrame(r));
async function init(){
    const [_,r,mfx]=await Promise.all([ready(),fetch(manifestURL),fetch('./vendor/surface-web.filamat')]);
     F=window.Filament; if(!r.ok||!mfx.ok)throw Error('Manifest or material unavailable');
    const m=await r.json();if(m.format!=='njupt-twin/1'||m.pack!=='twin.pack')throw Error('Unknown pack');
    const materialBytes=new Uint8Array(await mfx.arrayBuffer());
    let draws=0;
    for(const method of ['drawArrays','drawElements','drawArraysInstanced','drawElementsInstanced']){
        const o=WebGL2RenderingContext.prototype[method];
        WebGL2RenderingContext.prototype[method]=function(...a){++draws;return o.apply(this,a)};
    }
    const e=F.Engine.create(cv), scene=e.createScene(), renderer=e.createRenderer(), swap=e.createSwapChain(), view=e.createView();
    const gl=cv.getContext('webgl2'),info=gl.getExtension('WEBGL_debug_renderer_info');
    progress.adapter=info?gl.getParameter(info.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER);
    progress.browser_version=navigator.appVersion;
    const em=F.EntityManager.get(),cam=e.createCamera(em.create());view.setScene(scene);view.setCamera(cam);
    const mat=e.createMaterial(materialBytes),cache=new Map(),roomSet=new Set((params.get('rooms')||'').split(',').filter(Boolean).map(Number));
    const sun=solar(params.get('time')||'2026-06-21T10:00:00+08:00'),night=sun[2]<-.035;
    const rig=lighting(sun), light=em.create(), sd=sun[2]<=0?[.35,-.25,.90]:sun;
    F.LightManager.Builder(F.LightManager$Type.DIRECTIONAL).direction(sd.map(x=>-x)).color(sun[2]<=0?[.46,.57,.86]:rig.sunTint)
        .intensity(sun[2]<=0?14:rig.lux).castShadows(true).shadowOptions({mapSize:2048,shadowCascades:4,cascadeSplitPositions:[.07,.22,.53],shadowFar:820,normalBias:.35,constantBias:.008,stable:true}).build(e,light);
    scene.addEntity(light);const env=e.createTextureFromKtx1(skyKtx(rig),{srgb:false}),sh=new Float32Array(27);
    sh.set(night?[.46,.53,.70]:[.65,.72,.81]);
    const ibl=F.IndirectLight.Builder().reflections(env).irradianceSh(3,sh).intensity(rig.ambient).build(e);scene.setIndirectLight(ibl);
    scene.setSkybox(F.Skybox.Builder().environment(env).build(e));
    view.setFogOptions({enabled:true,distance:105,heightFalloff:0,density:.00105,maximumOpacity:.87,cutOffDistance:3500,color:rig.horizon});
    view.setAmbientOcclusionOptions({enabled:true,radius:2.6,intensity:1.35,resolution:.5});view.setBloomOptions({enabled:true,strength:.13});
    view.setAntiAliasing(F.View$AntiAliasing.FXAA);
    const color=F.ColorGrading.Builder().toneMapping(F.ColorGrading$ToneMapping.ACES).build(e);view.setColorGrading(color);
    cam.setExposure(8,64/2**rig.ev,100);
    progress.ev100=rig.ev;progress.detailBuildings=[];progress.hiddenCoarseBatches=0;progress.foliageInstances=0;progress.emittingGlassInstances=0;
    function material(index,on){
        const k=index+':'+on;if(cache.has(k))return cache.get(k);
        const a=m.materials[index],p=a.pattern||{},i=mat.createInstance();
        i.setFloat3Parameter('base',rgb(a.base_color));i.setFloat3Parameter('joint',rgb(p.joint_color||a.base_color));
        i.setFloat2Parameter('cell',p.size_m||[.5,.5]);for(const [name,v] of Object.entries({sunVector:sun,skyZenith:rig.zenith,skyHorizon:rig.horizon,skyLow:rig.low}))i.setFloat3Parameter(name,v);for(const [name,v] of Object.entries({rough:a.roughness,metal:a.metallic,kind:Math.max(0,kinds.indexOf(p.kind)),variation:p.variation??.08,jointWidth:p.joint_m||.005,glow:night&&on&&a.emission==='room'?160:0,phase:0,skyFlux:rig.ambient,sunFlux:rig.lux,glint:rig.glint}))i.setFloatParameter(name,v);
        cache.set(k,i);return i;
    }
    const refs=new Map(),coarse=new Map(),geo=[],state=new Map();let palette=[],assetBytes=0;
    function add(b){
        const A=F.VertexAttribute,T=F.VertexBuffer$AttributeType;
        const vb=F.VertexBuffer.Builder().bufferCount(1).vertexCount(b.vb.length/13)
            .attribute(A.POSITION,0,T.FLOAT3,0,52).attribute(A.TANGENTS,0,T.FLOAT4,12,52)
            .attribute(A.UV0,0,T.FLOAT2,28,52).attribute(A.COLOR,0,T.FLOAT4,36,52).build(e);
        vb.setBufferAt(e,0,new Uint8Array(b.vb.buffer));
        const ix=F.IndexBuffer.Builder().indexCount(b.ix.length).bufferType(F.IndexBuffer$IndexType.UINT).build(e);
        ix.setBuffer(e,new Uint8Array(b.ix.buffer));
        const ent=em.create();
        F.RenderableManager.Builder(1).boundingBox(b.box).geometry(0,F.RenderableManager$PrimitiveType.TRIANGLES,vb,ix)
            .material(0,material(b.mat,b.glow)).castShadows(true).receiveShadows(true).build(e,ent);
        refs.set(ent.getId(),m.buildings[b.building]||null);scene.addEntity(ent);geo.push({ent,vb,ix});
        if(b.coarse){const ar=coarse.get(b.building)||[];ar.push(ent);coarse.set(b.building,ar);}
    }
    async function load(s,isEager=false){
        const key=isEager?'eager':s.id;if(state.has(key))return;state.set(key,'loading');
        const end=s.offset+s.length-1;
        const resp=await fetch(new URL(m.pack,manifestURL),{headers:{Range:'bytes='+s.offset+'-'+end}});
        const cr=resp.headers.get('Content-Range');
        if(resp.status!==206||!cr?.startsWith('bytes '+s.offset+'-'+end+'/'))throw Error('Single range rejected: '+key);
        const buf=await resp.arrayBuffer();if(buf.byteLength!==s.length)throw Error('Short range');
        const section=decode(buf);if(isEager)palette=section.meshes.slice(0,section.meshes.findIndex(x=>!(x.flags&1))<0?section.meshes.length:section.meshes.findIndex(x=>!(x.flags&1)));
        const gs=batch(section,palette,isEager,roomSet),ids=new Set();
        if(!isEager)for(const i of section.instances){
            const mesh=i.mesh<palette.length?palette[i.mesh]:section.meshes[i.mesh-palette.length],p=m.materials[mesh.mat];
            if(i.building!==65535 && !(i.flags&1))ids.add(i.building);
            if(p.id==='foliage')progress.foliageInstances++;
            if(night && roomSet.has(i.room) && p.emission==='room')progress.emittingGlassInstances++;
        }
        if(!isEager && (ids.size!==s.buildings.length||!s.buildings.every(id=>ids.has(id))))throw Error('Detail geometry / manifest building mismatch: '+key);
        for(const g of gs)add(g);
        if(!isEager)for(const id of ids){
            for(const ent of coarse.get(id)||[]){scene.remove(ent);progress.hiddenCoarseBatches++;}
            coarse.delete(id);progress.detailBuildings.push(m.buildings[id]);
        }
        state.set(key,'ready');assetBytes+=buf.byteLength;progress.sections.push({id:key,bytes:buf.byteLength,batches:gs.length});
    }
    let current=orbit(),angle=0,elevation=Math.atan2(105,160),dist=Math.hypot(105,160),target=[-40,-545,8],fixed=null;
    if(params.has('camera')){const rr=await fetch(params.get('camera'));fixed=await rr.json();current=fromCamera(fixed);}
    const resize=()=>{cv.width=Math.max(1,Math.round(fixed?.width||Number(params.get('width'))||cv.clientWidth*devicePixelRatio));cv.height=Math.max(1,Math.round(fixed?.height||Number(params.get('height'))||cv.clientHeight*devicePixelRatio));view.setViewport([0,0,cv.width,cv.height]);};
    resize();window.addEventListener('resize',resize);
    function updateCamera(){current={...orbit(),eye:[target[0]+dist*Math.sin(angle)*Math.cos(elevation),target[1]-dist*Math.cos(angle)*Math.cos(elevation),target[2]+dist*Math.sin(elevation)],at:target};}
    let drag=null, touchPair=null;const touches=new Map();let suppressPick=false;
    function touchInfo(){const [a,b]=Array.from(touches.values());return {x:(a.x+b.x)/2,y:(a.y+b.y)/2,len:Math.max(1,Math.hypot(a.x-b.x,a.y-b.y))};}
    function panBy(dx,dy){target[0]+=dist*.001*(-dx*Math.cos(angle)+dy*Math.sin(angle));target[1]+=dist*.001*(-dx*Math.sin(angle)-dy*Math.cos(angle));}
    cv.onpointerdown=ev=>{if(ev.pointerType==='touch'){
        touches.set(ev.pointerId,{x:ev.clientX,y:ev.clientY});if(touches.size===2){touchPair=touchInfo();suppressPick=true;drag=null;cv.setPointerCapture(ev.pointerId);return;}}
        drag={x:ev.clientX,y:ev.clientY,ox:ev.clientX,oy:ev.clientY,pan:ev.button===2||ev.shiftKey};cv.setPointerCapture(ev.pointerId)};
    cv.oncontextmenu=e=>e.preventDefault();
    cv.onpointermove=ev=>{if(touches.has(ev.pointerId)){touches.set(ev.pointerId,{x:ev.clientX,y:ev.clientY});if(touches.size===2&&touchPair){
        const now=touchInfo();panBy(now.x-touchPair.x,now.y-touchPair.y);dist=Math.max(3,Math.min(2300,dist*touchPair.len/now.len));touchPair=now;updateCamera();return;}}
        if(!drag)return;const dx=ev.clientX-drag.x,dy=ev.clientY-drag.y;drag.x=ev.clientX;drag.y=ev.clientY;
        if(drag.pan){panBy(dx,dy);}
        else{angle-=.006*dx;elevation=Math.max(.08,Math.min(1.54,elevation+.006*dy));}updateCamera();};
    cv.onwheel=ev=>{ev.preventDefault();dist=Math.min(2300,Math.max(3,dist*Math.exp(ev.deltaY*.001)));updateCamera()};cv.addEventListener('wheel',()=>{},{passive:false});
    cv.onpointercancel=ev=>{touches.delete(ev.pointerId);touchPair=null;drag=null;suppressPick=touches.size>0;};
    cv.onpointerup=ev=>{touches.delete(ev.pointerId);touchPair=null;if(!suppressPick&&drag&&Math.hypot(ev.clientX-drag.ox,ev.clientY-drag.oy)<4){const r=cv.getBoundingClientRect();view.pick(Math.floor((ev.clientX-r.left)*cv.width/r.width),Math.floor((r.bottom-ev.clientY)*cv.height/r.height),result=>{window.twin.lastPick=refs.get(result.renderable.getId())||null;label.textContent=window.twin.lastPick||'地面';})}drag=null;if(!touches.size)suppressPick=false};
    function draw(now){
        cam.setProjectionFov(current.fovy,cv.width/cv.height,.2,4000,F.Camera$Fov.VERTICAL);cam.lookAt(current.eye,current.at,current.up);
        for(const [key,i] of cache){if(m.materials[Number(key.split(':')[0])].pattern?.kind==='water')i.setFloatParameter('phase',now/1000);}
        const submitted=renderer.beginFrame(swap);if(submitted){renderer.renderView(view);renderer.endFrame();}e.execute();return submitted;
    }
    await load(m.eager,true);await wait();draw(0);await wait();
    progress.first_frame_ms=performance.now();progress.first_frame_data_bytes=assetBytes;
    const entries=performance.getEntriesByType('resource');progress.first_frame_download_bytes=entries.reduce((sum,z)=>sum+(z.encodedBodySize||0),0);
    label.textContent='拖动旋转 · 右键平移 · 滚轮缩放 · 点选建筑';
    let run=null,snap=0;window.twin.startBenchmark=()=>{if(run)return;run={start:performance.now(),prev:0,frames:[],draws:[]};window.twin.benchmark=null;};
    if(params.has('bench'))window.twin.startBenchmark();
    async function loop(now){
        try{
            if(run)current=orbit((now-run.start)/1000);
            const before=draws;const submitted=draw(now);
            if(run&&submitted){if(run.prev){run.frames.push(now-run.prev);run.draws.push(draws-before);}run.prev=now;
                if(now-run.start>=30000){const sorted=run.frames.slice().sort((a,b)=>a-b),avg=a=>a.reduce((s,x)=>s+x,0)/a.length;
                    window.twin.benchmark={renderer:'filament',backend:'webgl2',width:cv.width,height:cv.height,time:params.get('time')||'2026-06-21T10:00:00+08:00',duration_ms:now-run.start,frame_count:sorted.length,mean_frame_ms:avg(sorted),p95_frame_ms:sorted[Math.ceil(sorted.length*.95)-1],mean_draw_calls:avg(run.draws),...progress};run=null;}}
            if(++snap%8===1)for(const s of m.chunks)if(!state.has(s.id)&&visible(s.bounds,current,cv.width/cv.height))load(s).catch(fail);
            requestAnimationFrame(loop);
        }catch(e){fail(e)}
    }
    requestAnimationFrame(loop);
}
init().catch(fail);
