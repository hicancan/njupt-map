package edu.njupt.twin.filament;

import android.content.res.AssetFileDescriptor;
import android.content.res.AssetManager;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.Surface;
import com.google.android.filament.*;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.*;
import java.nio.*;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

final class CampusScene {
    interface Status {void set(String text);}
    final Engine engine; final Scene scene; final Renderer renderer; final com.google.android.filament.View view;
    final Camera camera; final int camEntity,lightEntity; final Material surface; final ColorGrading grading;
    final Orbit orbit=new Orbit(); final AssetManager assets; final Status status;
    final Handler handler=new Handler(Looper.getMainLooper());
    final ExecutorService io=Executors.newSingleThreadExecutor();
    final JSONObject manifest; final JSONArray chunks,materials,buildings; final boolean[] lights;
    final Map<Integer,MaterialInstance> mats=new HashMap<>(); final ArrayList<MaterialInstance> water=new ArrayList<>();
    final Map<Integer,ArrayList<Integer>> coarse=new HashMap<>(); final Map<Integer,Integer> picks=new HashMap<>();
    final ArrayList<Gpu> all=new ArrayList<>(); final Set<Integer> replaced=new HashSet<>();
    final boolean[] loaded; Packed.Mesh[] palette={}; Daylight sun; Texture env; Skybox sky; IndirectLight ibl;
    SwapChain swap; boolean eagerReady,busy,broken,idleLogged; volatile boolean closed; int totalTriangles,visibleChunks;
    static final String TAG="XianlinFilament";
    static class Gpu {int entity;VertexBuffer vb;IndexBuffer ix;}
    static byte[] bytes(AssetManager assets,String name)throws IOException{
        try(InputStream in=assets.open(name);ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] b=new byte[16384];for(int n;(n=in.read(b))!=-1;)out.write(b,0,n);return out.toByteArray();
        }
    }
    static JSONObject json(AssetManager a,String name)throws Exception{return new JSONObject(new String(bytes(a,name),StandardCharsets.UTF_8));}
    static boolean[] litRooms(JSONArray rooms)throws Exception{
        int n=rooms.length();Integer[] order=new Integer[n];byte[][] scores=new byte[n][];String[] names=new String[n];MessageDigest digest=MessageDigest.getInstance("SHA-256");
        for(int i=0;i<n;i++){order[i]=i;names[i]=rooms.getString(i);scores[i]=digest.digest(names[i].getBytes(StandardCharsets.UTF_8));}
        Arrays.sort(order,(i,j)->{for(int k=0;k<32;k++){int d=(scores[i][k]&255)-(scores[j][k]&255);if(d!=0)return d;}return names[i].compareTo(names[j]);});
        boolean[] on=new boolean[n];for(int k=0;k<n/2;k++)on[order[k]]=true;return on;
    }
    CampusScene(AssetManager a,Status status,String preset,String instant,boolean vulkan)throws Exception{
        this.assets=a;this.status=status;manifest=json(a,"manifest.json");
        Packed.require("njupt-twin/1".equals(manifest.getString("format"))&&"twin.pack".equals(manifest.getString("pack")),"Unknown campus format");
        chunks=manifest.getJSONArray("chunks");materials=manifest.getJSONArray("materials");buildings=manifest.getJSONArray("buildings");
        lights=litRooms(manifest.getJSONArray("rooms"));loaded=new boolean[chunks.length()];
        byte[] raw=bytes(a,"surface.filamat");ByteBuffer payload=Packed.nativeBytes(raw.length);payload.put(raw).flip();
        Filament.init();engine=Engine.create(vulkan?Engine.Backend.VULKAN:Engine.Backend.OPENGL);
        scene=engine.createScene();renderer=engine.createRenderer();view=engine.createView();
        camEntity=EntityManager.get().create();camera=engine.createCamera(camEntity);view.setCamera(camera);view.setScene(scene);
        view.setAntiAliasing(com.google.android.filament.View.AntiAliasing.FXAA);
        com.google.android.filament.View.AmbientOcclusionOptions ao=new com.google.android.filament.View.AmbientOcclusionOptions();
        ao.enabled=true;ao.radius=2.6f;ao.intensity=1.35f;ao.resolution=.5f;view.setAmbientOcclusionOptions(ao);
        com.google.android.filament.View.BloomOptions bloom=new com.google.android.filament.View.BloomOptions();bloom.enabled=true;bloom.strength=.13f;view.setBloomOptions(bloom);
        grading=new ColorGrading.Builder().toneMapper(new ToneMapper.ACES()).build(engine);view.setColorGrading(grading);
        surface=new Material.Builder().payload(payload,raw.length).build(engine);
        for(String required:new String[]{"base","skyFlux","sunFlux","glint","glow"})Packed.require(surface.hasParameter(required),"Incorrect surface.filamat: missing "+required);
        lightEntity=EntityManager.get().create();
        LightManager.ShadowOptions shadows=new LightManager.ShadowOptions();shadows.mapSize=1024;shadows.shadowCascades=4;shadows.setCascadeSplitPositions(.07f,.22f,.53f);
        shadows.shadowFar=820;shadows.normalBias=.35f;shadows.constantBias=.008f;shadows.stable=true;
        new LightManager.Builder(LightManager.Type.DIRECTIONAL).castShadows(true).shadowOptions(shadows).build(engine,lightEntity);
        scene.addEntity(lightEntity);setTime(instant);preset(preset);load(-1,manifest.getJSONObject("eager"));
    }
    void time(int mode)throws Exception{setTime(new String[]{"2026-09-21T12:00:00+08:00","2026-09-21T17:30:00+08:00","2026-09-21T20:00:00+08:00"}[mode]);}
    void setTime(String instant)throws Exception{
        JSONArray loc=manifest.getJSONArray("origin_lonlat");sun=new Daylight(instant,loc.getDouble(0),loc.getDouble(1));
        LightManager lm=engine.getLightManager();int li=lm.getInstance(lightEntity);
        float[] s=sun.sun;boolean down=s[2]<=0;float[] tint=down?Daylight.rgb(.46,.57,.86):sun.tint;
        if(down)lm.setDirection(li,-.35f,.25f,-.90f);else lm.setDirection(li,-s[0],-s[1],-s[2]);
        lm.setColor(li,tint[0],tint[1],tint[2]);lm.setIntensity(li,down?14:sun.lux);
        Texture next=sun.cube(engine);float[] coeff=new float[27];float[] diffuse=sun.night?Daylight.rgb(.46,.53,.70):Daylight.rgb(.65,.72,.81);
        System.arraycopy(diffuse,0,coeff,0,3);IndirectLight light=new IndirectLight.Builder().reflections(next).irradiance(3,coeff).intensity(sun.ambient).build(engine);
        Skybox box=new Skybox.Builder().environment(next).build(engine);
        scene.setSkybox(box);scene.setIndirectLight(light);
        if(sky!=null){engine.destroySkybox(sky);engine.destroyIndirectLight(ibl);engine.destroyTexture(env);}sky=box;ibl=light;env=next;
        camera.setExposure(8f,(float)(64/Math.pow(2,sun.ev)),100f);
        com.google.android.filament.View.FogOptions fog=new com.google.android.filament.View.FogOptions();fog.enabled=true;fog.distance=105;fog.heightFalloff=0;
        fog.density=.00105f;fog.maximumOpacity=.87f;fog.cutOffDistance=3500;fog.color=sun.horizon.clone();view.setFogOptions(fog);
        for(Map.Entry<Integer,MaterialInstance> e:mats.entrySet())sun.uniforms(e.getValue(),(e.getKey()&1)!=0);
    }
    void preset(String name)throws Exception{orbit.set(json(assets,"gate".equals(name)?"gate.json":"teaching.json"));resize(orbit.width,orbit.height);idleLogged=false;}
    void resize(int w,int h){orbit.width=Math.max(1,w);orbit.height=Math.max(1,h);Log.i(TAG,"surface-size "+orbit.width+"x"+orbit.height);view.setViewport(new Viewport(0,0,orbit.width,orbit.height));
        camera.setProjection(orbit.fov,(double)orbit.width/orbit.height,.25,4500,Camera.Fov.VERTICAL);}
    void attach(Surface platform){detach();swap=engine.createSwapChain(platform);}
    void detach(){if(swap!=null){engine.destroySwapChain(swap);engine.flushAndWait();swap=null;}}
    static float linear(int value){float c=value/255f;return c<=.04045f?c/12.92f:(float)Math.pow((c+.055f)/1.055f,2.4);}
    static void color(MaterialInstance mi,String key,String hex){int n=Integer.parseInt(hex.substring(1),16);mi.setParameter(key,linear((n>>16)&255),linear((n>>8)&255),linear(n&255));}
    MaterialInstance material(int mid,boolean on)throws Exception{
        JSONObject a=materials.getJSONObject(mid);on=on&&"room".equals(a.optString("emission"));int key=mid*2+(on?1:0);
        MaterialInstance m=mats.get(key);if(m!=null)return m;JSONObject p=a.optJSONObject("pattern");if(p==null)p=new JSONObject();
        String kind=p.optString("kind","plain"),base=a.getString("base_color");int idx=Arrays.asList("plain","tile","brick","stone","paving","asphalt","grass","glass","metal","water","foliage","bark").indexOf(kind);
        Packed.require(idx>=0,"Unknown material "+kind);m=surface.createInstance();color(m,"base",base);color(m,"joint",p.optString("joint_color",base));
        JSONArray cell=p.optJSONArray("size_m");m.setParameter("cell",cell==null?.5f:(float)cell.getDouble(0),cell==null?.5f:(float)cell.getDouble(1));
        m.setParameter("jointWidth",(float)p.optDouble("joint_m",.005));m.setParameter("variation",(float)p.optDouble("variation",.08));m.setParameter("kind",(float)idx);
        m.setParameter("metal",(float)a.getDouble("metallic"));m.setParameter("rough",(float)a.getDouble("roughness"));m.setParameter("phase",0f);
        sun.uniforms(m,on);if(idx==9)water.add(m);mats.put(key,m);return m;
    }
    ByteBuffer range(int offset,int length)throws Exception{
        try(AssetFileDescriptor fd=assets.openFd("twin.pack");FileInputStream in=fd.createInputStream()){
            Packed.require(offset>=0&&length>0&&offset+(long)length<=fd.getLength(),"NJTS asset range");
            ByteBuffer b=ByteBuffer.allocate(length);long p=fd.getStartOffset()+offset;FileChannel channel=in.getChannel();
            while(b.hasRemaining()){int n=channel.read(b,p);if(n<=0)throw new EOFException("NJTS section");p+=n;}
            b.flip();return b;
        }
    }
    void load(int id,JSONObject spec)throws Exception {
        busy=true;final int off=spec.getInt("offset"),len=spec.getInt("length");final boolean eager=id<0;final Packed.Mesh[] pal=palette;
        io.execute(()->{try{
            Packed local=new Packed(range(off,len));Packed.Mesh[] next=eager?local.palette():pal;
            ArrayList<Packed.Batch> groups=local.expand(next,eager,lights,buildings.length(),materials.length());
            handler.post(()->{if(closed)return;try{
                HashSet<Integer> detail=new HashSet<>();
                for(Packed.Batch b:groups){upload(b);if(!b.coarse&&b.building!=Packed.NONE)detail.add(b.building);}
                if(eager){palette=next;eagerReady=true;Log.i(TAG,"eager-ready groups="+groups.size()+" bytes="+len);}
                else{JSONArray declared=spec.getJSONArray("buildings");for(int j=0;j<declared.length();j++){
                    int bid=declared.getInt(j);if(!detail.contains(bid)||!replaced.add(bid))continue;
                    ArrayList<Integer> old=coarse.get(bid);if(old!=null)for(int e:old)scene.remove(e);
                }loaded[id]=true;visibleChunks++;}
                busy=false;idleLogged=false;
            }catch(Exception ex){fail(ex);}});
        }catch(Exception ex){handler.post(()->{if(!closed)fail(ex);});}});
    }
    void fail(Throwable ex){busy=false;broken=true;Log.e(TAG,"Campus rendering failed",ex);status.set("加载失败："+ex.getMessage());}
    void upload(Packed.Batch b)throws Exception {
        VertexBuffer vb=new VertexBuffer.Builder().bufferCount(1).vertexCount(b.vCount)
          .attribute(VertexBuffer.VertexAttribute.POSITION,0,VertexBuffer.AttributeType.FLOAT3,0,Packed.STRIDE)
          .attribute(VertexBuffer.VertexAttribute.TANGENTS,0,VertexBuffer.AttributeType.FLOAT4,12,Packed.STRIDE)
          .attribute(VertexBuffer.VertexAttribute.UV0,0,VertexBuffer.AttributeType.FLOAT2,28,Packed.STRIDE)
          .attribute(VertexBuffer.VertexAttribute.COLOR,0,VertexBuffer.AttributeType.FLOAT4,36,Packed.STRIDE).build(engine);
        IndexBuffer ib=new IndexBuffer.Builder().indexCount(b.iCount).bufferType(IndexBuffer.Builder.IndexType.UINT).build(engine);
        vb.setBufferAt(engine,0,b.vertices);ib.setBuffer(engine,b.indices);
        int e=EntityManager.get().create();Gpu g=new Gpu();g.entity=e;g.vb=vb;g.ix=ib;all.add(g);
        float[] c=new float[3],half=new float[3];for(int j=0;j<3;j++){c[j]=(b.hi[j]+b.lo[j])/2;half[j]=Math.max(.015f,(b.hi[j]-b.lo[j])/2);}
        new RenderableManager.Builder(1).boundingBox(new Box(c,half)).geometry(0,RenderableManager.PrimitiveType.TRIANGLES,vb,ib)
            .material(0,material(b.mat,b.lit)).castShadows(true).receiveShadows(true).build(engine,e);
        scene.addEntity(e);if(b.building!=Packed.NONE){picks.put(e,b.building);if(b.coarse)coarse.computeIfAbsent(b.building,k->new ArrayList<>()).add(e);}
        totalTriangles+=b.iCount/3;
    }
    void frame(long nanos){
        if(swap==null||broken||closed)return;
        try{
            camera.lookAt(orbit.eye,orbit.target,orbit.up);
            for(MaterialInstance m:water)m.setParameter("phase",(nanos%3600000000000L)*1e-9f);
            if(!renderer.beginFrame(swap,nanos))return;renderer.render(view);renderer.endFrame();
            if(!eagerReady||busy)return;
            for(int i=0;i<loaded.length;i++)if(!loaded[i]){JSONObject spec=chunks.getJSONObject(i);if(orbit.visible(spec.getJSONArray("bounds"))){load(i,spec);return;}}
            if(!idleLogged){idleLogged=true;String message="可见街区 "+visibleChunks+" · 精细建筑 "+replaced.size();status.set(message);Log.i(TAG,"scene-ready chunks="+visibleChunks+" replaced="+replaced.size()+" triangles_submitted="+totalTriangles+" renderables="+all.size());}
        }catch(Exception ex){fail(ex);}
    }
    void pick(int x,int y){if(swap==null||closed)return;view.pick(x,orbit.height-1-y,handler,result->{if(closed)return;Integer bid=picks.get(result.renderable);if(bid!=null)status.set(buildings.optString(bid));});}
    void close(){
        closed=true;io.shutdownNow();detach();engine.destroyView(view);engine.destroyScene(scene);
        for(Gpu g:all){engine.destroyEntity(g.entity);EntityManager.get().destroy(g.entity);engine.destroyVertexBuffer(g.vb);engine.destroyIndexBuffer(g.ix);}
        for(MaterialInstance m:mats.values())engine.destroyMaterialInstance(m);engine.destroyMaterial(surface);
        engine.destroyEntity(lightEntity);EntityManager.get().destroy(lightEntity);
        engine.destroyCameraComponent(camEntity);EntityManager.get().destroy(camEntity);engine.destroySkybox(sky);engine.destroyIndirectLight(ibl);engine.destroyTexture(env);
        engine.destroyColorGrading(grading);engine.destroyRenderer(renderer);engine.flushAndWait();engine.destroy();
    }
}
