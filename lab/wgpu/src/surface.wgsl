struct Frame {
 vp: mat4x4<f32>, inv: mat4x4<f32>, near_light: mat4x4<f32>, far_light: mat4x4<f32>,
 eye: vec4<f32>, sun: vec4<f32>, screen: vec4<f32>,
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
 let variation=m.extra.x;let size=max(m.size_joint_kind.xy,vec2<f32>(.001));let t=frame.screen.z;
 if kind==1u||kind==2u||kind==4u {var q=uv/size;if kind==2u{q.x+=.5*(floor(q.y)-2.*floor(q.y*.5));}let per_cell=1.+variation*(2.*hash(floor(q))-1.);let aa=1.-smoothstep(.3,1.,max(width.x/size.x,width.y/size.y));let fill=tile(q,size,m.size_joint_kind.z,min(width,size*.3));base=mix(base,mix(m.joint_metal.rgb,base*per_cell,fill),aa);}
 if kind==3u{base*=1.+variation*(noise(uv*1.7)+.45*noise(uv*9.)-.72);}
 if kind==5u{base*=1.+variation*(noise(uv*28.)+noise(uv*1.2)-1.);}
 if kind==6u{base*=1.+variation*(noise(uv*.7)+.6*noise(uv*5.)-.8);}
 if kind==7u{base*=.9+.1*noise(uv*.12);}
 if kind==8u{base*=.96+.04*sin(uv.x*13.);}
 if kind==9u{let p=i.p.xy;let wave=vec2<f32>(sin(p.x*.36+p.y*.12+t*.9),cos(p.y*.52-p.x*.16+t*1.1));n=normalize(n+vec3<f32>(wave*.13,0.));}
 if kind==10u{base*=.82+.36*noise(uv*2.+i.p.xy*.15);}
 if kind==11u{base*=.76+.42*noise(vec2<f32>(uv.x*12.,uv.y*1.6));}
 let view=normalize(frame.eye.xyz-i.p);let light=normalize(frame.sun.xyz);let halfdir=normalize(view+light);let nl=max(dot(n,light),0.);let nv=max(dot(n,view),.001);let nh=max(dot(n,halfdir),0.);let vh=max(dot(view,halfdir),0.);
 let a2=pow(rough,4.);let d=a2/max(.00005,3.14159*pow(nh*nh*(a2-1.)+1.,2.));let k=(rough+1.)*(rough+1.)*.125;
 let g=nv/(nv*(1.-k)+k)*nl/max(.0001,nl*(1.-k)+k);let f0=mix(vec3<f32>(.04),base,metal);let fres=f0+(1.-f0)*pow(1.-vh,5.);
 let a=shadow_uv(frame.near_light,i.p+n*.08);let b=shadow_uv(frame.far_light,i.p+n*.19);
 let sh0=textureSampleCompareLevel(shadow_near,shadow_sample,a.xy,a.z-.00045);let sh1=textureSampleCompareLevel(shadow_far,shadow_sample,b.xy,b.z-.00065);let shadow=select(select(1.,sh1,in_map(b)),sh0,in_map(a));
 let day=smoothstep(-.09,.12,light.z);let sun_color=mix(vec3<f32>(1.,.59,.34),vec3<f32>(1.,.965,.88),smoothstep(.04,.5,light.z));
 let spec=d*g*fres/max(.0001,4.*nv*nl);let diff=(1.-fres)*(1.-metal)*base/3.14159;
 let hemi=mix(vec3<f32>(.24,.21,.18),vec3<f32>(.48,.56,.67),n.z*.5+.5);let ambient=base*hemi*(.13+.87*day)*mix(.32,1.,i.ao);
 var color=ambient+(diff+spec)*sun_color*4.3*nl*shadow*day;
 if kind==7u||kind==9u {color+=vec3<f32>(.28,.44,.57)*(.22+.78*day)*(.18+.82*pow(1.-nv,3.));}
 color+=m.extra.y*i.lit*(1.-day)*vec3<f32>(4.4,2.8,1.2);
 let depth=clamp(log2(1.+distance(frame.eye.xyz,i.p))/13.,0.,1.);let dd=round(depth*65534.);
 var o:Out;o.hdr=vec4<f32>(color/(1.+color),1.);o.nd=vec4<f32>(oct(n),floor(dd/256.)/255.,(dd-256.*floor(dd/256.))/255.);return o;
}
