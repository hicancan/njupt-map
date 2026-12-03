@group(0) @binding(0) var<uniform> f:Frame;
@group(0) @binding(1) var scene:texture_2d<f32>;
@group(0) @binding(2) var geo:texture_2d<f32>;
@group(0) @binding(3) var samp:sampler;
@group(0) @binding(4) var mirror:texture_2d<f32>;
@group(0) @binding(5) var mirror_sampler:sampler;
struct V {@builtin(position)p:vec4<f32>, @location(0) uv:vec2<f32>}
@vertex fn vs(@builtin(vertex_index)i:u32)->V {
    let xy=vec2<f32>(f32((i<<1u)&2u),f32(i&2u));
    return V(vec4<f32>(xy*2.-1.,0.,1.),vec2<f32>(xy.x,1.-xy.y));
}
fn depth(s:vec4<f32>)->f32 {
    return exp2((s.b*255.*256.+s.a*255.)/65534.*13.)-1.;
}
fn oct_decode(uv:vec2<f32>)->vec3<f32> {
    let xy=uv*2.-1.;
    let n=vec3<f32>(xy,1.0-abs(xy.x)-abs(xy.y));
    return normalize(vec3<f32>(n.xy+select(vec2<f32>(-1),vec2<f32>(1),n.xy<vec2<f32>(0))*max(0.,-n.z),n.z));
}
fn hdr(s:vec3<f32>)->vec3<f32> {
    let c=s*s;return c/max(1.-c,vec3<f32>(.001));
}
fn ray(uv:vec2<f32>)->vec3<f32> {
    let w=f.inv*vec4<f32>(2.*uv.x-1.,1.-2.*uv.y,1.,1.);
    return normalize(w.xyz/w.w-f.eye.xyz);
}
// A single plane only supplies a neutral horizon outside the authored basemap,
 // including gaps beneath distant roads. No inferred buildings or terrain features.
