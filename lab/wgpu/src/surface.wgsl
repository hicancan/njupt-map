struct Material {base_rough:vec4<f32>, joint_metal:vec4<f32>, size_joint_kind:vec4<f32>, extra:vec4<f32>}
struct Palette {entries:array<Material,64>}
@group(0) @binding(0) var<uniform> frame:Frame;
@group(0) @binding(1) var<uniform> palette:Palette;
@group(0) @binding(2) var shadow_near:texture_depth_2d;
@group(0) @binding(3) var shadow_far:texture_depth_2d;
@group(0) @binding(4) var shadow_sample:sampler_comparison;
struct In {@location(0) p:vec3<f32>,@location(1) n:vec3<f32>,@location(2) uv:vec2<f32>,@location(3) ao:f32,@location(4) mat:u32,@location(5) lit:f32,@location(6) building:u32}
struct V {@builtin(position) clip:vec4<f32>,@location(0) p:vec3<f32>,@location(1) n:vec3<f32>,@location(2) uv:vec2<f32>,@location(3) ao:f32,@location(4) @interpolate(flat) mat:u32,@location(5) features:vec2<f32>}
fn mesh_vertex(i:In,vp:mat4x4<f32>)->V {
    let p=building_position(i.p,i.building,frame.presentation.x);
    let n=building_normal(i.n,i.building,frame.presentation.x);
    return V(vp*vec4<f32>(p,1.),p,n,i.uv,i.ao,i.mat,vec2<f32>(i.lit,f32(ground_material_key(i.building))));
}
@vertex fn vs(i:In)->V{ return mesh_vertex(i,frame.vp); }
fn hash(p:vec2<f32>)->f32{let v=fract(vec3<f32>(p.xyx)*vec3<f32>(0.1031,0.11369,0.13787));let r=v+dot(v,v.yzx+19.19);return fract((r.x+r.y)*r.z);}
fn noise(p:vec2<f32>)->f32{let u=fract(p);let t=u*u*(3.-2.*u);let c=floor(p);return mix(mix(hash(c),hash(c+vec2<f32>(1,0)),t.x),mix(hash(c+vec2<f32>(0,1)),hash(c+1.),t.x),t.y);}
// Box-filter the true joint coverage rather than fading distant masonry to
// the ungrouted tile colour. Resolved joints still keep the authored width.
fn grout_integral(x:f32,h:f32)->f32 {
    let t=fract(x);
    return floor(x)*2.*h + min(t,h) + max(t-(1.-h),0.);
}
fn grout_axis(q:f32, footprint:f32,h:f32)->f32 {
    let w=max(footprint,0.001);
    return clamp((grout_integral(q+w*.5,h)-grout_integral(q-w*.5,h))/w,0.,1.);
}
fn masonry(base:vec3<f32>,joint_color:vec3<f32>,uv:vec2<f32>,footprint:vec2<f32>,p:vec3<f32>,
           size:vec2<f32>,joint:f32,variation:f32,kind:u32)->vec3<f32> {
    let q=uv/size;
    let pixel=footprint/size;
    let h=clamp(joint*.5/size,vec2<f32>(0.),vec2<f32>(0.38));
    let offset=select(0.,.5*(floor(q.y)-2.*floor(q.y*.5)),kind==2u);
    let grout_x=grout_axis(q.x+offset,pixel.x,h.x);
    let grout_y=grout_axis(q.y,pixel.y,h.y);
    let solid=(1.-mix(grout_x,2.*h.x,select(0.,smoothstep(.55,1.65,pixel.y),kind==2u)))*(1.-grout_y);
    let fine=(2.*hash(floor(q+vec2<f32>(offset,0.)))-1.)*(1.-smoothstep(.40,1.20,max(pixel.x,pixel.y)));
    // Larger manufacturing/age mottles remain resolvable after individual
    // tiles become subpixel. A world-height component keeps rows off the same phase.
    let panel_uv=(p.xy+vec2<f32>(.41,.83)*p.z);
    let f=max(footprint.x,footprint.y);
    let medium=(noise(panel_uv*.98)-.5)*(1.-smoothstep(.32,1.0,f));
    let large=(noise(panel_uv*.29)-.5)*(1.-smoothstep(1.1,3.9,f));
    let tint=1.+variation*(fine+1.8*medium+2.2*large);
    return mix(joint_color*(1.+variation*large),base*tint,solid);
}
@vertex fn vs_crown(i:CrownInput,@builtin(vertex_index) vid:u32)->V {
    let c=crown_point(i,vid);
    return V(frame.vp*vec4<f32>(c.p,1.),c.p,c.n,c.uv,0.86,i.mat,vec2<f32>(2.+c.seed,0.));
}
@vertex fn vs_reflected(i:In)->V {
    return mesh_vertex(i,frame.reflected_vp);
}
@vertex fn vs_reflected_crown(i:CrownInput,@builtin(vertex_index) vid:u32)->V {
    let c=crown_point(i,vid);
    return V(frame.reflected_vp*vec4<f32>(c.p,1.),c.p,c.n,c.uv,0.86,i.mat,vec2<f32>(2.+c.seed,0.));
}
fn shadow_uv(m:mat4x4<f32>,p:vec3<f32>)->vec3<f32>{let q=m*vec4<f32>(p,1.);return vec3<f32>(q.x*.5+.5,.5-q.y*.5,q.z);}
fn in_map(q:vec3<f32>)->bool{return all(q>vec3<f32>(.005,.005,0))&&all(q<vec3<f32>(.995,.995,1));}
fn shadow_disk(tex:texture_depth_2d,q:vec3<f32>,radius:f32,bias:f32)->f32 {
    let step=frame.cascade.z*radius;
    var sum=2.*textureSampleCompareLevel(tex,shadow_sample,q.xy,q.z-bias);
    for(var j=0u;j<6u;j++){
        let a=(f32(j)+.24)*1.04719755;
        sum+=textureSampleCompareLevel(tex,shadow_sample,q.xy+vec2<f32>(cos(a),sin(a))*step,q.z-bias);
    }
    return sum*.125;
}
fn cast_shadow(p:vec3<f32>,n:vec3<f32>,sun_height:f32)->f32 {
    if sun_height < -0.008 { return 1.; }
    let view_z=dot(p-frame.eye.xyz,frame.view.xyz);
    let split=frame.cascade.x; let overlap=frame.cascade.y;
    let a=shadow_uv(frame.near_light,p+n*0.030);
    let b=shadow_uv(frame.far_light,p+n*0.088);
    let dist=clamp(view_z,0.,650.);
    let softness=(.075+dist*.0016+smoothstep(45.,270.,dist)*.36)
                 *(1.+.58*(1.-smoothstep(.06,.57,sun_height)));
    let radius=clamp(softness/frame.shadow_texel_m.xy,vec2<f32>(.40,.49),vec2<f32>(4.8,3.4));
    let have_near=in_map(a) && view_z<split+overlap;
    let have_far=in_map(b) && view_z<=frame.cascade.w && (view_z>split-overlap || !have_near);
    var far=1.;
    if have_far {
        far=mix(shadow_disk(shadow_far,b,radius.y,0.000048),1.,
                smoothstep(frame.cascade.w*.86,frame.cascade.w,view_z));
    }
    if have_near {
        let near=shadow_disk(shadow_near,a,radius.x,0.000026);
        return select(near,mix(near,far,smoothstep(split-overlap,split+overlap,view_z)),have_far);
    }
    return far;
}
fn oct(n:vec3<f32>)->vec2<f32>{let v=n/(abs(n.x)+abs(n.y)+abs(n.z));if v.z<0.{return (1.-abs(v.yx))*sign(v.xy)*.5+.5;}return v.xy*.5+.5;}
struct Out {@location(0) hdr:vec4<f32>, @location(1) nd:vec4<f32>}
fn building_fade(color:vec3<f32>,key:f32,day:f32,visibility:f32)->vec3<f32> {
    if key<.5 || frame.presentation.y<=0. { return color; }
    let ground=palette.entries[min(u32(key+.5)-1u,63u)].base_rough.rgb;
    let h=frame.sun.z;
    let sky=vec3<f32>(.34,.40,.51)*mix(vec3<f32>(.19,.235,.35),vec3<f32>(1.),day);
    let direct=.96*solar_tint(h)*(2.85/PI*smoothstep(-.019,.12,h)*max(h,0.)*visibility);
    return mix(color,ground*(sky+direct),frame.presentation.y*.72);
}
fn room_appearance(base:vec3<f32>,code:f32,emission:f32,day:f32)->vec3<f32> {
 let highlighted=code < -6.0;
 let room_mode=code+select(0.0,8.0,highlighted);
 var color=base;
 if room_mode>0.5 && room_mode<1.5 {
    color+=emission*(1.0-day)*vec3<f32>(2.7,1.65,0.48);
 } else if room_mode < -0.5 && emission > 0.0 {
    let usage=select(vec3<f32>(0.05,0.63,0.40),vec3<f32>(0.92,0.26,0.06),room_mode < -1.5);
    color=mix(color,usage*0.64,0.54)+usage*(1.0-day)*0.65;
 }
 if highlighted { color=mix(color,vec3<f32>(1.50,0.76,0.12),0.48); }
 return color;
}
@fragment fn fs(i:V)->Out {
 let m=palette.entries[min(i.mat,63u)];let kind=u32(m.size_joint_kind.w+.5);let uv=i.uv;let width=max(fwidth(uv),vec2<f32>(.0001));
 var n=normalize(i.n);var base=m.base_rough.rgb;let rough=max(m.base_rough.w,.05);let metal=m.joint_metal.w;
 let world_footprint=length(fwidth(i.p.xy));
 let variation=m.extra.x;let size=max(m.size_joint_kind.xy,vec2<f32>(.001));let t=frame.screen.z;
 let card=i.features.x>=2.;
 if card && crown_coverage(uv,i.features.x-2.)<0. {discard;}
 if kind==1u||kind==2u||kind==4u {base=masonry(base,m.joint_metal.rgb,uv,width,i.p,size,m.size_joint_kind.z,variation,kind);}
 if kind==3u{base*=1.+variation*(noise(uv*1.7)+.45*noise(uv*9.)-.72);}
 if kind==5u{base*=1.+variation*(noise(uv*28.)+noise(uv*1.2)-1.);}
 if kind==6u{base*=1.+variation*(noise(uv*.7)+.6*noise(uv*5.)-.8);}
 if kind==7u{base*=.9+.1*noise(uv*.12);}
 if kind==8u{base*=.96+.04*sin(uv.x*13.);}
 if kind==9u {
    // Combine differently oriented waves, reducing short ripples below pixel scale.
    let p=i.p.xy;
    // Dominant wind ripples are long and directional; short micro-waves fade
    // with the pixel footprint, so distant water never turns into a noisy grid.
    let phase=noise(p*.073)*1.8 + noise(p*.019)*1.2;
    let wave_a=cos(dot(p,vec2<f32>(.49,-.32))+.64*t+phase);
    let wave_b=cos(dot(p,vec2<f32>(.94,.43))-.91*t-phase*.59);
    let wave_c=cos(dot(p,vec2<f32>(1.72,-1.53))+1.46*t);
    let slope=vec2<f32>(.019,-.014)*wave_a+vec2<f32>(.009,.014)*wave_b
        +vec2<f32>(.006,-.009)*wave_c*(1.-smoothstep(.12,.61,world_footprint));
    n=normalize(n+vec3<f32>(slope,0.0));
 }
 if kind==10u{
    if card {
        let w=uv*vec2<f32>(1.,1.4)+fract(i.features.x)*11.;
        let bunch=.5*crown_noise(w*3.7)+.5*crown_noise(w*9.1);
        let exposure=smoothstep(-.95,.92,uv.y);
        base*=.61+.51*bunch+.28*exposure;
        n=normalize(n+vec3<f32>(.20*(bunch-.5),.19*(crown_noise(w*15.)-.5),.12));
    } else { base*=.82+.36*noise(uv*2.+i.p.xy*.15); }
 }
 if kind==11u{base*=.76+.42*noise(vec2<f32>(uv.x*12.,uv.y*1.6));}
 let view=normalize(frame.eye.xyz-i.p);let light=normalize(frame.sun.xyz);let halfdir=normalize(view+light);let nl=max(dot(n,light),0.);let nv=max(dot(n,view),.001);let nh=max(dot(n,halfdir),0.);let vh=max(dot(view,halfdir),0.);
 let a2=pow(rough,4.);let d=a2/max(.00005,3.14159*pow(nh*nh*(a2-1.)+1.,2.));let k=(rough+1.)*(rough+1.)*.125;
 let g=nv/(nv*(1.-k)+k)*nl/max(.0001,nl*(1.-k)+k);let f0=mix(vec3<f32>(.04),base,metal);let fres=f0+(1.-f0)*pow(1.-vh,5.);
 let ao=mix(0.43,1.0,i.ao);
 let shadow=cast_shadow(i.p,n,frame.sun.z);
 let day=daylight(frame.sun.z);
 let direct=smoothstep(-0.019,0.12,frame.sun.z);
 let irradiance=solar_tint(light.z)*(2.85*direct);
 let spec=d*g*fres/max(0.0001,4.0*nv*nl);
 let diff=(1.0-fres)*(1.0-metal)*base/PI;
 // Keep the diffuse white point below the tone curve shoulder. Preserve blue skylight,
 // crisp solar contrast, and enough night visibility to read ground and silhouettes.
 let hemi=mix(vec3<f32>(0.145,0.131,0.120),vec3<f32>(0.34,0.40,0.51),n.z*0.5+0.5);
 let evening=day*(1.0-smoothstep(0.0,0.25,frame.sun.z));
 let ambient=base*hemi*ao*mix(vec3<f32>(0.19,0.235,0.35),vec3<f32>(1.0),day)*mix(vec3<f32>(1.),vec3<f32>(0.85,0.64,0.52),evening);
 var color=ambient+(diff+min(spec,vec3<f32>(10.0)))*irradiance*nl*shadow;
 if kind==10u {
   // Aggregate leaf transmission lightens the canopy on its sun-facing rim.
   color+=base*solar_tint(light.z)*(0.12+0.2*pow(max(dot(-view,light),0.),3.))*direct*ao;
 }
 if kind==7u||kind==9u {
    let r=reflect(-view,n);
    let env_fresnel=surface_fresnel(nv,kind==9u);
    let sky_env=reflected_sky(r,frame.sun.xyz);
    let body=select(vec3<f32>(0.023,0.043,0.059),base*vec3<f32>(0.26,0.52,0.59),kind==9u);
    let glint=solar_tint(light.z)*pow(max(dot(r,light),0.0),select(225.0,350.0,kind==9u));
    color=(body*mix(0.13,1.0,day)*ao)*(1.0-env_fresnel)
        +(sky_env+glint*direct*shadow*1.6)*env_fresnel
        +spec*irradiance*nl*shadow*0.22;
 }
 color=building_fade(room_appearance(color,i.features.x,m.extra.y,day),i.features.y,day,shadow);
 let depth=clamp(log2(1.+distance(frame.eye.xyz,i.p))/13.,0.,1.);let dd=round(depth*65534.);
 let category=select(select(1.0,0.75,kind==7u),0.60,kind==9u);
 var o:Out;o.hdr=vec4<f32>(sqrt(max(color,vec3<f32>(0.0))/(1.+max(color,vec3<f32>(0.0)))),category);o.nd=vec4<f32>(oct(n),floor(dd/256.)/255.,(dd-256.*floor(dd/256.))/255.);return o;
}

