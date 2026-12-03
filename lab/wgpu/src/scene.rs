//! NJTS streaming scene. Nothing here knows about the map author's source layers.
use crate::look::{Crown, CrownShape, GeometryBudget, WaterPlane};
use anyhow::{anyhow, bail, ensure, Context, Result};
use bytemuck::{Pod, Zeroable};
use glam::{Mat4, Quat, Vec3, Vec4};
use serde::Deserialize;
use std::collections::{BTreeMap, HashSet};

const SECTION_LIMIT: u64 = 32 * 1024 * 1024;

#[derive(Clone, Deserialize)]
pub struct Span {
    pub offset: u64,
    pub length: u64,
    pub raw_length: u64,
}
impl Span {
    fn end(&self) -> Result<u64> {
        ensure!(
            (2..=SECTION_LIMIT).contains(&self.length)
                && (32..=SECTION_LIMIT).contains(&self.raw_length),
            "invalid section lengths at {}",
            self.offset
        );
        self.offset
            .checked_add(self.length)
            .context("pack span overflow")
    }

    #[cfg(not(target_arch = "wasm32"))]
    pub fn read(
        &self,
        source: &mut (impl std::io::Read + std::io::Seek + ?Sized),
    ) -> Result<Vec<u8>> {
        use flate2::{Decompress, FlushDecompress, Status};
        use std::io::SeekFrom;

        self.end()?;
        source.seek(SeekFrom::Start(self.offset))?;
        let mut wire = vec![0; self.length as usize];
        source
            .read_exact(&mut wire)
            .context("short compressed pack segment")?;
        // One extra byte distinguishes output overflow from an end marker after
        // exactly raw_length bytes. Require StreamEnd even at the exact size.
        let mut raw = vec![0; self.raw_length as usize + 1];
        let mut decoder = Decompress::new(false);
        let status = decoder
            .decompress(&wire, &mut raw, FlushDecompress::Finish)
            .with_context(|| format!("invalid raw deflate segment at {}", self.offset))?;
        ensure!(
            status == Status::StreamEnd
                && decoder.total_in() == self.length
                && decoder.total_out() == self.raw_length,
            "raw deflate input or decoded size mismatch at {}",
            self.offset
        );
        raw.truncate(self.raw_length as usize);
        Ok(raw)
    }
}
#[derive(Clone, Deserialize)]
pub struct Palette {
    pub count: usize,
    #[serde(flatten)]
    pub span: Span,
}
#[derive(Clone, Deserialize)]
pub struct Chunk {
    pub id: String,
    pub bounds: [f32; 4],
    pub buildings: Vec<u16>,
    #[serde(flatten)]
    pub span: Span,
}
#[derive(Deserialize)]
pub struct Manifest {
    pub format: String,
    pub pack: String,
    pub eager: Span,
    pub palette: Palette,
    pub chunks: Vec<Chunk>,
    pub buildings: Vec<String>,
    pub rooms: Vec<String>,
    pub materials: Vec<Material>,
}
impl Manifest {
    pub fn pack_size(&self) -> Result<u64> {
        ensure!(
            self.format == "njupt-twin/2" && self.pack == "twin.pack" && self.materials.len() <= 64,
            "unsupported scene manifest, expected njupt-twin/2"
        );
        ensure!(self.eager.offset == 0, "invalid eager descriptor");
        ensure!(
            self.palette.span.offset == self.eager.end()? && self.palette.count <= 65_536,
            "invalid palette descriptor"
        );
        let mut end = self.palette.span.end()?;
        for c in &self.chunks {
            ensure!(
                c.span.offset == end
                    && c.buildings
                        .iter()
                        .all(|&b| (b as usize) < self.buildings.len())
                    && c.bounds.iter().all(|v| v.is_finite())
                    && c.bounds[0] <= c.bounds[2]
                    && c.bounds[1] <= c.bounds[3],
                "invalid chunk descriptor"
            );
            end = c.span.end()?;
        }
        Ok(end)
    }
}
#[derive(Deserialize)]
pub struct Material {
    pub base_color: String,
    pub metallic: f32,
    pub roughness: f32,
    pub pattern: Pattern,
    pub emission: Option<String>,
}
#[derive(Deserialize)]
pub struct Pattern {
    #[serde(default)]
    pub kind: String,
    pub size_m: Option<[f32; 2]>,
    pub joint_m: Option<f32>,
    pub joint_color: Option<String>,
    pub variation: Option<f32>,
}
#[derive(Clone, Deserialize, serde::Serialize)]
pub struct Camera {
    pub position: [f32; 3],
    pub quaternion: [f32; 4],
    pub fov_v_deg: f32,
    pub width: u32,
    pub height: u32,
}
impl Camera {
    pub fn check(&self) -> Result<()> {
        ensure!(
            self.width > 0
                && self.height > 0
                && self.width <= 16384
                && self.height <= 16384
                && self.fov_v_deg > 1.
                && self.fov_v_deg < 179.
                && self
                    .position
                    .iter()
                    .chain(&self.quaternion)
                    .all(|x| x.is_finite())
                && Quat::from_array(self.quaternion).length_squared() > 0.0001,
            "invalid camera"
        );
        Ok(())
    }
    pub fn vp(&self) -> Mat4 {
        Mat4::perspective_rh(
            self.fov_v_deg.to_radians(),
            self.width as f32 / self.height as f32,
            0.5,
            6000.,
        ) * Mat4::from_rotation_translation(
            Quat::from_array(self.quaternion).normalize(),
            self.position.into(),
        )
        .inverse()
    }
    pub fn looking(eye: Vec3, at: Vec3, w: u32, h: u32) -> Self {
        Self {
            position: eye.to_array(),
            quaternion: Quat::from_mat4(&Mat4::look_at_rh(eye, at, Vec3::Z).inverse())
                .normalize()
                .to_array(),
            fov_v_deg: 50.,
            width: w,
            height: h,
        }
    }
}
// Conservative homogeneous clip test. Bounds on baked batches include all overhangs.
pub fn intersects(vp: Mat4, min: Vec3, max: Vec3) -> bool {
    let mut mask = 0x3f;
    for x in [min.x, max.x] {
        for y in [min.y, max.y] {
            for z in [min.z, max.z] {
                let p = vp * Vec4::new(x, y, z, 1.);
                let bits = [
                    p.x < -p.w,
                    p.x > p.w,
                    p.y < -p.w,
                    p.y > p.w,
                    p.z < 0.,
                    p.z > p.w,
                ]
                .iter()
                .enumerate()
                .fold(0, |a, (i, v)| a | ((*v as u8) << i));
                mask &= bits;
            }
        }
    }
    mask == 0
}
#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
pub struct Vertex {
    pub position: [f32; 3],
    pub normal: [f32; 3],
    pub uv: [f32; 2],
    pub ao: f32,
    pub material: u32,
    pub light: f32,
}
#[derive(Clone)]
struct Mesh {
    verts: Vec<Vertex>,
    idx: Vec<u32>,
    palette: bool,
    crown: Option<CrownShape>,
}
struct Instance {
    pos: Vec3,
    q: Quat,
    mesh: usize,
    building: u16,
    room: u16,
    coarse: bool,
}
struct Section {
    meshes: Vec<Mesh>,
    instances: Vec<Instance>,
}
fn ui(b: &[u8], i: usize) -> u32 {
    u32::from_le_bytes(b[i..i + 4].try_into().unwrap())
}
fn us(b: &[u8], i: usize) -> u16 {
    u16::from_le_bytes(b[i..i + 2].try_into().unwrap())
}
fn f(b: &[u8], i: usize) -> f32 {
    f32::from_bits(ui(b, i))
}
impl Section {
    fn parse(b: &[u8], mats: &[Material]) -> Result<Self> {
        ensure!(b.len() >= 32 && &b[..4] == b"NJTS", "invalid NJTS header");
        let [m, n, v, k] = [4, 8, 12, 16].map(|i| ui(b, i) as usize);
        ensure!(
            32u64 + 24 * m as u64 + 16 * v as u64 + 4 * k as u64 + 32 * n as u64 == b.len() as u64,
            "invalid NJTS section length"
        );
        let vs = 32 + 24 * m;
        let ks = vs + 16 * v;
        let ns = ks + 4 * k;
        let mut meshes = Vec::with_capacity(m);
        for j in 0..m {
            let h = 32 + 24 * j;
            let [a, c, d, e] = [h, h + 4, h + 8, h + 12].map(|i| ui(b, i) as usize);
            let scale = f(b, h + 16);
            let material = us(b, h + 20) as u32;
            ensure!(
                a <= v
                    && c <= v - a
                    && d <= k
                    && e <= k - d
                    && e % 3 == 0
                    && (material as usize) < mats.len()
                    && scale.is_finite(),
                "bad NJTS mesh {j}"
            );
            let mut verts = Vec::with_capacity(c);
            for vi in a..a + c {
                let p = vs + 16 * vi;
                let si = |i| us(b, p + i) as i16 as f32;
                verts.push(Vertex {
                    position: [si(0) * scale, si(2) * scale, si(4) * scale],
                    normal: [6, 7, 8].map(|i| (b[p + i] as i8 as f32 / 127.).max(-1.)),
                    uv: [si(10) / 64., si(12) / 64.],
                    ao: b[p + 9] as f32 / 255.,
                    material,
                    light: 0.,
                });
            }
            let mut idx = Vec::with_capacity(e);
            for ii in d..d + e {
                let val = ui(b, ks + ii * 4);
                ensure!((val as usize) < c, "invalid index");
                idx.push(val);
            }
            let palette = us(b, h + 22) & 1 != 0;
            let crown = if palette && mats[material as usize].pattern.kind == "foliage" {
                CrownShape::read(&verts)
            } else {
                None
            };
            meshes.push(Mesh {
                verts,
                idx,
                palette,
                crown,
            });
        }
        let mut instances = Vec::with_capacity(n);
        for j in 0..n {
            let i = ns + 32 * j;
            let pos = Vec3::new(f(b, i), f(b, i + 4), f(b, i + 8));
            let q = Quat::from_array([12, 14, 16, 18].map(|p| us(b, i + p) as i16 as f32 / 32767.));
            ensure!(
                pos.is_finite() && q.length_squared() > 0.0001,
                "invalid instance transform"
            );
            instances.push(Instance {
                pos,
                q: q.normalize(),
                mesh: us(b, i + 20) as usize,
                building: us(b, i + 22),
                room: us(b, i + 24),
                coarse: us(b, i + 26) & 1 != 0,
            });
        }
        Ok(Self { meshes, instances })
    }
}
const NO_ID: u16 = u16::MAX;

