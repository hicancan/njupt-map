struct Frame {
    vp:mat4x4<f32>, inv:mat4x4<f32>, near_light:mat4x4<f32>, far_light:mat4x4<f32>,
    reflected_vp:mat4x4<f32>,
    eye:vec4<f32>, sun:vec4<f32>, screen:vec4<f32>, view:vec4<f32>, cascade:vec4<f32>,
    shadow_texel_m:vec4<f32>, water:vec4<f32>, presentation:vec4<f32>,
}
