// Seven crossed/leaning canopy cards share one procedural mesh. The original
// local envelope, authored yaw, material and per-tree position stay intact.
struct CrownInput {
    @location(0) center_seed:vec4<f32>, @location(1) half_taper:vec4<f32>,
    @location(2) rotation:vec2<f32>, @location(3) mat:u32, @location(4) drape:f32,
}
struct CrownPoint { p:vec3<f32>, n:vec3<f32>, uv:vec2<f32>, seed:f32 }
fn crown_hash(p:vec2<f32>)->f32 {
    let h=fract(vec3<f32>(p.xyx)*vec3<f32>(0.1031,0.1157,0.1379));
    let v=h+dot(h,h.yzx+19.19);
    return fract((v.x+v.y)*v.z);
}
fn crown_noise(p:vec2<f32>)->f32 {
    let q=floor(p); let f=fract(p); let t=f*f*(3.-2.*f);
    return mix(mix(crown_hash(q),crown_hash(q+vec2<f32>(1.,0.)),t.x),
        mix(crown_hash(q+vec2<f32>(0.,1.)),crown_hash(q+1.),t.x),t.y);
}
fn crown_point(i:CrownInput,vid:u32)->CrownPoint {
    let j=f32(vid/6u); let corner=vid%6u;
    let x=select(-1.,1.,corner==1u||corner==2u||corner==4u);
    let y=select(-1.,1.,corner==2u||corner==4u||corner==5u);
    let a=j*2.399963+i.center_seed.w*.97;
    let ax=vec2<f32>(cos(a),sin(a)); let side=vec2<f32>(-ax.y,ax.x);
    let minor=j>=4.;
    let up=select(0.97,0.74,minor);
    let z=y*up+select(-.018,.18-0.051*(j-4.),minor);
    let profile=clamp(1.-i.half_taper.w*y,0.53,1.11);
    let span=select(.93,.69,minor)*profile;
    let lean=select(.23,.60,minor)*y;
    let off=select((fract(j*.3819)-.5)*.23,.22,minor);
    let xy=(ax*x*span+side*(lean+off))*i.half_taper.xy;
    let r=i.rotation;let rot=vec2<f32>(r.x*xy.x-r.y*xy.y,r.y*xy.x+r.x*xy.y);
    // An outward canopy normal, not a flat card normal, avoids cross-shaped shading.
    let local=normalize(vec3<f32>(xy/max(i.half_taper.xy,vec2<f32>(0.01))*.61,z*.84+.18));
    let n=vec3<f32>(r.x*local.x-r.y*local.y,r.y*local.x+r.x*local.y,local.z);
    return CrownPoint(i.center_seed.xyz+vec3<f32>(rot,z*i.half_taper.z),n,vec2<f32>(x,y),
        fract(i.center_seed.w+j*.618)*.999+select(0.,1.,i.drape>.28));
}
fn crown_coverage(uv:vec2<f32>,shape:f32)->f32 {
    let seed=fract(shape); let drape=floor(shape)*.5;
    let w=uv*vec2<f32>(1.,1.15)+vec2<f32>(seed*8.4,seed*15.7);
    let body=dot(uv*vec2<f32>(1.08,1.04),uv*vec2<f32>(1.08,1.04));
    let lobes=crown_noise(w*3.5);
    let lobes2=crown_noise(w*vec2<f32>(8.+drape*7.,6.-drape*2.5));
    let contour=body+(lobes-.52)*.43+(lobes2-.46)*.18;
    let inner=.72-.49*body+(.58*lobes+.42*lobes2-.50)*.83;
    return min(1.-contour,inner-.23);
}