/// Part of appearance that is baked into the existing vertex data.
#[derive(Clone, Default, PartialEq, Eq)]
pub struct RoomAppearance {
    states: BTreeMap<u16, u8>,
    highlight: Option<Highlight>,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Highlight {
    Building(u16),
    Room(u16),
}

impl RoomAppearance {
    fn vertex_code(&self, instance: &Instance) -> f32 {
        // Positive codes above 1 are reserved for renderer geometry metadata.
        let mode = match self.states.get(&instance.room) {
            Some(1) => 1.,
            Some(2) => -1.,
            Some(3) => -2.,
            _ => 0.,
        };
        let highlighted = match self.highlight {
            Some(Highlight::Room(id)) => instance.room == id,
            Some(Highlight::Building(id)) => instance.building == id,
            None => false,
        };
        if highlighted {
            mode - 8.
        } else {
            mode
        }
    }
}

#[derive(Clone, Copy)]
pub struct EntityHit {
    pub building: u16,
    pub room: Option<u16>,
    pub distance: f32,
}

pub struct Scene {
    pub manifest: Manifest,
    eager: Section,
    palette: Option<Vec<Mesh>>,
    priority: Vec<usize>,
    sections: BTreeMap<usize, Section>,
    hidden: HashSet<u16>,
    pub appearance: RoomAppearance,
}
#[derive(Default)]
pub struct Geometry {
    pub crowns: Vec<Crown>,
    pub crown_bounds: Option<(Vec3, Vec3)>,
    pub legacy_foliage_bytes: usize,
    pub bounds: Option<(Vec3, Vec3)>,
    pub v: Vec<Vertex>,
    pub i: Vec<u32>,
    pick: Vec<(u16, u16, usize, usize, Vec3, Vec3)>,
}
impl Scene {
    pub fn new(json: &str, b: &[u8]) -> Result<Self> {
        Self::from_manifest(serde_json::from_str(json)?, b)
    }
    pub fn from_manifest(manifest: Manifest, b: &[u8]) -> Result<Self> {
        manifest.pack_size()?;
        ensure!(
            manifest.eager.raw_length == b.len() as u64,
            "decoded eager size mismatch"
        );
        let eager = Section::parse(b, &manifest.materials)?;
        // Rank every manifest chunk once. Camera motion only changes eligibility.
        let [x, y, _] = crate::orbit(0., 960, 540).position;
        let mut priority: Vec<_> = (0..manifest.chunks.len()).collect();
        let distance = |i: usize| {
            let [l, b, r, t] = manifest.chunks[i].bounds;
            ((l + r) * 0.5 - x).powi(2) + ((b + t) * 0.5 - y).powi(2)
        };
        priority.sort_by(|&a, &b| distance(a).total_cmp(&distance(b)).then(a.cmp(&b)));
        let s = Self {
            manifest,
            eager,
            palette: None,
            priority,
            sections: BTreeMap::new(),
            hidden: HashSet::new(),
            appearance: RoomAppearance::default(),
        };
        s.validate(&s.eager, true)?;
        Ok(s)
    }
    fn validate(&self, s: &Section, eager: bool) -> Result<()> {
        let p = self.manifest.palette.count;
        ensure!(
            s.meshes.len() <= 65_536 - p && !s.meshes.iter().any(|m| m.palette),
            "unexpected palette mesh in local section"
        );
        for i in &s.instances {
            ensure!(
                i.mesh < p + s.meshes.len() && (!eager || i.mesh >= p),
                "bad mesh reference"
            );
            ensure!(
                i.building == 65535 || (i.building as usize) < self.manifest.buildings.len(),
                "bad building reference"
            );
            ensure!(
                i.room == 65535 || (i.room as usize) < self.manifest.rooms.len(),
                "bad room reference"
            );
        }
        Ok(())
    }
    pub fn has_palette(&self) -> bool {
        self.palette.is_some()
    }
    pub fn set_palette(&mut self, bytes: &[u8]) -> Result<()> {
        ensure!(!self.has_palette(), "palette already loaded");
        ensure!(
            bytes.len() as u64 == self.manifest.palette.span.raw_length,
            "decoded palette size mismatch"
        );
        let sec = Section::parse(bytes, &self.manifest.materials)?;
        ensure!(
            sec.instances.is_empty()
                && sec.meshes.len() == self.manifest.palette.count
                && sec.meshes.iter().all(|m| m.palette),
            "invalid palette contents"
        );
        self.palette = Some(sec.meshes);
        Ok(())
    }
    pub fn add(&mut self, id: usize, b: &[u8]) -> Result<()> {
        ensure!(self.has_palette(), "load palette before detail");
        if self.sections.contains_key(&id) {
            return Ok(());
        }
        let c = self.manifest.chunks.get(id).context("unknown chunk")?;
        ensure!(
            b.len() as u64 == c.span.raw_length,
            "decoded chunk size mismatch"
        );
        let sec = Section::parse(b, &self.manifest.materials)?;
        self.validate(&sec, false)?;
        self.hidden.extend(c.buildings.iter().copied());
        self.sections.insert(id, sec);
        Ok(())
    }
    pub fn visible(&self, cam: &Camera) -> Vec<usize> {
        let vp = cam.vp();
        self.priority
            .iter()
            .copied()
            .filter(|j| {
                let [x0, y0, x1, y1] = self.manifest.chunks[*j].bounds;
                !self.sections.contains_key(j)
                    && intersects(vp, Vec3::new(x0, y0, -2.), Vec3::new(x1, y1, 150.))
            })
            .collect()
    }
    pub fn priority(&self) -> &[usize] {
        &self.priority
    }
    pub fn loaded(&self) -> impl Iterator<Item = usize> + '_ {
        self.sections.keys().copied()
    }
    pub fn hidden_count(&self) -> usize {
        self.hidden.len()
    }
    pub fn reflection_plane(&self) -> Option<WaterPlane> {
        let mut groups = BTreeMap::<i32, (f32, Vec3, Vec3)>::new();
        for inst in &self.eager.instances {
            let m = &self.eager.meshes[inst.mesh - self.manifest.palette.count];
            let Some(v) = m.verts.first() else { continue };
            if self.manifest.materials[v.material as usize].pattern.kind != "water" {
                continue;
            }
            let world = |v: &Vertex| inst.pos + inst.q * Vec3::from_array(v.position);
            let pts: Vec<_> = m.verts.iter().map(world).collect();
            let (lo, hi) = pts
                .iter()
                .fold((pts[0], pts[0]), |(a, b), &p| (a.min(p), b.max(p)));
            if hi.z - lo.z > 0.01 {
                continue;
            }
            let area = m
                .idx
                .chunks_exact(3)
                .map(|t| {
                    let (a, b, c) = (pts[t[0] as usize], pts[t[1] as usize], pts[t[2] as usize]);
                    ((b - a).cross(c - a)).z.abs() * 0.5
                })
                .sum::<f32>();
            let level = ((hi.z + lo.z) * 500.).round() as i32;
            let g = groups.entry(level).or_insert((0., lo, hi));
            g.0 += area;
            g.1 = g.1.min(lo);
            g.2 = g.2.max(hi);
        }
        let (level, (area, min, max)) = groups
            .into_iter()
            .max_by(|a, b| a.1 .0.total_cmp(&b.1 .0))?;
        (area > 4.).then_some(WaterPlane {
            level: level as f32 / 1000.,
            min,
            max,
        })
    }
    pub fn set_lights(&mut self, keys: &[usize]) -> Result<()> {
        ensure!(
            keys.iter()
                .all(|i| *i < self.manifest.rooms.len() && *i < NO_ID as usize),
            "bad room index"
        );
        self.appearance.states = keys.iter().map(|&id| (id as u16, 1)).collect();
        Ok(())
    }
    pub fn set_room_states(&mut self, ids: &[u32], modes: &[u8]) -> Result<()> {
        ensure!(ids.len() == modes.len(), "room state length mismatch");
        let mut states = BTreeMap::new();
        for (&id, &mode) in ids.iter().zip(modes) {
            ensure!(
                (id as usize) < self.manifest.rooms.len()
                    && id < u32::from(NO_ID)
                    && (1..=3).contains(&mode),
                "bad room state"
            );
            states.insert(id as u16, mode);
        }
        self.appearance.states = states;
        Ok(())
    }
    pub fn set_highlight(&mut self, building: u32, room: u32) -> Result<()> {
        fn checked(id: u32, size: usize) -> Result<Option<u16>> {
            if id == u32::MAX {
                return Ok(None);
            }
            ensure!(
                (id as usize) < size && id < u32::from(NO_ID),
                "unknown highlight id"
            );
            Ok(Some(id as u16))
        }
        let b = checked(building, self.manifest.buildings.len())?;
        let r = checked(room, self.manifest.rooms.len())?;
        self.appearance.highlight = r
            .map(Highlight::Room)
            .or_else(|| b.map(Highlight::Building));
        Ok(())
    }
    pub fn section_appearance_changed(&self, id: Option<usize>, old: &RoomAppearance) -> bool {
        let s = id.map_or(&self.eager, |i| &self.sections[&i]);
        s.instances.iter().any(|inst| {
            if id.is_none() && inst.coarse && self.hidden.contains(&inst.building) {
                return false;
            }
            old.vertex_code(inst) != self.appearance.vertex_code(inst)
        })
    }
    pub fn bake(&self) -> Geometry {
        let mut g = Geometry::default();
        self.append(&self.eager, true, false, &mut g);
        for section in self.sections.values() {
            self.append(section, false, false, &mut g);
        }
        g
    }
    pub fn bake_section(&self, id: Option<usize>) -> Geometry {
        self.bake_view(id, false)
    }
    pub fn bake_view(&self, id: Option<usize>, crowns: bool) -> Geometry {
        let mut g = Geometry::default();
        let s = id.map_or(&self.eager, |i| &self.sections[&i]);
        self.append(s, id.is_none(), crowns, &mut g);
        g
    }
    fn append(&self, s: &Section, eager: bool, crowns: bool, g: &mut Geometry) {
        let p = self.manifest.palette.count;
        for inst in &s.instances {
            if eager && inst.coarse && self.hidden.contains(&inst.building) {
                continue;
            }
            let m = if inst.mesh < p {
                &self.palette.as_ref().expect("validated palette")[inst.mesh]
            } else {
                &s.meshes[inst.mesh - p]
            };
            if crowns && !eager && inst.building == u16::MAX && inst.room == u16::MAX {
                if let Some((crown, min, max)) = m
                    .crown
                    .and_then(|shape| shape.instance(inst.pos, inst.q, m.verts[0].material))
                {
                    g.crowns.push(crown);
                    g.legacy_foliage_bytes += m.verts.len() * std::mem::size_of::<Vertex>()
                        + m.idx.len() * std::mem::size_of::<u32>();
                    g.crown_bounds = Some(
                        g.crown_bounds
                            .map_or((min, max), |(a, b)| (a.min(min), b.max(max))),
                    );
                    continue;
                }
            }
            let base = g.v.len() as u32;
            let ib = g.i.len();
            let mut mn = Vec3::splat(f32::MAX);
            let mut mx = -mn;
            let vertex_code = self.appearance.vertex_code(inst);
            for v in &m.verts {
                let mut v = *v;
                let p = inst.q * Vec3::from_array(v.position) + inst.pos;
                v.position = p.to_array();
                v.normal = (inst.q * Vec3::from_array(v.normal)).to_array();
                v.light = vertex_code;
                mn = mn.min(p);
                mx = mx.max(p);
                g.v.push(v)
            }
            g.i.extend(m.idx.iter().map(|i| base + i));
            if !m.idx.is_empty() {
                g.bounds = Some(g.bounds.map_or((mn, mx), |(a, b)| (a.min(mn), b.max(mx))));
            }
            if inst.building != 65535 {
                g.pick
                    .push((inst.building, inst.room, ib, g.i.len(), mn, mx));
            }
        }
    }
}
impl Geometry {
    pub fn budget(&self) -> GeometryBudget {
        GeometryBudget {
            mesh_bytes: self.v.len() * std::mem::size_of::<Vertex>()
                + self.i.len() * std::mem::size_of::<u32>(),
            crown_instance_bytes: self.crowns.len() * std::mem::size_of::<Crown>(),
            legacy_foliage_bytes: self.legacy_foliage_bytes,
            crown_instances: self.crowns.len(),
        }
    }

