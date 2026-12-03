// Explicit renderer metadata carried independently of material/room IDs.
fn ground_material_key(building_bits:u32)->u32 { return building_bits >> 25u; }
fn base_metres(building_bits:u32)->f32 { return f32(i32(building_bits << 7u) >> 7u)*0.001; }
fn building_position(p:vec3<f32>,building_bits:u32,flatten:f32)->vec3<f32> {
    if ground_material_key(building_bits)==0u || flatten==1. { return p; }
    let base=base_metres(building_bits);
    return vec3<f32>(p.xy,base+(p.z-base)*flatten);
}
fn building_normal(n:vec3<f32>,building_bits:u32,flatten:f32)->vec3<f32> {
    if ground_material_key(building_bits)==0u || flatten==1. { return n; }
    // Inverse transpose of the height-only transform, with a stable zero limit.
    return normalize(vec3<f32>(n.xy*max(flatten,0.0001),n.z));
}
