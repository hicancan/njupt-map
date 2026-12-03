use campus_render::scene::{sun, Camera, Manifest, Scene, Span};
use flate2::{write::DeflateEncoder, Compression};
use glam::Vec3;
use serde_json::json;
use std::io::{Cursor, Write};

fn compress(raw: &[u8]) -> Vec<u8> {
    let mut writer = DeflateEncoder::new(Vec::new(), Compression::best());
    writer.write_all(raw).unwrap();
    writer.finish().unwrap()
}
// Two triangles with distinct materials / IDs permit testing which instance survived streaming.
fn section(meshes: &[(bool, i16)], instances: &[(u16, u16, u16, u16, f32)]) -> Vec<u8> {
    let mut v = Vec::from(*b"NJTS");
    for n in [
        meshes.len(),
        instances.len(),
        meshes.len() * 3,
        meshes.len() * 3,
        0,
        0,
        0,
    ] {
        v.extend((n as u32).to_le_bytes());
    }
    for (j, (palette, _)) in meshes.iter().enumerate() {
        for n in [j * 3, 3, j * 3, 3] {
            v.extend((n as u32).to_le_bytes());
        }
        v.extend(1f32.to_le_bytes());
        v.extend(0u16.to_le_bytes());
        v.extend((*palette as u16).to_le_bytes());
    }
    for &(_, z) in meshes {
        for &[x, y] in &[[-1i16, -1], [1, -1], [0, 1]] {
            for comp in [x, y, z] {
                v.extend(comp.to_le_bytes());
            }
            v.extend([0, 0, 127, 255]);
            v.extend([0; 6]);
        }
    }
    for _ in meshes {
        for i in [0u32, 1, 2] {
            v.extend(i.to_le_bytes());
        }
    }
    for &(mesh, bld, room, flags, dx) in instances {
        for p in [dx, 0., 0.] {
            v.extend(p.to_le_bytes());
        }
        for q in [0i16, 0, 0, 32767] {
            v.extend(q.to_le_bytes());
        }
        for val in [mesh, bld, room, flags] {
            v.extend(val.to_le_bytes());
        }
        v.extend([0; 4]);
    }
    v
}
fn fixture() -> (serde_json::Value, Vec<u8>, Vec<u8>, Vec<u8>) {
    let e = section(&[(false, 0)], &[(1, 0, 65535, 1, 0.), (1, 1, 65535, 1, 5.)]);
    let p = section(&[(true, 2)], &[]);
    let c = section(&[(false, 1)], &[(1, 0, 65535, 0, 0.), (0, 0, 0, 0, 0.)]);
    let [we, wp, wc] = [&e, &p, &c].map(|raw| compress(raw).len());
    let m = json!({"format":"njupt-twin/2","pack":"twin.pack","eager":{"offset":0,"length":we,"raw_length":e.len()},
        "palette":{"offset":we,"length":wp,"raw_length":p.len(),"count":1},
        "chunks":[{"id":"0_0","bounds":[-3,-3,3,3],"offset":we+wp,"length":wc,"raw_length":c.len(),"buildings":[0]}],
        "buildings":["A","B"],"rooms":["A-101"],
        "materials":[{"base_color":"#eeeeee","roughness":0.3,"metallic":0,"pattern":{"kind":"plain"},"emission":"room"}]});
    (m, e, p, c)
}
fn setup() -> (Scene, Vec<u8>) {
    let (m, e, p, c) = fixture();
    let mut scene = Scene::new(&m.to_string(), &e).unwrap();
    scene.set_palette(&p).unwrap();
    (scene, c)
}
#[test]
fn eager_has_no_palette_and_detail_is_atomic() {
    let (m, e, p, c) = fixture();
    let mut s = Scene::new(&m.to_string(), &e).unwrap();
    assert_eq!(s.bake().i.len(), 6);
    assert!(!s.has_palette());
    assert!(s.add(0, &c).is_err());
    let mut unflagged = p.clone();
    unflagged[54] = 0;
    assert!(s.set_palette(&unflagged).is_err());
    let mut wrong_count = m.clone();
    wrong_count["palette"]["count"] = json!(0);
    let ee = section(&[(false, 0)], &[(0, 0, 65535, 1, 0.), (0, 1, 65535, 1, 5.)]);
    let mut bad = Scene::new(&wrong_count.to_string(), &ee).unwrap();
    assert!(bad.set_palette(&p).is_err());
    let referenced = section(&[(false, 0)], &[(0, 0, 65535, 1, 0.), (1, 1, 65535, 1, 5.)]);
    assert!(Scene::new(&m.to_string(), &referenced).is_err());
    let misplaced = section(&[(true, 0)], &[(1, 0, 65535, 1, 0.), (1, 1, 65535, 1, 5.)]);
    assert!(Scene::new(&m.to_string(), &misplaced).is_err());
    s.set_palette(&p).unwrap();
    let dangling = section(&[(false, 1)], &[(2, 0, 65535, 0, 0.), (0, 0, 0, 0, 0.)]);
    assert!(s.add(0, &dangling).is_err());
    assert_eq!(s.bake().i.len(), 6);
    s.add(0, &c).unwrap();
    let total = s.bake().i.len();
    assert_eq!(
        s.bake_section(None).i.len() + s.bake_section(Some(0)).i.len(),
        total
    );
}
#[test]
fn ranks_all_chunks_by_default_eye_with_stable_ties() {
    let (mut m, e, _, _) = fixture();
    let src = m["chunks"][0].clone();
    m["chunks"] = json!([]);
    for (j, bounds) in [
        [-20, -60, 0, -40],
        [-48, -713, -32, -697],
        [-44, -709, -36, -701],
        [-50, -670, -30, -650],
    ]
    .into_iter()
    .enumerate()
    {
        let mut v = src.clone();
        v["id"] = json!(j.to_string());
        v["bounds"] = json!(bounds);
        v["offset"] =
            json!(src["offset"].as_u64().unwrap() + j as u64 * src["length"].as_u64().unwrap());
        m["chunks"].as_array_mut().unwrap().push(v);
    }
    let s = Scene::new(&m.to_string(), &e).unwrap();
    assert_eq!(s.priority(), &[1, 2, 3, 0]);
    let visible = s.visible(&crate_camera());
    let expected: Vec<_> = s
        .priority()
        .iter()
        .copied()
        .filter(|id| visible.contains(id))
        .collect();
    assert_eq!(visible, expected);
}
fn crate_camera() -> Camera {
    campus_render::orbit(0., 960, 540)
}
#[test]
fn lod_removes_only_replaced_building_after_validation() {
    let (mut s, c) = setup();
    assert!(s.add(0, &c[..c.len() - 1]).is_err());
    assert_eq!(s.bake().i.len(), 6);
    s.add(0, &c).unwrap();
    s.add(0, &c).unwrap();
    let g = s.bake();
    assert_eq!(g.i.len(), 9);
    assert_eq!(g.v.iter().filter(|v| v.position[2] == 0.).count(), 3);
    assert_eq!(g.v.iter().filter(|v| v.position[2] == 2.).count(), 3);
}
#[test]
fn lit_rooms_do_not_light_neighbor() {
    let (mut s, c) = setup();
    s.add(0, &c).unwrap();
    assert!(s.set_lights(&[4]).is_err());
    s.set_lights(&[0]).unwrap();
    let g = s.bake();
    assert_eq!(g.v.iter().filter(|v| v.light > 0.).count(), 3);
}
#[test]
fn actual_mesh_picking_and_visibility() {
    let (mut s, c) = setup();
    let cam = Camera::looking(Vec3::new(0., -4., 10.), Vec3::ZERO, 960, 540);
    assert_eq!(s.visible(&cam), vec![0]);
    s.add(0, &c).unwrap();
    assert!(s.visible(&cam).is_empty());
    assert_eq!(s.bake().pick(&cam, 0.5, 0.5), Some(0));
    assert_eq!(s.bake().pick(&cam, 0., 0.), None);
}
#[test]
fn local_and_utc_instant_match() {
    let morning = sun("2026-06-21T09:00:00+08:00").unwrap();
    assert!(morning.x > 0. && morning.z > 0.);
    assert!(morning.abs_diff_eq(sun("2026-06-21T01:00:00Z").unwrap(), 1e-5));
    assert!(sun("2026-06-21T23:00:00").unwrap().z < 0.);
}

