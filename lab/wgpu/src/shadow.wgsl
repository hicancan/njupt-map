struct Light{vp:mat4x4<f32>, presentation:vec4<f32>}
@group(0) @binding(0) var<uniform> view:Light;
@vertex fn vs(@location(0)p:vec3<f32>,@location(6)building:u32)->@builtin(position)vec4<f32>{
    return view.vp*vec4<f32>(building_position(p,building,view.presentation.x),1.);
}
struct ShadowCrown { @builtin(position) clip:vec4<f32>, @location(0) uv:vec2<f32>,
                     @location(1) @interpolate(flat) seed:f32 }
@vertex fn vs_crown(i:CrownInput,@builtin(vertex_index) vid:u32)->ShadowCrown {
    let c=crown_point(i,vid);
    return ShadowCrown(view.vp*vec4<f32>(c.p,1.),c.uv,c.seed);
}
@fragment fn fs_crown(i:ShadowCrown) {
    if crown_coverage(i.uv,i.seed)<-0.025 {discard;}
}
