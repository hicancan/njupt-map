#pragma once
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <limits>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>
#include <json.hpp>

namespace campus {
using Json=nlohmann::json; using Bytes=std::vector<uint8_t>;
using V3=std::array<float,3>; using Q4=std::array<float,4>;
inline V3 add(V3 a,V3 b){return {a[0]+b[0],a[1]+b[1],a[2]+b[2]};}
inline V3 sub(V3 a,V3 b){return {a[0]-b[0],a[1]-b[1],a[2]-b[2]};}
inline V3 mul(V3 a,float s){return {a[0]*s,a[1]*s,a[2]*s};}
inline float dot(V3 a,V3 b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
inline V3 cross(V3 a,V3 b){return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
inline V3 unit(V3 a){float l=std::sqrt(dot(a,a));if(l<1e-7)throw std::runtime_error("Zero vector");return mul(a,1.f/l);}
inline Q4 normalize(Q4 q){float l=0;for(float a:q)l+=a*a;if(l<1e-10)throw std::runtime_error("Zero quaternion");for(float& a:q)a/=std::sqrt(l);return q;}
inline V3 rotate(Q4 q,V3 p){V3 a={q[0],q[1],q[2]};V3 t=mul(cross(a,p),2);return add(p,add(mul(t,q[3]),cross(a,t)));}
inline Bytes read(const std::filesystem::path& p){std::ifstream f(p,std::ios::binary);if(!f)throw std::runtime_error("Cannot open "+p.string());return {std::istreambuf_iterator<char>(f),{}};}
inline Json json(const std::filesystem::path& p){std::ifstream f(p);if(!f)throw std::runtime_error("Cannot open "+p.string());return Json::parse(f);}
inline Bytes range(std::ifstream& f, const Json& s){
    auto off=s.at("offset").get<int64_t>(),n=s.at("length").get<int64_t>();
    f.seekg(0,std::ios::end);auto max=int64_t(f.tellg());
    if(n<=0||off<0||off>max||n>max-off)throw std::runtime_error("Invalid section range");
    Bytes b(static_cast<size_t>(n)); f.seekg(off);f.read(reinterpret_cast<char*>(b.data()),n);
    if(!f)throw std::runtime_error("Short section");return b;
}
template<class T> T num(const Bytes& b,size_t p){static_assert(std::endian::native==std::endian::little);T a;if(p>b.size()||sizeof(T)>b.size()-p)throw std::runtime_error("Truncated section");memcpy(&a,b.data()+p,sizeof(a));return a;}
struct V {V3 p,n;float ao;std::array<float,2> uv;};
struct Vertex {V3 p;Q4 tangent;std::array<float,2> uv; std::array<float,4> color;};static_assert(sizeof(Vertex)==52);
struct Mesh {std::vector<V> verts;std::vector<uint32_t> ix;uint16_t material,flags;};
// Packed normals may vanish at quantized crown tips. Repair only undefined
// normals in mesh-local coordinates; keep every authored non-zero normal intact.
inline void repairNormals(Mesh& m){
    bool needs=false;for(auto const& v:m.verts)needs|=dot(v.n,v.n)<1e-12f;
    if(!needs)return;std::vector<V3> sum(m.verts.size(),V3{});
    V3 center{};for(auto const& v:m.verts)center=add(center,v.p);center=mul(center,1.f/m.verts.size());
    for(size_t j=0;j+2<m.ix.size();j+=3){auto a=m.ix[j],b=m.ix[j+1],c=m.ix[j+2];
        auto fn=cross(sub(m.verts[b].p,m.verts[a].p),sub(m.verts[c].p,m.verts[a].p));
        for(auto i:{a,b,c})sum[i]=add(sum[i],fn);}
    for(size_t i=0;i<m.verts.size();i++)if(dot(m.verts[i].n,m.verts[i].n)<1e-12f){
        V3 n=sum[i];if(dot(n,n)<1e-12f)n=sub(m.verts[i].p,center);
        m.verts[i].n=dot(n,n)<1e-12f?V3{0,0,1}:unit(n);
    }
}
struct Inst {V3 p;Q4 q;uint16_t mesh,bldg,room,flags;};
struct Section {std::vector<Mesh> meshes;std::vector<Inst> instances;};
inline Section parse(const Bytes& b){
    if(num<uint32_t>(b,0)!=0x53544a4e)throw std::runtime_error("NJTS header");
    auto m=num<uint32_t>(b,4),i=num<uint32_t>(b,8),v=num<uint32_t>(b,12),t=num<uint32_t>(b,16);
    uint64_t vo=32+24ull*m,io=vo+16ull*v,xo=io+4ull*t;
    if(xo+32ull*i!=b.size())throw std::runtime_error("NJTS section length");
    Section s;s.meshes.reserve(m);s.instances.reserve(i);
    for(uint32_t j=0;j<m;j++){const size_t o=32+size_t(j)*24;const auto fv=num<uint32_t>(b,o),nv=num<uint32_t>(b,o+4),fi=num<uint32_t>(b,o+8),nt=num<uint32_t>(b,o+12);auto scale=num<float>(b,o+16);
        if(uint64_t(fv)+nv>v||uint64_t(fi)+nt>t||!(scale>0))throw std::runtime_error("Mesh bounds");
        Mesh a{{},{},num<uint16_t>(b,o+20),num<uint16_t>(b,o+22)};a.verts.reserve(nv);a.ix.reserve(nt);
        for(uint32_t k=0;k<nv;k++){size_t h=vo+(fv+k)*16ull;V t{};for(int l=0;l<3;l++){t.p[l]=num<int16_t>(b,h+l*2)*scale;t.n[l]=num<int8_t>(b,h+6+l)/127.f;}
            t.ao=b[h+9]/255.f;t.uv={num<int16_t>(b,h+10)/64.f,num<int16_t>(b,h+12)/64.f};a.verts.push_back(t);}
        for(uint32_t k=0;k<nt;k++){auto x=num<uint32_t>(b,io+4ull*(fi+k));if(x>=nv)throw std::runtime_error("Mesh index");a.ix.push_back(x);}repairNormals(a);s.meshes.push_back(std::move(a));}
    for(uint32_t k=0;k<i;k++){size_t o=xo+k*32ull;Inst t{};for(int j=0;j<3;j++)t.p[j]=num<float>(b,o+4*j);for(int j=0;j<4;j++)t.q[j]=num<int16_t>(b,o+12+2*j)/32767.f;t.q=normalize(t.q);
        t.mesh=num<uint16_t>(b,o+20);t.bldg=num<uint16_t>(b,o+22);t.room=num<uint16_t>(b,o+24);t.flags=num<uint16_t>(b,o+26);s.instances.push_back(t);}
    return s;
}
using Key=std::tuple<uint16_t,bool,uint16_t,bool>;
struct Batch {std::vector<Vertex> verts;std::vector<uint32_t> ix;V3 lo={1e30f,1e30f,1e30f},hi={-1e30f,-1e30f,-1e30f};};
inline std::map<Key,Batch> batch(const Section& s,const std::vector<Mesh>& palette,bool eager,const std::set<int>& lit){
    std::map<Key,Batch> out;
    for(const Inst& a:s.instances){const Mesh& m=eager?s.meshes.at(a.mesh):a.mesh<palette.size()?palette[a.mesh]:s.meshes.at(a.mesh-palette.size());
        auto& g=out[{a.bldg,(a.flags&1)!=0,m.material,a.room!=65535&&lit.contains(a.room)}];auto start=uint32_t(g.verts.size());
        for(const auto& v:m.verts){auto p=add(a.p,rotate(a.q,v.p)),n=unit(rotate(a.q,v.n));Q4 q=n[2]<-.99999f?Q4{1,0,0,.00001f}:normalize(Q4{-n[1],n[0],0,1+n[2]});
            for(int k=0;k<3;k++){g.lo[k]=std::min(g.lo[k],p[k]);g.hi[k]=std::max(g.hi[k],p[k]);}g.verts.push_back({p,q,v.uv,{v.ao,1,1,1}});}
        for(auto i:m.ix)g.ix.push_back(i+start);}
    return out;
}
struct Camera {V3 eye,at,up;float fov;int width,height;};
inline Camera camera(const Json& j){Camera c{j.at("position"),{}, {},j.at("fov_v_deg"),j.at("width"),j.at("height")};auto q=normalize(j.at("quaternion").get<Q4>());c.at=add(c.eye,rotate(q,{0,0,-1}));c.up=rotate(q,{0,1,0});if(c.width<1||c.height<1||c.width>8192||c.height>8192||c.fov<=0||c.fov>=179)throw std::runtime_error("Invalid camera");return c;}
inline Camera orbit(double t){constexpr double pi=3.141592653589793;double a=t*2*pi/30;return {{float(-40+160*std::sin(a)),float(-545-160*std::cos(a)),113},{-40,-545,8},{0,0,1},50,960,540};}
inline bool visible(const Json& box,const Camera& c){
    const auto f=unit(sub(c.at,c.eye)),s=unit(cross(f,c.up)),u=cross(s,f);const float tanv=std::tan(c.fov*.00872664626f),ar=float(c.width)/c.height;
    bool all[6]{};for(float x:{box.at(0).get<float>(),box.at(2).get<float>()})for(float y:{box.at(1).get<float>(),box.at(3).get<float>()})for(float z:{-20.f,200.f}){
        auto p=sub({x,y,z},c.eye);float d=dot(p,f),hx=d*tanv*ar,hy=d*tanv,a=dot(p,s),b=dot(p,u);float ds[]={d-.2f,4000.f-d,hx+a,hx-a,hy+b,hy-b};for(int j=0;j<6;j++)all[j]|=ds[j]>=0;}
    for(bool b:all)if(!b)return false;return true;
}
} // namespace campus