#[test]
fn a_tagged_authored_crown_becomes_one_compact_instance() {
    let (mut m, e, mut p, c) = fixture();
    m["materials"][0]["pattern"]["kind"] = json!("foliage");
    // Make the palette mesh genuinely volumetric in its authored vertex envelope.
    p[56 + 4..56 + 6].copy_from_slice(&(-1i16).to_le_bytes());
    p[56 + 16 + 4..56 + 16 + 6].copy_from_slice(&1i16.to_le_bytes());
    // Remove building/room identity only from the shared foliage instance.
    let mut c = c;
    let last = c.len() - 32;
    c[last + 22..last + 26].fill(255);
    let mut s = Scene::new(&m.to_string(), &e).unwrap();
    s.set_palette(&p).unwrap();
    s.add(0, &c).unwrap();
    let legacy = s.bake_section(Some(0)).budget();
    let new = s.bake_view(Some(0), true);
    assert_eq!(new.crowns.len(), 1);
    assert_eq!(new.i.len(), 3);
    assert_eq!(new.budget().crown_instance_bytes, 48);
    assert_eq!(new.budget().legacy_total(), legacy.total());
    assert!(new.budget().total() < legacy.total());
}
#[test]
fn horizontal_water_is_discovered_and_mirror_fixes_the_waterline() {
    use glam::Mat4;
    let (mut m, mut e, _, _) = fixture();
    m["materials"][0]["pattern"]["kind"] = json!("water");
    let local_x = 56 + 16;
    e[local_x..local_x + 2].copy_from_slice(&3i16.to_le_bytes());
    let first = e.len() - 64;
    for shift in [0, 32] {
        e[first + shift + 8..first + shift + 12].copy_from_slice(&(-0.5f32).to_le_bytes());
    }
    let s = Scene::new(&m.to_string(), &e).unwrap();
    let w = s.reflection_plane().unwrap();
    assert_eq!(w.level, -0.5);
    let mirror = w.view_projection(Mat4::IDENTITY);
    let p = Vec3::new(3., 2., -0.5);
    assert_eq!(mirror.transform_point3(p), p);
    assert_eq!(mirror.transform_point3(p + Vec3::Z * 3.), p - Vec3::Z * 3.);
}