// Half-resolution radiance for the main water plane. Horizontal caustics,
// submerged surfaces and water-to-water bounces are deliberately excluded.
@fragment fn fs_reflected(i:V)->@location(0)vec4<f32> {
    let m=palette.entries[min(i.mat,63u)];
    let kind=u32(m.size_joint_kind.w+.5);
    if i.p.z<frame.water.x+.020 || kind==9u { discard; }
    if i.features.x>=2. && crown_coverage(i.uv,i.features.x-2.)<0. { discard; }
    var base=m.base_rough.rgb; let n=normalize(i.n);
    let day=daylight(frame.sun.z);
    if kind==10u && i.features.x>=2. {
        base*=.68+.45*crown_noise(i.uv*6.+fract(i.features.x)*12.);
    }
    let diffuse=clamp(dot(n,frame.sun.xyz),0.,1.);
    let ambient=mix(vec3<f32>(.025,.03,.058),vec3<f32>(.255,.30,.36),day);
    let visibility=cast_shadow(i.p,n,frame.sun.z);
    let surface=room_appearance(base*(ambient+solar_tint(frame.sun.z)*diffuse*day*.78*visibility)*(.46+.54*i.ao),i.features.x,m.extra.y,day);
    let lit=building_fade(surface,i.features.y,day,visibility);
    return vec4<f32>(sqrt(max(lit,vec3<f32>(0.))/(1.+max(lit,vec3<f32>(0.)))),1.);
}
