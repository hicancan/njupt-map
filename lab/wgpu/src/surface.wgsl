struct Frame {
 vp: mat4x4<f32>, inv: mat4x4<f32>, near_light: mat4x4<f32>, far_light: mat4x4<f32>,
 eye: vec4<f32>, sun: vec4<f32>, screen: vec4<f32>, view: vec4<f32>, cascade: vec4<f32>,
}
struct Material {base_rough:vec4<f32>, joint_metal:vec4<f32>, size_joint_kind:vec4<f32>, extra:vec4<f32>}
struct Palette {entries:array<Material,64>}
@group(0) @binding(0) var<uniform> frame:Frame;
@group(0) @binding(1) var<uniform> palette:Palette;
@group(0) @binding(2) var shadow_near:texture_depth_2d;
@group(0) @binding(3) var shadow_far:texture_depth_2d;
@group(0) @binding(4) var shadow_sample:sampler_comparison;
struct In {@location(0) p:vec3<f32>,@location(1) n:vec3<f32>,@location(2) uv:vec2<f32>,@location(3) ao:f32,@location(4) mat:u32,@location(5) lit:f32}
struct V {@builtin(position) clip:vec4<f32>,@location(0) p:vec3<f32>,@location(1) n:vec3<f32>,@location(2) uv:vec2<f32>,@location(3) ao:f32,@location(4) @interpolate(flat) mat:u32,@location(5) lit:f32}
@vertex fn vs(i:In)->V{var o:V;o.clip=frame.vp*vec4<f32>(i.p,1);o.p=i.p;o.n=i.n;o.uv=i.uv;o.ao=i.ao;o.mat=i.mat;o.lit=i.lit;return o;}
fn hash(p:vec2<f32>)->f32{let v=fract(vec3<f32>(p.xyx)*vec3<f32>(0.1031,0.11369,0.13787));let r=v+dot(v,v.yzx+19.19);return fract((r.x+r.y)*r.z);}
fn noise(p:vec2<f32>)->f32{let u=fract(p);let t=u*u*(3.-2.*u);let c=floor(p);return mix(mix(hash(c),hash(c+vec2<f32>(1,0)),t.x),mix(hash(c+vec2<f32>(0,1)),hash(c+1.),t.x),t.y);}
fn tile(q:vec2<f32>,size:vec2<f32>,joint:f32,width:vec2<f32>)->f32{let edge=(0.5-abs(fract(q)-0.5))*size;return min(smoothstep(joint*.5-width.x,joint*.5+width.x,edge.x),smoothstep(joint*.5-width.y,joint*.5+width.y,edge.y));}
fn shadow_uv(m:mat4x4<f32>,p:vec3<f32>)->vec3<f32>{let q=m*vec4<f32>(p,1.);return vec3<f32>(q.x*.5+.5,.5-q.y*.5,q.z);}
fn in_map(q:vec3<f32>)->bool{return all(q>vec3<f32>(.005,.005,0))&&all(q<vec3<f32>(.995,.995,1));}
fn oct(n:vec3<f32>)->vec2<f32>{let v=n/(abs(n.x)+abs(n.y)+abs(n.z));if v.z<0.{return (1.-abs(v.yx))*sign(v.xy)*.5+.5;}return v.xy*.5+.5;}
struct Out {@location(0) hdr:vec4<f32>, @location(1) nd:vec4<f32>}
@fragment fn fs(i:V)->Out {
 let m=palette.entries[min(i.mat,63u)];let kind=u32(m.size_joint_kind.w+.5);let uv=i.uv;let width=max(fwidth(uv),vec2<f32>(.0001));
 var n=normalize(i.n);var base=m.base_rough.rgb;let rough=max(m.base_rough.w,.05);let metal=m.joint_metal.w;
 let world_footprint=length(fwidth(i.p.xy));
 let variation=m.extra.x;let size=max(m.size_joint_kind.xy,vec2<f32>(.001));let t=frame.screen.z;
 if kind==1u||kind==2u||kind==4u {var q=uv/size;if kind==2u{q.x+=.5*(floor(q.y)-2.*floor(q.y*.5));}let per_cell=1.+variation*(2.*hash(floor(q))-1.);let aa=1.-smoothstep(.3,1.,max(width.x/size.x,width.y/size.y));let fill=tile(q,size,m.size_joint_kind.z,min(width,size*.3));base=mix(base,mix(m.joint_metal.rgb,base*per_cell,fill),aa);}
 if kind==3u{base*=1.+variation*(noise(uv*1.7)+.45*noise(uv*9.)-.72);}
 if kind==5u{base*=1.+variation*(noise(uv*28.)+noise(uv*1.2)-1.);}
 if kind==6u{base*=1.+variation*(noise(uv*.7)+.6*noise(uv*5.)-.8);}
 if kind==7u{base*=.9+.1*noise(uv*.12);}
 if kind==8u{base*=.96+.04*sin(uv.x*13.);}
 if kind==9u {
    // Combine differently oriented waves, reducing short ripples below pixel scale.
    let p=i.p.xy;
    let phase=noise(p*0.32)*2.4 + noise(p*0.075)*4.;
    let wave_a=cos(dot(p,vec2<f32>(0.73,-0.41))+0.87*t+phase);
    let wave_b=cos(dot(p,vec2<f32>(1.29,1.02))-1.23*t-phase*.7);
    let wave_c=cos(dot(p,vec2<f32>(1.6,-2.1))+2.13*t);
    let pixel=world_footprint;
    let slope=vec2<f32>(0.056,-0.032)*wave_a+vec2<f32>(0.023,0.044)*wave_b
        +vec2<f32>(0.026,-0.035)*wave_c*(1.0-smoothstep(0.15,0.75,pixel));
    n=normalize(n+vec3<f32>(slope,0.0));
 }
 if kind==10u{base*=.82+.36*noise(uv*2.+i.p.xy*.15);}
 if kind==11u{base*=.76+.42*noise(vec2<f32>(uv.x*12.,uv.y*1.6));}
 let view=normalize(frame.eye.xyz-i.p);let light=normalize(frame.sun.xyz);let halfdir=normalize(view+light);let nl=max(dot(n,light),0.);let nv=max(dot(n,view),.001);let nh=max(dot(n,halfdir),0.);let vh=max(dot(view,halfdir),0.);
 let a2=pow(rough,4.);let d=a2/max(.00005,3.14159*pow(nh*nh*(a2-1.)+1.,2.));let k=(rough+1.)*(rough+1.)*.125;
 let g=nv/(nv*(1.-k)+k)*nl/max(.0001,nl*(1.-k)+k);let f0=mix(vec3<f32>(.04),base,metal);let fres=f0+(1.-f0)*pow(1.-vh,5.);
 let ao=mix(0.43,1.0,i.ao);
 let a=shadow_uv(frame.near_light,i.p+n*0.035);
 let b=shadow_uv(frame.far_light,i.p+n*0.095);
 let texel=frame.cascade.z;
 var sh0=0.0;var sh1=0.0;
 // Four bilinear PCF taps reduce quantization while keeping crisp material-scale contact.
 for(var j=0u;j<4u;j++){
   let dxy=vec2<f32>(f32(j&1u)-0.5,f32(j>>1u)-0.5)*texel;
   sh0+=textureSampleCompareLevel(shadow_near,shadow_sample,a.xy+dxy,a.z-0.000027);
   sh1+=textureSampleCompareLevel(shadow_far,shadow_sample,b.xy+dxy,b.z-0.000046);
 }
 let view_z=dot(i.p-frame.eye.xyz,frame.view.xyz);
 let transition=smoothstep(frame.cascade.x-frame.cascade.y,frame.cascade.x+frame.cascade.y,view_z);
 let far_vis=select(1.0,sh1*0.25,in_map(b)&&view_z<=frame.cascade.w);
 let shadow=mix(select(far_vis,sh0*0.25,in_map(a)),far_vis,transition);
 let day=daylight(light.z);
 let direct=smoothstep(-0.019,0.12,light.z);
 let irradiance=solar_tint(light.z)*(2.85*direct);
 let spec=d*g*fres/max(0.0001,4.0*nv*nl);
 let diff=(1.0-fres)*(1.0-metal)*base/PI;
 // Keep the diffuse white point below the tone curve shoulder. Preserve blue skylight,
 // crisp solar contrast, and enough night visibility to read ground and silhouettes.
 let hemi=mix(vec3<f32>(0.145,0.131,0.120),vec3<f32>(0.34,0.40,0.51),n.z*0.5+0.5);
 let evening=day*(1.0-smoothstep(0.0,0.25,light.z));
 let ambient=base*hemi*ao*mix(vec3<f32>(0.19,0.235,0.35),vec3<f32>(1.0),day)*mix(vec3<f32>(1.),vec3<f32>(0.85,0.64,0.52),evening);
 var color=ambient+(diff+min(spec,vec3<f32>(10.0)))*irradiance*nl*shadow;
 if kind==10u {
   // Aggregate leaf transmission lightens the canopy on its sun-facing rim.
   color+=base*solar_tint(light.z)*(0.12+0.2*pow(max(dot(-view,light),0.),3.))*direct*ao;
 }
 if kind==7u||kind==9u {
    let r=reflect(-view,n);
    let f90=pow(1.0-nv,5.0);
    let f0=select(0.038,0.020,kind==9u);
    let env_fresnel=f0+(1.0-f0)*f90;
    let remote_ground=vec3<f32>(0.11,0.145,0.105)*(0.1+0.9*day);
    let sky_env=mix(remote_ground,sky_radiance(r,light,0.0),smoothstep(-0.15,0.15,r.z));
    let body=select(vec3<f32>(0.023,0.043,0.059),base*vec3<f32>(0.26,0.52,0.59),kind==9u);
    let glint=solar_tint(light.z)*pow(max(dot(r,light),0.0),select(225.0,350.0,kind==9u));
    color=(body*mix(0.13,1.0,day)*ao)*(1.0-env_fresnel)
        +(sky_env+glint*direct*shadow*1.6)*env_fresnel
        +spec*irradiance*nl*shadow*0.22;
 }
 color+=m.extra.y*i.lit*(1.0-day)*vec3<f32>(2.7,1.65,0.48);
 let depth=clamp(log2(1.+distance(frame.eye.xyz,i.p))/13.,0.,1.);let dd=round(depth*65534.);
 let category=select(select(1.0,0.75,kind==7u),0.60,kind==9u);
 var o:Out;o.hdr=vec4<f32>(sqrt(max(color,vec3<f32>(0.0))/(1.+max(color,vec3<f32>(0.0)))),category);o.nd=vec4<f32>(oct(n),floor(dd/256.)/255.,(dd-256.*floor(dd/256.))/255.);return o;
}