#[test]
fn room_state_and_highlight_touch_only_affected_geometry() {
    let (mut s, c) = setup();
    s.add(0, &c).unwrap();
    let baseline = s.appearance.clone();
    assert!(s.set_room_states(&[0, 12], &[1, 2]).is_err());
    assert!(!s.section_appearance_changed(Some(0), &baseline));
    for (mode, code) in [(1, 1.), (2, -1.), (3, -2.)] {
        s.set_room_states(&[0], &[mode]).unwrap();
        assert!(!s.section_appearance_changed(None, &baseline));
        assert!(s.section_appearance_changed(Some(0), &baseline));
        assert_eq!(s.bake().v.iter().filter(|v| v.light == code).count(), 3);
    }
    s.set_highlight(1, 0).unwrap(); // Contains a room, so building B stays untouched.
    assert_eq!(s.bake().v.iter().filter(|v| v.light == -10.).count(), 3);
    assert!(!s.section_appearance_changed(None, &baseline));
    s.set_highlight(0, u32::MAX).unwrap();
    assert_eq!(s.bake().v.iter().filter(|v| v.light < -6.).count(), 6);
    s.set_highlight(u32::MAX, u32::MAX).unwrap();
    assert!(!s.bake().v.iter().any(|v| v.light < -6.));
}
#[test]
fn room_pick_uses_nearest_linked_surface_not_room_name_or_footprint() {
    let (mut s, c) = setup();
    let cam = Camera::looking(Vec3::new(0., -0.15, 10.), Vec3::ZERO, 512, 512);
    let hit = s.bake().hit_entity(&cam, 0.5, 0.5).unwrap();
    assert_eq!((hit.building, hit.room), (0, None));
    s.add(0, &c).unwrap();
    let hit = s.bake().hit_entity(&cam, 0.5, 0.5).unwrap();
    assert_eq!((hit.building, hit.room), (0, Some(0)));
    let reverse = Camera::looking(Vec3::new(0., -0.15, -10.), Vec3::ZERO, 512, 512);
    let hit = s.bake().hit_entity(&reverse, 0.5, 0.5).unwrap();
    assert_eq!((hit.building, hit.room), (0, None));
}

