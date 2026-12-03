#include <algorithm>
#include <optional>
#define NOMINMAX
#include "pack.hpp"
#include "lighting.hpp"
#include <filament/Texture.h>
#include <backend/PixelBufferDescriptor.h>
#include <filament/Engine.h>
#include <filament/Renderer.h>
#include <filament/SwapChain.h>
#include <filament/View.h>
#include <filament/Viewport.h>
#include <filament/Scene.h>
#include <filament/Camera.h>
#include <filament/Material.h>
#include <filament/MaterialInstance.h>
#include <filament/VertexBuffer.h>
#include <filament/IndexBuffer.h>
#include <filament/RenderableManager.h>
#include <filament/LightManager.h>
#include <filament/Skybox.h>
#include <filament/IndirectLight.h>
#include <filament/ColorGrading.h>
#include <filament/ToneMapper.h>
#include <utils/EntityManager.h>
#define STB_IMAGE_WRITE_IMPLEMENTATION
#include <stb_image_write.h>
#include <chrono>
#include <cstdio>
#include <iostream>
#include <regex>
#include <thread>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <windowsx.h>
#endif
namespace f=filament; namespace b=filament::backend;namespace fm=filament::math;
using namespace campus;using Clock=std::chrono::steady_clock;using Entity=utils::Entity;
using Path=std::filesystem::path;
static double ms(Clock::time_point a){return std::chrono::duration<double,std::milli>(Clock::now()-a).count();}
static fm::float3 v3(V3 x){return {x[0],x[1],x[2]};}
static fm::float3 color(const std::string& h){fm::float3 x;for(int i=0;i<3;i++){float v=std::stoi(h.substr(1+i*2,2),nullptr,16)/255.f;x[i]=v<=.04045f?v/12.92f:std::pow((v+.055f)/1.055f,2.4f);}return x;}
static V3 sunlight(const std::string& iso){
    std::smatch s;std::regex re(R"((\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(Z|([+\-])(\d\d):(\d\d)))");
    if(!std::regex_match(iso,s,re))throw std::runtime_error("Use ISO time with UTC offset");
    auto val=[&](int i){return std::stoi(s[i]);};using namespace std::chrono;
    year_month_day dt{year{val(1)},month{unsigned(val(2))},day{unsigned(val(3))}};
    if(!dt.ok()||val(4)>23||val(5)>59||val(6)>59)throw std::runtime_error("Invalid date");
    int offset=s[7]=="Z"?0:(s[8]=="-"?-1:1)*(val(9)*60+val(10));
    double n=duration<double,std::ratio<86400>>(sys_days{dt}.time_since_epoch()+hours(val(4))+minutes(val(5)-offset)+seconds(val(6))).count()+2440587.5-2451545;
    const double r=.017453292519943295, L=(280.46+.9856474*n)*r,g=(357.528+.9856003*n)*r,
    l=L+r*(1.915*sin(g)+.020*sin(2*g)),e=(23.439-.0000004*n)*r,dec=asin(sin(e)*sin(l)),h=(280.46061837+360.98564736629*n+118.93)*r-atan2(cos(e)*sin(l),cos(l)),p=32.11*r;
    return {float(-cos(dec)*sin(h)),float(sin(dec)*cos(p)-cos(dec)*cos(h)*sin(p)),float(sin(dec)*sin(p)+cos(dec)*cos(h)*cos(p))};
}
template<class T> b::BufferDescriptor transfer(std::vector<T>& v){auto holder=new std::vector<T>(std::move(v));return {holder->data(),holder->size()*sizeof(T),[](void*,size_t,void* h){delete static_cast<std::vector<T>*>(h);},holder};}
struct App{
    f::Engine* eng=nullptr;f::Scene* scene;f::Renderer* renderer;f::View* view;f::Camera* camera;f::SwapChain* swap;
    Entity cameraEntity{},lightEntity{}; f::IndirectLight* ibl=nullptr; f::Skybox* sky=nullptr; f::ColorGrading* grade=nullptr;
    struct Geom{Entity ent; f::VertexBuffer* vb;f::IndexBuffer* ix;};std::vector<Geom> geometries;
    Lighting rig; f::Texture* env=nullptr;
    size_t detailInstances=0,treeCrowns=0,enabledRoomWindows=0,hiddenCoarse=0,totalTriangles=0,hiddenTriangles=0;
    std::map<int,size_t> coarseTri;std::set<int> detailed;
    f::Material* surface;std::vector<f::MaterialInstance*> water;std::map<std::pair<int,bool>,f::MaterialInstance*> mats;
    Json manifest;std::ifstream pack;std::set<int> lit;std::vector<Mesh> palette;std::set<std::string> loaded;
    std::map<int,std::vector<Entity>> coarse; std::map<int,std::string> picks;int active=0;uint64_t bytes=0;bool night=false;
    App(const Path& data,const Path& mat,const Camera& c,const std::string& time,std::set<int> lights,void* window,f::Engine::Backend backend,const std::string& control):manifest(json(data/"manifest.json")),pack(data/"twin.pack",std::ios::binary),lit(std::move(lights)),rig(sunlight(time)){
        if(manifest.at("format")!="njupt-twin/1"||manifest.at("pack")!="twin.pack"||!pack)throw std::runtime_error("Unknown twin");
        eng=f::Engine::create(backend);if(!eng)throw std::runtime_error("GPU backend unavailable");
        scene=eng->createScene();view=eng->createView();renderer=eng->createRenderer();cameraEntity=utils::EntityManager::get().create();camera=eng->createCamera(cameraEntity);
        swap=window?eng->createSwapChain(window,f::SwapChain::CONFIG_READABLE):eng->createSwapChain(c.width,c.height,f::SwapChain::CONFIG_READABLE);
        view->setScene(scene);view->setCamera(camera);view->setAntiAliasing(f::View::AntiAliasing::FXAA);
        view->setShadowingEnabled(control!="shadow-off");
        auto ao=view->getAmbientOcclusionOptions();ao.enabled=control!="ssao-off";ao.radius=2.6f;ao.intensity=1.35f;ao.quality=f::QualityLevel::MEDIUM;ao.resolution=.5f;view->setAmbientOcclusionOptions(ao);
        auto bl=view->getBloomOptions();bl.enabled=control!="bloom-off";bl.strength=.13f;view->setBloomOptions(bl);
        f::ACESToneMapper tm;grade=f::ColorGrading::Builder().toneMapper(&tm).build(*eng);view->setColorGrading(grade);
        const V3 sc=rig.sun;night=sc[2]<-.035f;auto dir=sc[2]<=0?unit(V3{.35f,-.25f,.90f}):sc;
        f::LightManager::ShadowOptions sh{};sh.mapSize=2048;sh.shadowCascades=4;
        sh.cascadeSplitPositions[0]=.07f;sh.cascadeSplitPositions[1]=.22f;sh.cascadeSplitPositions[2]=.53f;
        sh.shadowFar=820;sh.normalBias=.35f;sh.constantBias=.008f;sh.stable=true;
        auto light=lightEntity=utils::EntityManager::get().create();
        f::LightManager::Builder(f::LightManager::Type::DIRECTIONAL).direction(-v3(dir))
            .color(sc[2]<=0?fm::float3{.46f,.57f,.86f}:v3(rig.sunTint))
            .intensity(sc[2]<=0?14.f:rig.lux).castShadows(true).shadowOptions(sh).build(*eng,light);
        scene->addEntity(light);
        constexpr int size=64, levels=7;using Tex=f::Texture;
        env=Tex::Builder().width(size).height(size).levels(levels).sampler(Tex::Sampler::SAMPLER_CUBEMAP)
            .format(Tex::InternalFormat::RGBA8).build(*eng);
        for(int l=0;l<levels;l++){
            const int w=size>>l;auto* data=new Bytes(w*w*6*4);size_t i=0;
            for(int face=0;face<6;face++)for(int y=0;y<w;y++)for(int x=0;x<w;x++){
                V3 ray=cubeRay(face,2.f*(x+.5f)/w-1,2.f*(y+.5f)/w-1);
                for(auto k:rig.skyAt(ray,float(l)/(levels-1)))(*data)[i++]=uint8_t(std::round(255*std::clamp(k,0.f,1.f)));
                (*data)[i++]=255;
            }
            env->setImage(*eng,l,0,0,0,w,w,6,{data->data(),data->size(),b::PixelDataFormat::RGBA,b::PixelDataType::UBYTE,
                uint8_t(1),0,0,0,[](void*,size_t,void* p){delete static_cast<Bytes*>(p);},data});
        }
        fm::float3 coeff[9]{};coeff[0]=night?fm::float3{.46,.53,.70}:fm::float3{.65,.72,.81};
        ibl=f::IndirectLight::Builder().irradiance(3,coeff).reflections(env).intensity(rig.ambient).build(*eng);scene->setIndirectLight(ibl);
        sky=f::Skybox::Builder().environment(env).build(*eng);scene->setSkybox(sky);
        auto fog=view->getFogOptions();fog.enabled=true;fog.distance=105;fog.heightFalloff=0;fog.density=.00105f;
        fog.maximumOpacity=.87f;fog.cutOffDistance=3500;fog.color=v3(rig.horizon);view->setFogOptions(fog);
        camera->setExposure(8.f,64.f/std::exp2(rig.ev),100.f);auto bin=read(mat);
        surface=f::Material::Builder().package(bin.data(),bin.size()).build(*eng);load(manifest.at("eager"),true);
    }
    ~App(){
        if(!eng)return;
        auto& em=utils::EntityManager::get();
        eng->destroy(view);eng->destroy(scene);
        for(auto g:geometries){eng->destroy(g.ent);em.destroy(g.ent);eng->destroy(g.vb);eng->destroy(g.ix);}
        for(auto const& [k,i]:mats)eng->destroy(i);
        eng->destroy(surface);eng->destroy(ibl);eng->destroy(sky);eng->destroy(env);eng->destroy(grade);
        eng->destroy(lightEntity);em.destroy(lightEntity);eng->destroyCameraComponent(cameraEntity);em.destroy(cameraEntity);
        eng->destroy(renderer);eng->destroy(swap);eng->flushAndWait();f::Engine::destroy(&eng);
    }
    f::MaterialInstance* material(int id,bool lit){
        auto key=std::make_pair(id,lit);if(mats.contains(key))return mats.at(key);
        auto& a=manifest.at("materials").at(id);auto p=a.value("pattern",Json::object());auto i=surface->createInstance();
        static std::vector<std::string> ks={"plain","tile","brick","stone","paving","asphalt","grass","glass","metal","water","foliage","bark"};
        auto kind=p.value("kind",std::string("plain"));auto k=std::find(ks.begin(),ks.end(),kind);if(k==ks.end())throw std::runtime_error("Unknown pattern");
        auto cell=p.value("size_m",std::array<float,2>{.5,.5});auto base=a.at("base_color").get<std::string>();
        i->setParameter("base",color(base));i->setParameter("joint",color(p.value("joint_color",base)));i->setParameter("cell",fm::float2{cell[0],cell[1]});
        i->setParameter("jointWidth",p.value("joint_m",.005f));i->setParameter("variation",p.value("variation",.08f));i->setParameter("rough",a.at("roughness").get<float>());i->setParameter("metal",a.at("metallic").get<float>());i->setParameter("kind",float(k-ks.begin()));i->setParameter("glow",night&&lit&&a.contains("emission")&&a.at("emission")=="room"?160.f:0.f);
        i->setParameter("sunVector",v3(rig.sun));i->setParameter("skyZenith",v3(rig.zenith));i->setParameter("skyHorizon",v3(rig.horizon));i->setParameter("skyLow",v3(rig.low));i->setParameter("skyFlux",rig.skyFlux);i->setParameter("sunFlux",rig.sunFlux);i->setParameter("glint",rig.glint);i->setParameter("phase",0.f);if(kind=="water")water.push_back(i);return mats[key]=i;
    }
    void load(const Json& sec,bool eager){
        auto raw=range(pack,sec);bytes+=raw.size();auto section=parse(raw);if(eager)for(auto& m:section.meshes){if(!(m.flags&1))break;palette.push_back(m);}
        std::set<int> installed;
        if(!eager)for(auto const& it:section.instances){
            const auto& mesh=it.mesh<palette.size()?palette.at(it.mesh):section.meshes.at(it.mesh-palette.size());
            const auto& mat=manifest.at("materials").at(mesh.material);
            if(mat.at("id")=="foliage")treeCrowns++;
            if(it.bldg!=65535 && !(it.flags&1))installed.insert(it.bldg);
            if(night&&it.room!=65535&&lit.contains(it.room)&&mat.contains("emission")&&mat.at("emission")=="room")enabledRoomWindows++;
        }
        if(!eager && installed!=sec.at("buildings").get<std::set<int>>())throw std::runtime_error("Detail geometry and manifest building IDs disagree");
        if(!eager)detailInstances+=section.instances.size();
        for(auto&& [key,g]:batch(section,palette,eager,lit)){
            if(g.ix.empty())continue;auto ntri=g.ix.size()/3;totalTriangles+=ntri;
            if(std::get<1>(key))coarseTri[std::get<0>(key)]+=ntri;
            using Vb=f::VertexBuffer;using A=f::VertexAttribute;using Ty=Vb::AttributeType;
            auto vb=Vb::Builder().bufferCount(1).vertexCount(uint32_t(g.verts.size())).attribute(A::POSITION,0,Ty::FLOAT3,0,52).attribute(A::TANGENTS,0,Ty::FLOAT4,12,52).attribute(A::UV0,0,Ty::FLOAT2,28,52).attribute(A::COLOR,0,Ty::FLOAT4,36,52).build(*eng);
            auto ix=f::IndexBuffer::Builder().indexCount(uint32_t(g.ix.size())).bufferType(f::IndexBuffer::IndexType::UINT).build(*eng);
            vb->setBufferAt(*eng,0,transfer(g.verts));ix->setBuffer(*eng,transfer(g.ix));
            auto [bid,isc,mid,on]=key;auto h=mul(sub(g.hi,g.lo),.5f);for(auto& x:h)x=std::max(.01f,x);auto ent=utils::EntityManager::get().create();
            f::RenderableManager::Builder(1).boundingBox({v3(mul(add(g.lo,g.hi),.5)),v3(h)}).geometry(0,f::RenderableManager::PrimitiveType::TRIANGLES,vb,ix).material(0,material(mid,on)).castShadows(true).receiveShadows(true).build(*eng,ent);
            geometries.push_back({ent,vb,ix});scene->addEntity(ent);active++;if(isc)coarse[bid].push_back(ent);if(bid!=65535)picks[ent.getId()]=manifest.at("buildings").at(bid).get<std::string>();
        }
        // Add every material batch first; only then retire this building's eager meshes.
        if(!eager)for(int bid:installed)if(detailed.insert(bid).second){
            for(auto ent:coarse[bid]){scene->remove(ent);active--;hiddenCoarse++;}
            hiddenTriangles+=coarseTri[bid];coarse.erase(bid);
        }
    }
    Json audit()const{return {{"loaded_chunk_ids",loaded},{"building_ids_with_detail",detailed},{"hidden_coarse_batches",hiddenCoarse},
        {"active_scene_triangles",totalTriangles-hiddenTriangles},{"streamed_instances",detailInstances},{"foliage_instances",treeCrowns},
        {"selected_room_ids",lit.size()},{"emitting_glass_instances",enabledRoomWindows},{"pack_bytes_read",bytes},
        {"solar_vector",rig.sun},{"solar_ev100",rig.ev},{"sun_lux",rig.lux},{"sky_lux",rig.ambient}};}
    void stream(const Camera& c){for(auto const& ch:manifest.at("chunks")){auto id=ch.at("id").get<std::string>();if(!loaded.contains(id)&&visible(ch.at("bounds"),c)){load(ch,false);loaded.insert(id);}}}
    bool draw(const Camera& c,float phase,Bytes* pixels=nullptr){
        view->setViewport({0,0,uint32_t(c.width),uint32_t(c.height)});camera->setProjection(c.fov,double(c.width)/c.height,.2,4000,f::Camera::Fov::VERTICAL);camera->lookAt(v3(c.eye),v3(c.at),v3(c.up));
        for(auto i:water)i->setParameter("phase",phase);
        if(!renderer->beginFrame(swap))return false;renderer->render(view);
        if(pixels){pixels->resize(size_t(c.width)*c.height*4);renderer->readPixels(0,0,c.width,c.height,{pixels->data(),pixels->size(),b::PixelDataFormat::RGBA,b::PixelDataType::UBYTE,uint8_t(1)});}
        renderer->endFrame();return true;
    }
};
#ifdef _WIN32
struct Controls {
    bool close=false,drag=false,pan=false,moved=false;int x=0,y=0,ox=0,oy=0,w=960,h=540;std::optional<std::pair<int,int>> pick;
    float a=0,el=std::atan2(105.f,160.f),d=std::hypot(105.f,160.f);V3 target={-40,-545,8};
    Camera get() const{return {add(target,{d*std::sin(a)*std::cos(el),-d*std::cos(a)*std::cos(el),d*std::sin(el)}),target,{0,0,1},50,w,h};}
} ctrl;
LRESULT CALLBACK windowProc(HWND wnd,UINT msg,WPARAM a,LPARAM b){
    int x=GET_X_LPARAM(b),y=GET_Y_LPARAM(b);
    switch(msg){
        case WM_CLOSE:ctrl.close=true;return 0;
        case WM_SIZE:ctrl.w=std::max(1,int(LOWORD(b)));ctrl.h=std::max(1,int(HIWORD(b)));return 0;
        case WM_LBUTTONDOWN:case WM_RBUTTONDOWN:ctrl.drag=true;ctrl.pan=msg==WM_RBUTTONDOWN||(a&MK_SHIFT);ctrl.moved=false;ctrl.x=ctrl.ox=x;ctrl.y=ctrl.oy=y;SetCapture(wnd);return 0;
        case WM_MOUSEMOVE:if(ctrl.drag){int dx=x-ctrl.x,dy=y-ctrl.y;ctrl.x=x;ctrl.y=y;if(std::abs(x-ctrl.ox)+std::abs(y-ctrl.oy)>4)ctrl.moved=true;
            if(ctrl.pan){ctrl.target[0]+=ctrl.d*.001f*(-dx*std::cos(ctrl.a)+dy*std::sin(ctrl.a));ctrl.target[1]+=ctrl.d*.001f*(-dx*std::sin(ctrl.a)-dy*std::cos(ctrl.a));}
            else{ctrl.a-=dx*.006f;ctrl.el=std::clamp(ctrl.el+dy*.006f,.08f,1.54f);}}return 0;
        case WM_LBUTTONUP:case WM_RBUTTONUP:if(ctrl.drag&&!ctrl.moved&&msg==WM_LBUTTONUP)ctrl.pick={{x,ctrl.h-y-1}};ctrl.drag=false;ReleaseCapture();return 0;
        case WM_MOUSEWHEEL:ctrl.d=std::clamp(ctrl.d*std::exp(-float(GET_WHEEL_DELTA_WPARAM(a))*.001f),3.f,2300.f);return 0;
    }return DefWindowProcW(wnd,msg,a,b);
}
#endif
int main(int argc,char**argv){try{
    using namespace std::string_literals; std::map<std::string,std::string> args;
    std::string mode=argc>1?argv[1]:"";if(mode!="render"&&mode!="benchmark"&&mode!="view")throw std::runtime_error("Use render, benchmark or view; --data DIR --material PATH [--camera JSON --time ISO --rooms JSON --out FILE]");
    for(int i=2;i<argc;i+=2){if(i+1>=argc)throw std::runtime_error("Option needs value");args[argv[i]]=argv[i+1];}
    auto initial=Clock::now();Camera c=args.contains("--camera")?camera(json(args.at("--camera"))):orbit(0);std::set<int> rooms;if(args.contains("--rooms"))for(int x:json(args.at("--rooms")))rooms.insert(x);
    auto time=args.contains("--time")?args.at("--time"):"2026-06-21T10:00:00+08:00";void* handle=nullptr;
#ifdef _WIN32
    if(mode=="view"){WNDCLASSW wc{};wc.lpfnWndProc=windowProc;wc.hInstance=GetModuleHandleW(nullptr);wc.lpszClassName=L"CampusWindow";RegisterClassW(&wc);RECT r={0,0,c.width,c.height};AdjustWindowRect(&r,WS_OVERLAPPEDWINDOW,FALSE);handle=CreateWindowW(wc.lpszClassName,L"Xianlin campus",WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,r.right-r.left,r.bottom-r.top,nullptr,nullptr,wc.hInstance,nullptr);ShowWindow((HWND)handle,SW_SHOW);if(!handle)throw std::runtime_error("Window unavailable");}
#else
    if(mode=="view")throw std::runtime_error("Native interactive view requires Windows; use web viewer on Linux");
#endif
    auto backend=args["--backend"]=="gl"?f::Engine::Backend::OPENGL:f::Engine::Backend::VULKAN;
    App app(args.contains("--data")?args.at("--data"):"build/twin",args.contains("--material")?args.at("--material"):"surface-native.filamat",c,time,rooms,handle,backend,args["--control"]);
    auto frame=[&](const Camera& cc,float s,Bytes* p=nullptr){while(!app.draw(cc,s,p))std::this_thread::sleep_for(std::chrono::milliseconds(1));app.eng->flushAndWait();};
    frame(c,0);auto ff=ms(initial);auto eager=app.bytes;app.stream(c);
    if(mode=="render"){
        float phase=args.contains("--phase")?std::stof(args.at("--phase")):0.f;Bytes pixels;frame(c,phase);frame(c,phase,&pixels);// Readback rows from the Vulkan headless swap chain match the top-left camera raster.
        stbi_flip_vertically_on_write(0);
        if(args.contains("--stats")){std::ofstream a(args["--stats"]);a<<app.audit().dump(2)<<"\n";}
        if(!stbi_write_png(args.at("--out").c_str(),c.width,c.height,4,pixels.data(),c.width*4))throw std::runtime_error("Cannot save PNG");
    }else if(mode=="benchmark"){
        using Counter=uint64_t(*)();Counter counter=nullptr;
#ifdef _WIN32
        if(auto module=GetModuleHandleW(L"campus-draw-count.dll"))counter=reinterpret_cast<Counter>(GetProcAddress(module,"campusDrawCount"));
#endif
        const uint64_t drawStart=counter?counter():0;
        std::vector<double> dt;double renderables=0;auto start=Clock::now(),prev=start;
        do{Camera cc=orbit(ms(start)/1000);app.stream(cc);frame(cc,float(ms(start)/1000));auto now=Clock::now();dt.push_back(std::chrono::duration<double,std::milli>(now-prev).count());prev=now;renderables+=app.active;}while(ms(start)<30000);
        double total=0;for(auto x:dt)total+=x;std::sort(dt.begin(),dt.end());Json j={{"renderer","filament"},{"backend",args["--backend"]=="gl"?"opengl":"vulkan"},{"time",time},{"width",960},{"height",540},{"duration_ms",total},{"frame_count",dt.size()},{"first_frame_ms",ff},{"first_frame_data_bytes",eager},{"total_pack_bytes",app.bytes},{"mean_frame_ms",total/dt.size()},{"p95_frame_ms",dt[size_t(std::ceil(dt.size()*.95))-1]},{"mean_draw_calls",nullptr},{"mean_scene_batches",renderables/dt.size()},{"frame_completion","flushAndWait: completed GPU work; no frame pipelining"}};
        j["detail"]=app.audit();if(counter&&counter()>drawStart){j["mean_draw_calls"]=double(counter()-drawStart)/dt.size();j["draw_counter"]="Vulkan loader layer: vkCmdDraw* commands, including shadow and post passes";}
        std::ofstream out(args.at("--out"));out<<j.dump(2)<<"\n";if(!out)throw std::runtime_error("Cannot write benchmark");}
#ifdef _WIN32
    else{MSG msg{};auto t=Clock::now();while(!ctrl.close){while(PeekMessageW(&msg,nullptr,0,0,PM_REMOVE)){TranslateMessage(&msg);DispatchMessageW(&msg);}c=ctrl.get();app.stream(c);if(ctrl.pick){auto [x,y]=*ctrl.pick;ctrl.pick.reset();app.view->pick(x,y,[&](const f::View::PickingQueryResult& r){auto it=app.picks.find(r.renderable.getId());if(it!=app.picks.end()){const auto &id=it->second;int n=MultiByteToWideChar(CP_UTF8,0,id.data(),int(id.size()),nullptr,0);std::wstring w(n,0);MultiByteToWideChar(CP_UTF8,0,id.data(),int(id.size()),w.data(),n);SetWindowTextW((HWND)handle,w.c_str());std::cout<<id<<std::endl;}});}if(!app.draw(c,float(ms(t)/1000)))std::this_thread::sleep_for(std::chrono::milliseconds(1));}app.eng->flushAndWait();}
#endif
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
