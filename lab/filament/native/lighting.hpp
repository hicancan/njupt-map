// A sun-altitude lighting rig for a Z-up campus. Environment radiance is
// evaluated in linear RGB; camera exposure and the final tone map stay separate.
#pragma once
#include "pack.hpp"
#include <algorithm>
namespace campus {
inline float ramp(float a,float b,float t){float x=std::clamp((t-a)/(b-a),0.f,1.f);return x*x*(3-2*x);}
inline V3 blend(V3 a,V3 b,float t){return add(mul(a,1-t),mul(b,t));}
struct Lighting {
    V3 sun,sunTint,zenith,horizon,low; float daylight,ev,lux,ambient,skyFlux,sunFlux,glint;
    explicit Lighting(V3 s):sun(s) {
        float h=s[2],day=ramp(-.14f,.08f,h),high=ramp(.025f,.55f,h);daylight=day;
        sunTint=blend({1,.44f,.20f},{1,.94f,.84f},high);
        float a=std::sqrt(std::max(0.f,h));
        // Sunlight and scattered skylight carry different colours and diurnal curves.
        lux=(12000.f+80000.f*a)*ramp(-.01f,.105f,h);
        ambient=22.f+day*(4800.f+7600.f*a);
        ev=std::log2(200.f+.33f*lux+.46f*ambient)+.36f*(1-high)*day - .85f - .95f*(1-high) + .65f*(1-high)*day;
        zenith=blend({.045f,.073f,.16f},blend({.16f,.28f,.59f},{.19f,.41f,.87f},high),day);
        horizon=blend({.097f,.16f,.31f},blend({.86f,.49f,.32f},{.64f,.82f,1.f},high),day);
        low=blend({.032f,.057f,.115f},blend({.23f,.22f,.28f},{.35f,.47f,.59f},high),day);
        skyFlux=ambient; sunFlux=lux;glint=ramp(.005f,.11f,h);
    }
    V3 skyAt(V3 d,float rough=0)const {
        float z=d[2],mu=std::clamp(dot(d,sun),-1.f,1.f);
        float atmos=std::exp(-4.5f*std::max(z,0.f));V3 c=blend(zenith,horizon,atmos);
        if(z<0)c=blend(horizon,low,1-std::exp(3.2f*z));
        float g=.76f, mie=(1-g*g)/std::pow(std::max(.08f,1+g*g-2*g*mu),1.5f);
        c=add(c,mul(sunTint,daylight*(.012f*mie+.17f*std::pow(std::max(mu,0.f),32.f))*(.3f+.7f*atmos)));
        return blend(c,blend(horizon,zenith,.35f),rough*rough*.7f);
    }
};
// OpenGL cube-map face order. Rows start at the face's lower edge.
inline V3 cubeRay(int face,float u,float v){
    V3 d=face==0?V3{1,-v,-u}:face==1?V3{-1,-v,u}:face==2?V3{u,1,v}:face==3?V3{u,-1,-v}:face==4?V3{u,-v,1}:V3{-u,-v,-1};return unit(d);
}
}