#[test]
fn reads_exactly_one_raw_deflate_stream_per_span() {
    let (m, e, p, c) = fixture();
    let model: Manifest = serde_json::from_value(m.clone()).unwrap();
    let wire: Vec<_> = [&e, &p, &c].iter().flat_map(|b| compress(b)).collect();
    assert_eq!(model.pack_size().unwrap(), wire.len() as u64);
    assert_ne!(model.eager.length, model.eager.raw_length);
    assert_eq!(model.eager.read(&mut Cursor::new(&wire)).unwrap(), e);
    assert_eq!(model.palette.span.read(&mut Cursor::new(&wire)).unwrap(), p);
    assert_eq!(
        model.chunks[0].span.read(&mut Cursor::new(&wire)).unwrap(),
        c
    );
    assert!(model.eager.read(&mut Cursor::new(&e[..12])).is_err());
    assert!(Scene::new(&m.to_string(), &wire[..model.eager.length as usize]).is_err());
    let mut old = m.clone();
    old["format"] = json!("njupt-twin/1");
    assert!(Scene::new(&old.to_string(), &e).is_err());
    let mut gap = m.clone();
    gap["palette"]["offset"] = json!(model.eager.length + 1);
    assert!(Scene::new(&gap.to_string(), &e).is_err());
    let mut missing = m.clone();
    missing["palette"]
        .as_object_mut()
        .unwrap()
        .remove("raw_length");
    assert!(Scene::new(&missing.to_string(), &e).is_err());

    let assert_bad = |data: &[u8], size: usize| {
        let span = Span {
            offset: 0,
            length: data.len() as u64,
            raw_length: size as u64,
        };
        assert!(span.read(&mut Cursor::new(data)).is_err());
    };
    let mut one = compress(&e);
    assert_bad(&one, e.len() - 1);
    assert_bad(&one, e.len() + 1);
    assert_bad(&one, 32 * 1024 * 1024 + 1);
    assert_bad(&one[..one.len() - 1], e.len());
    let valid = one.clone();
    one.extend_from_slice(&valid);
    assert_bad(&one, e.len());
    one[0] = 0xff; // invalid last-block type
    assert_bad(&one, e.len());
    let mut zlib = flate2::write::ZlibEncoder::new(Vec::new(), Compression::best());
    zlib.write_all(&e).unwrap();
    assert_bad(&zlib.finish().unwrap(), e.len());
}

#[test]
#[ignore = "set TWIN_PACK_DIR to a compiled v2 campus"]
fn cross_check_compiler_pack() {
    let dir = std::path::PathBuf::from(std::env::var_os("TWIN_PACK_DIR").unwrap());
    let manifest: Manifest =
        serde_json::from_reader(std::fs::File::open(dir.join("manifest.json")).unwrap()).unwrap();
    let total = manifest.pack_size().unwrap();
    let mut pack = std::fs::File::open(dir.join("twin.pack")).unwrap();
    assert_eq!(pack.metadata().unwrap().len(), total);
    let eager = manifest.eager.read(&mut pack).unwrap();
    let mut s = Scene::from_manifest(manifest, &eager).unwrap();
    assert!(!s.bake_section(None).i.is_empty());
    s.set_palette(&s.manifest.palette.span.read(&mut pack).unwrap())
        .unwrap();
    for id in 0..s.manifest.chunks.len() {
        let bytes = s.manifest.chunks[id].span.read(&mut pack).unwrap();
        s.add(id, &bytes).unwrap();
    }
    assert_eq!(s.loaded().count(), s.manifest.chunks.len());
    println!(
        "{} sections, {} wire bytes, {} decoded eager bytes",
        s.loaded().count() + 2,
        total,
        eager.len()
    );
}
