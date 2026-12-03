struct Light{vp:mat4x4<f32>}
@group(0) @binding(0) var<uniform> view:Light;
@vertex fn vs(@location(0)p:vec3<f32>)->@builtin(position)vec4<f32>{return view.vp*vec4<f32>(p,1.);}