    pub fn pick(&self, cam: &Camera, x: f32, y: f32) -> Option<u16> {
        self.hit_entity(cam, x, y).map(|h| h.building)
    }
    pub fn hit(&self, cam: &Camera, x: f32, y: f32) -> Option<(u16, f32)> {
        self.hit_entity(cam, x, y).map(|h| (h.building, h.distance))
    }
    pub fn hit_entity(&self, cam: &Camera, x: f32, y: f32) -> Option<EntityHit> {
        let inv = cam.vp().inverse();
        let near = inv.project_point3(Vec3::new(2. * x - 1., 1. - 2. * y, 0.));
        let dir = (inv.project_point3(Vec3::new(2. * x - 1., 1. - 2. * y, 1.)) - near).normalize();
        let mut best = f32::MAX;
        let mut hit = None;
        for &(building, room, a, b, mn, mx) in &self.pick {
            let t0 = (mn - near) / dir;
            let t1 = (mx - near) / dir;
            if t0.min(t1).max_element().max(0.) > t0.max(t1).min_element().min(best) {
                continue;
            }
            for t in self.i[a..b].chunks_exact(3) {
                let p = |i: usize| Vec3::from_array(self.v[t[i] as usize].position);
                let e1 = p(1) - p(0);
                let e2 = p(2) - p(0);
                let h = dir.cross(e2);
                let det = e1.dot(h);
                if det.abs() < 1e-7 {
                    continue;
                }
                let s = near - p(0);
                let u = s.dot(h) / det;
                let q = s.cross(e1);
                let v = dir.dot(q) / det;
                let d = e2.dot(q) / det;
                if u >= 0. && v >= 0. && u + v <= 1. && d > 0. && d < best {
                    best = d;
                    hit = Some(EntityHit {
                        building,
                        room: (room != NO_ID).then_some(room),
                        distance: d,
                    });
                }
            }
        }
        hit
    }
}
pub fn sun(iso: &str) -> Result<Vec3> {
    use chrono::{DateTime, Datelike, FixedOffset, NaiveDateTime, TimeZone, Timelike};
    let tz = FixedOffset::east_opt(8 * 3600).unwrap();
    let t = DateTime::parse_from_rfc3339(iso)
        .map(|t| t.with_timezone(&tz))
        .or_else(|_| {
            NaiveDateTime::parse_from_str(iso, "%Y-%m-%dT%H:%M:%S")
                .map(|t| tz.from_local_datetime(&t).unwrap())
        })
        .with_context(|| format!("invalid ISO time: {iso}"))?;
    let minute = (t.hour() * 60 + t.minute()) as f32 + t.second() as f32 / 60.;
    let g = std::f32::consts::TAU / 365. * (t.ordinal0() as f32 + minute / 1440. - 0.5);
    let eq = 229.18
        * (0.000075 + 0.001868 * g.cos()
            - 0.032077 * g.sin()
            - 0.014615 * (2. * g).cos()
            - 0.040849 * (2. * g).sin());
    let dec = 0.006918 - 0.399912 * g.cos() + 0.070257 * g.sin() - 0.006758 * (2. * g).cos()
        + 0.000907 * (2. * g).sin()
        - 0.002697 * (3. * g).cos()
        + 0.00148 * (3. * g).sin();
    let ha = ((minute + eq + 4. * 118.93 - 8. * 60.) / 4. - 180.).to_radians();
    let lat = 32.11f32.to_radians();
    Ok(Vec3::new(
        -dec.cos() * ha.sin(),
        lat.cos() * dec.sin() - lat.sin() * dec.cos() * ha.cos(),
        lat.sin() * dec.sin() + lat.cos() * dec.cos() * ha.cos(),
    )
    .normalize())
}
pub fn rgb(s: &str) -> Result<[f32; 3]> {
    let s = s.strip_prefix('#').unwrap_or(s);
    if s.len() != 6 || !s.is_ascii() {
        bail!("invalid color")
    }
    let u = u32::from_str_radix(s, 16).map_err(|_| anyhow!("invalid RGB"))?;
    Ok([16, 8, 0].map(|i| {
        let c = ((u >> i) & 255) as f32 / 255.;
        if c < 0.04045 {
            c / 12.92
        } else {
            ((c + 0.055) / 1.055).powf(2.4)
        }
    }))
}