fn background(rd:vec3<f32>,sun:vec3<f32>,disk:f32)->vec3<f32> {
    if rd.z>=0.0 {
        return sky_radiance(rd,sun,disk)+vec3<f32>(sky_stars(rd,sun,1./f.screen.y)*disk);
    }
    let travel=max(3.,f.eye.z+0.75)/max(-rd.z,0.0001);
    let atmosphere=haze_radiance(rd,sun);
    let day=daylight(sun.z);
    let ground=mix(vec3<f32>(0.010,0.017,0.024),vec3<f32>(0.13,0.155,0.10),day);
    return mix(atmosphere,ground,exp(-travel*0.00077));
}
fn screen_reflection(origin:vec3<f32>, refl:vec3<f32>, n:vec3<f32>, scale:f32)->vec4<f32> {
    var previous=0.2*scale;
    for(var i=0u;i<17u;i++) {
        let step=0.39*scale*pow(1.39,f32(i));
        let test=origin+n*max(0.08,scale*0.11)+refl*step;
        let clip=f.vp*vec4<f32>(test,1.);
        if clip.w<=0.001 {break;}
        let uv=vec2<f32>(0.5+0.5*clip.x/clip.w,0.5-0.5*clip.y/clip.w);
        if any(uv<vec2<f32>(0.003))||any(uv>vec2<f32>(0.997)) {break;}
        let c=textureSampleLevel(scene,samp,uv,0.);
        if c.a>0.9 {
            let cz=depth(textureSampleLevel(geo,samp,uv,0.));
            let gap=distance(test,f.eye.xyz)-cz;
            if gap>0.03&&gap<(step-previous)*1.15+0.3*scale {
                let edge=min(min(uv.x,uv.y),min(1.-uv.x,1.-uv.y));
                let fade=smoothstep(0.0,0.065,edge)*(1.-smoothstep(55.,110.,step));
                return vec4<f32>(hdr(c.rgb),fade);
            }
        }
        previous=step;
    }
    return vec4<f32>(0.);
}
fn water_mirror(origin:vec3<f32>,reflected:vec3<f32>,d:f32)->vec4<f32> {
    let surface=vec3<f32>(origin.xy,f.water.x);
    // Reflect a point on the rippled ray in the plane. A perfectly flat normal
    // samples the same screen coordinate; ripples bend the apparent silhouette.
    let probe=surface+reflected*clamp(d*.7,12.,110.);
    let clip=f.reflected_vp*vec4<f32>(probe,1.);
    if clip.w<=0.01 {return vec4<f32>(0.);}
    let uv=vec2<f32>(.5+.5*clip.x/clip.w,.5-.5*clip.y/clip.w);
    let margin=min(min(uv.x,uv.y),min(1.-uv.x,1.-uv.y));
    if margin<=.003 {return vec4<f32>(0.);}
    let s=textureSampleLevel(mirror,mirror_sampler,uv,0.);
    return vec4<f32>(hdr(s.rgb/max(.01,s.a)),s.a*smoothstep(.003,.037,margin));
}
fn luma(c:vec3<f32>)->f32{return dot(c,vec3<f32>(.2126,.7152,.0722));}
fn aces(c:vec3<f32>)->vec3<f32> {
    // ACES fitted RRT+ODT (Stephen Hill), linear sRGB input/output.
    let input=mat3x3<f32>(vec3<f32>(0.59719,0.07600,0.02840),vec3<f32>(0.35458,0.90834,0.13383),vec3<f32>(0.04823,0.01566,0.83777));
    let output=mat3x3<f32>(vec3<f32>(1.60475,-0.10208,-0.00327),vec3<f32>(-0.53108,1.10813,-0.07276),vec3<f32>(-0.07367,-0.00605,1.07602));
    let v=input*c;
    let a=v*(v+0.0245786)-0.000090537;
    let b=v*(0.983729*v+0.4329510)+0.238081;
    return clamp(output*(a/b),vec3<f32>(0.),vec3<f32>(1.));
}
@fragment fn fs(i:V)->@location(0)vec4<f32> {
    let p=i.uv;let texel=1./f.screen.xy;
    let pixel=textureSampleLevel(scene,samp,p,0.);
    // Output premultiplied transparent background only. Opaque geometry, including
    // the separately classified water surface, keeps its original RGB and alpha.
    if f.presentation.z>.5 && pixel.a<.5 { return vec4<f32>(0.); }
    let ndata=textureSampleLevel(geo,samp,p,0.);
    let d=depth(ndata);
    let direct=ray(p);
    let day=daylight(f.sun.z);
    // Exposure rises slowly as the sun lowers; luminance at night still stays night-like.
    let exposure=mix(2.1,1.12,day)*(1.0+0.16*day*(1.0-smoothstep(0.05,0.45,f.sun.z)));
    var color=hdr(pixel.rgb);
    let normal=oct_decode(ndata.rg);
    let at=direct*d;
    let sky_aa=background(direct,f.sun.xyz,0.);
    let radius=clamp(d*0.008,1.3,3.7);
    let ao_pixels=clamp(930.*radius/max(1.0,d),2.4,17.0);
    let glow_cut=mix(0.85,1.85,day);
    var ao=0.;var bloom=vec3<f32>(0.);var aa=vec3<f32>(0.);var contrast=0.;
    for(var j=0u;j<8u;j++){
        let t=f32(j)*.78539816;
        let v=vec2<f32>(cos(t),sin(t))*texel;
        let step=select(0.55,1.0,(j&1u)!=0u);
        let uv=clamp(p+v*ao_pixels*step,vec2<f32>(0.),vec2<f32>(1.));
        let nearby=depth(textureSampleLevel(geo,samp,uv,0.));
        let delta=ray(uv)*nearby-at;
        let distance=length(delta);
        let front=dot(normal,delta)/max(distance,0.001);
        ao+=smoothstep(0.045,0.67,front)*(1.0-smoothstep(radius*0.52,radius*1.4,distance));
        let halo=hdr(textureSampleLevel(scene,samp,p+v*select(2.5,5.5,(j&1u)!=0u),0.).rgb);
        bloom+=max(halo-vec3<f32>(glow_cut),vec3<f32>(0.));
        let neighbor=textureSampleLevel(scene,samp,p+v,0.);
        let sample_color=select(sky_aa,hdr(neighbor.rgb),neighbor.a>=.5);
        aa+=sample_color;contrast=max(contrast,abs(luma(sample_color)-luma(color)));
    }
    if pixel.a<.5 {
        color=background(direct,f.sun.xyz,1.0);
    } else {
        if pixel.a<0.89 {
            let refl=reflect(direct,normal);
            let water=pixel.a<0.68;
            let fres=surface_fresnel(dot(-direct,normal),water);
            let origin=f.eye.xyz+at;
            if water && f.water.y>.5 && abs(origin.z-f.water.x)<.035+d*.00055 {
                // Average the unresolved angular spectrum, not the encoded depth. Keep
                // a recognizable reflected silhouette at coarse screen footprints.
                let mirror_ray=normalize(mix(reflect(direct,vec3<f32>(0.,0.,1.)),refl,.57));
                let hit=water_mirror(origin,mirror_ray,d);
                let sky=reflected_sky(refl,f.sun.xyz);
                color=max(color+(hit.rgb-sky)*hit.a*fres,vec3<f32>(0.));
            } else {
                let hit=screen_reflection(origin,refl,normal,clamp(d*0.004,0.7,3.0));
                let strength=clamp(fres*hit.a,0.,0.8);
                color=mix(color,hit.rgb,strength);
            }
        }
        color=mix(color,aa*.125,.23*smoothstep(.055,.34,contrast));
        color*=1.0-select(0.72,0.19,pixel.a<.68)*ao*.125;
        let direction_density=mix(0.00018,0.00069,exp(-abs(direct.z)*5.0));
        let transmittance=exp(-d*direction_density);
        color=mix(haze_radiance(direct,f.sun.xyz),color,transmittance);
    }
    color+=bloom*0.032;
    let mapped=aces(color*exposure);
    var out=mapped;
    if f.screen.w>.5 {
        out=select(mapped*12.92,1.055*pow(mapped,vec3<f32>(1./2.4))-.055,mapped>vec3<f32>(.0031308));
    }
    return vec4<f32>(out,1.);
}
