struct Frame {vp:mat4x4<f32>,inv:mat4x4<f32>,near_light:mat4x4<f32>,far_light:mat4x4<f32>,eye:vec4<f32>,sun:vec4<f32>,screen:vec4<f32>}
@group(0) @binding(0) var<uniform> f:Frame;
@group(0) @binding(1) var scene:texture_2d<f32>;
@group(0) @binding(2) var geo:texture_2d<f32>;
@group(0) @binding(3) var samp:sampler;
struct V {@builtin(position)p:vec4<f32>,@location(0) uv:vec2<f32>}
@vertex fn vs(@builtin(vertex_index)i:u32)->V{let xy=vec2<f32>(f32((i<<1u)&2u),f32(i&2u));var o:V;o.p=vec4<f32>(xy*2.-1.,0.,1.);o.uv=vec2<f32>(xy.x,1.-xy.y);return o;}
fn depth(q:vec2<f32>)->f32{let s=textureSampleLevel(geo,samp,q,0.);return exp2((s.b*255.*256.+s.a*255.)/65534.*13.)-1.;}
fn hdr(uv:vec2<f32>)->vec3<f32>{let s=textureSampleLevel(scene,samp,uv,0.).rgb;return s/max(1.-s,vec3<f32>(.001));}
fn sky(uv:vec2<f32>)->vec3<f32>{let w=f.inv*vec4<f32>(2.*uv.x-1.,1.-2.*uv.y,1,1);let d=normalize(w.xyz/w.w-f.eye.xyz);let day=smoothstep(-.10,.12,f.sun.z);let t=pow(max(0.,d.z),.44);
 let h=mix(vec3<f32>(.015,.021,.043),vec3<f32>(.81,.86,.89),day);let zen=mix(vec3<f32>(.004,.010,.027),vec3<f32>(.15,.40,.75),day);
 return mix(h,zen,t)+vec3<f32>(1.,.76,.47)*pow(max(dot(d,f.sun.xyz),0.),640.)*2.5*day;}
fn luma(c:vec3<f32>)->f32{return dot(c,vec3<f32>(.2126,.7152,.0722));}
@fragment fn fs(i:V)->@location(0)vec4<f32>{
 let p=i.uv;let ts=1./f.screen.xy;let pix=textureSampleLevel(scene,samp,p,0.);let z=depth(p);
 var c=hdr(p);var occ=0.;var bloom=vec3<f32>(0.);var aa=vec3<f32>(0.);var lum=0.;
 for(var j=0u;j<8u;j++){let a=f32(j)*.78539816;let d=vec2<f32>(cos(a),sin(a));let dz=z-depth(p+d*ts*clamp(300./max(z,1.),2.,9.));occ+=smoothstep(.12,.7,dz)*(1.-smoothstep(1.8,5.,dz));let k=hdr(p+d*ts*3.);bloom+=max(k-vec3<f32>(1.5),vec3<f32>(0.));let near=hdr(p+d*ts);aa+=near;lum=max(lum,abs(luma(near)-luma(c)));}
 c=mix(c,aa*.125,.30*smoothstep(.09,.65,lum));c*=1.-.32*occ*.125;
 if pix.a<.5{c=sky(p);}else{c=mix(c,sky(p),1.-exp(-z*.00014));}c+=bloom*.035;
 let mapped=clamp((c*(2.51*c+.03))/(c*(2.43*c+.59)+.14),vec3<f32>(0.),vec3<f32>(1.));var out=mapped;if f.screen.w>.5 {out=select(mapped*12.92,1.055*pow(mapped,vec3<f32>(1./2.4))-.055,mapped>vec3<f32>(.0031308));}return vec4<f32>(out,1.);
}
