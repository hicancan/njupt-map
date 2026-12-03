//! NJTS streaming scene. Nothing here knows about the map author's source layers.
use crate::{
    look::{Crown, CrownShape, GeometryBudget, WaterPlane},
    terrain::Terrain,
};
use anyhow::{anyhow, bail, ensure, Context, Result};
use bytemuck::{Pod, Zeroable};
use glam::{Mat4, Quat, Vec2, Vec3, Vec4};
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
    pub origin_easting_northing: Option<[f64; 2]>,
    pub origin_lonlat: Option<[f64; 2]>,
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
    /// Normalized half-viewport offsets, positive right/down. Archived cameras omit it.
    #[serde(default, skip_serializing_if = "zero_offset")]
    pub center_offset: [f32; 2],
}
fn zero_offset(offset: &[f32; 2]) -> bool {
    *offset == [0., 0.]
}
impl Camera {
    pub const NEAR_M: f32 = 0.5;
    pub const FAR_M: f32 = 6000.;
    pub fn check(&self) -> Result<()> {
        ensure!(
            self.width > 0
                && self.height > 0
                && self.width <= 16384
                && self.height <= 16384
                && self.fov_v_deg > 1.
                && self.fov_v_deg < 179.
                && self.center_offset.iter().all(|v| v.abs() <= 1.)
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
        let mut projection = Mat4::perspective_rh(
            self.fov_v_deg.to_radians(),
            self.width as f32 / self.height as f32,
            Self::NEAR_M,
            Self::FAR_M,
        );
        projection.z_axis.x = -self.center_offset[0];
        projection.z_axis.y = self.center_offset[1];
        projection * Mat4::from_rotation_translation(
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
            center_offset: [0., 0.],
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
    /// Low 25 bits: signed base millimetres. High 7: ground material index + 1.
    /// Zero high bits mark geometry without a building transform.
    pub building: u32,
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
    context: bool,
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
                    building: 0,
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
                context: us(b, i + 26) & 2 != 0,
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
    hidden_buildings: HashSet<u16>,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Highlight {
    Building(u16),
    Room(u16),
}

impl RoomAppearance {
    fn hides(&self, instance: &Instance) -> bool {
        self.hidden_buildings.contains(&instance.building)
    }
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
    building_meta: BuildingMetadata,
    terrain: Terrain,
}
#[derive(Default)]
pub struct Geometry {
    pub crowns: Vec<Crown>,
    pub crown_bounds: Option<(Vec3, Vec3)>,
    pub legacy_foliage_bytes: usize,
    pub bounds: Option<(Vec3, Vec3)>,
    pub v: Vec<Vertex>,
    pub i: Vec<u32>,
    pick: Vec<PickMesh>,
    building_bases: Option<(f32, f32)>,
}
struct PickMesh {
    building: u16,
    room: u16,
    indexes: std::ops::Range<usize>,
    min: Vec3,
    max: Vec3,
    base_z: Option<f32>,
}
const BASE_MASK: u32 = (1 << 25) - 1;
const GROUND_CELL: f32 = 48.;

fn encode_building(base_z: f32, ground: u32) -> u32 {
    let mm = (base_z * 1000.).round().clamp(-16_777_216., 16_777_215.) as i32;
    ((ground + 1) << 25) | ((mm as u32) & BASE_MASK)
}
fn decode_base(bits: u32) -> f32 {
    ((bits << 7) as i32 >> 7) as f32 * 0.001
}
fn is_land(kind: &str) -> bool {
    matches!(kind, "asphalt" | "grass" | "paving" | "stone" | "tile")
}
type AnchorKey = (u32, u32, u32);
fn anchor_key(p: Vec3) -> AnchorKey {
    (p.x.to_bits(), p.y.to_bits(), p.z.to_bits())
}
struct BuildingMetadata {
    by_building: Vec<u32>,
    by_context: BTreeMap<AnchorKey, u32>,
    ground: Option<GroundLookup>,
    fallback: u32,
}
impl BuildingMetadata {
    fn index_context(&mut self, section: &Section) {
        let Self {
            by_context,
            ground,
            fallback,
            ..
        } = self;
        for inst in section.instances.iter().filter(|i| i.context) {
            by_context.entry(anchor_key(inst.pos)).or_insert_with(|| {
                let material = ground
                    .as_ref()
                    .map_or(*fallback, |g| g.sample(inst.pos.truncate()));
                encode_building(inst.pos.z, material)
            });
        }
    }

    fn for_instance(&self, inst: &Instance) -> u32 {
        if inst.context {
            return self
                .by_context
                .get(&anchor_key(inst.pos))
                .copied()
                .unwrap_or_else(|| encode_building(inst.pos.z, self.fallback));
        }
        self.by_building
            .get(inst.building as usize)
            .copied()
            .unwrap_or(0)
    }
}

struct LandTriangle {
    points: [Vec2; 3],
    z: f32,
    material: u32,
}
fn capture_triangle_distance(t: [Vec2; 3], p: Vec2) -> f32 {
    let (mut pos, mut neg, mut best) = (false, false, f32::MAX);
    for i in 0..3 {
        let edge = t[(i + 1) % 3] - t[i];
        let delta = p - t[i];
        let cross = edge.perp_dot(delta);
        pos |= cross > 0.;
        neg |= cross < 0.;
        let denom = edge.length_squared();
        if denom > 0. {
            let k = ((delta.x * edge.x + delta.y * edge.y) / denom).clamp(0., 1.);
            best = best.min((delta - edge * k).length_squared());
        }
    }
    if pos && neg {
        best
    } else {
        0.
    }
}
fn ground_cell(p: Vec2) -> (i32, i32) {
    (
        (p.x / GROUND_CELL).floor() as i32,
        (p.y / GROUND_CELL).floor() as i32,
    )
}

struct GroundLookup {
    land: Vec<LandTriangle>,
    cells: BTreeMap<(i32, i32), Vec<usize>>,
    broad: Vec<usize>,
    fallback: u32,
}
impl GroundLookup {
    fn new(manifest: &Manifest, eager: &Section) -> Self {
        let mut land = Vec::new();
        let mut cells = BTreeMap::<(i32, i32), Vec<usize>>::new();
        let mut broad = Vec::new();
        let fallback = manifest
            .materials
            .iter()
            .position(|m| m.pattern.kind == "grass")
            .or_else(|| {
                manifest
                    .materials
                    .iter()
                    .position(|m| is_land(&m.pattern.kind))
            })
            .unwrap_or(0) as u32;
        for inst in eager
            .instances
            .iter()
            .filter(|i| i.building == NO_ID && !i.context)
        {
            let Some(mesh) = inst
                .mesh
                .checked_sub(manifest.palette.count)
                .and_then(|i| eager.meshes.get(i))
            else {
                continue;
            };
            let Some(v) = mesh.verts.first() else {
                continue;
            };
            let kind = manifest.materials[v.material as usize]
                .pattern
                .kind
                .as_str();
            if !is_land(kind) {
                continue;
            }
            let w = |i: u32| inst.q * Vec3::from_array(mesh.verts[i as usize].position) + inst.pos;
            for t in mesh.idx.chunks_exact(3) {
                let [a, b, c] = [w(t[0]), w(t[1]), w(t[2])];
                let [p, q, r] = [a.truncate(), b.truncate(), c.truncate()];
                // Walls around the lake or road apron do not represent its ground surface.
                if ((q - p).perp_dot(r - p)).abs() < 1e-5 {
                    continue;
                }
                let (x0, y0) = ground_cell(p.min(q).min(r));
                let (x1, y1) = ground_cell(p.max(q).max(r));
                let id = land.len();
                land.push(LandTriangle {
                    points: [p, q, r],
                    z: (a.z + b.z + c.z) / 3.,
                    material: v.material,
                });
                if i64::from(x1) - i64::from(x0) > 15 || i64::from(y1) - i64::from(y0) > 15 {
                    broad.push(id); // Prevent giant triangles consuming memory in the grid.
                } else {
                    for x in x0..=x1 {
                        for y in y0..=y1 {
                            cells.entry((x, y)).or_default().push(id);
                        }
                    }
                }
            }
        }
        Self {
            land,
            cells,
            broad,
            fallback,
        }
    }
    fn sample(&self, p: Vec2) -> u32 {
        let Self {
            land,
            cells,
            broad,
            fallback,
        } = self;
        let cell = ground_cell(p);
        let mut best = (f32::INFINITY, f32::NEG_INFINITY, *fallback);
        let mut measure = |t: &LandTriangle| {
            let d = capture_triangle_distance(t.points, p);
            if d < best.0
                || (d == best.0 && (t.z > best.1 || (t.z == best.1 && t.material < best.2)))
            {
                best = (d, t.z, t.material);
            }
        };
        for &id in broad {
            measure(&land[id]);
        }
        for x in cell.0.saturating_sub(1)..=cell.0.saturating_add(1) {
            for y in cell.1.saturating_sub(1)..=cell.1.saturating_add(1) {
                if let Some(ids) = cells.get(&(x, y)) {
                    for &id in ids {
                        measure(&land[id]);
                    }
                }
            }
        }
        if best.0 > GROUND_CELL * GROUND_CELL {
            // The rare anchor outside sampled coverage still receives the true nearest land.
            for t in land {
                let d = capture_triangle_distance(t.points, p);
                if d < best.0
                    || (d == best.0 && (t.z > best.1 || (t.z == best.1 && t.material < best.2)))
                {
                    best = (d, t.z, t.material);
                }
            }
        }
        best.2
    }
}

fn building_metadata(manifest: &Manifest, eager: &Section) -> BuildingMetadata {
    let ground = GroundLookup::new(manifest, eager);
    let fallback = ground.fallback;
    let mut by_building = vec![0; manifest.buildings.len()];
    for inst in &eager.instances {
        if !inst.context && inst.coarse {
            if let Some(metadata) = by_building.get_mut(inst.building as usize) {
                if *metadata == 0 {
                    *metadata = encode_building(inst.pos.z, ground.sample(inst.pos.truncate()));
                }
            }
        }
    }
    for metadata in &mut by_building {
        if *metadata == 0 {
            *metadata = encode_building(0., fallback);
        }
    }
    let mut metadata = BuildingMetadata {
        by_building,
        by_context: BTreeMap::new(),
        ground: (!ground.land.is_empty()).then_some(ground),
        fallback,
    };
    metadata.index_context(eager);
    if manifest.chunks.is_empty() {
        metadata.ground = None;
    }
    metadata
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
        let building_meta = building_metadata(&manifest, &eager);
        let mut s = Self {
            manifest,
            eager,
            palette: None,
            priority,
            sections: BTreeMap::new(),
            hidden: HashSet::new(),
            appearance: RoomAppearance::default(),
            building_meta,
            terrain: Terrain::default(),
        };
        s.validate(&s.eager, true)?;
        // The eager terrain and water remain the same while buildings are
        // hidden, flattened, or replaced. Index their actual quantized faces.
        let palette_count = s.manifest.palette.count;
        s.terrain = Terrain::from_triangles(
            s.eager.instances.iter()
                .filter(|inst| inst.building == NO_ID && !inst.coarse && !inst.context)
                .flat_map(|inst| {
                    let mesh = &s.eager.meshes[inst.mesh - palette_count];
                    mesh.idx.chunks_exact(3).map(move |ids| {
                        [ids[0], ids[1], ids[2]].map(|i| {
                            (inst.pos + inst.q * Vec3::from_array(mesh.verts[i as usize].position))
                                .to_array()
                        })
                    })
                }),
        );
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
            ensure!(
                !i.context || (i.building == NO_ID && i.room == NO_ID),
                "noncanonical context must not carry an entity id"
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
        self.building_meta.index_context(&sec);
        self.hidden.extend(c.buildings.iter().copied());
        self.sections.insert(id, sec);
        if self.sections.len() == self.manifest.chunks.len() {
            self.building_meta.ground = None;
        }
        Ok(())
    }
    /// The same immutable land and water surface drawn from the eager pack.
    pub fn terrain(&self) -> &Terrain {
        &self.terrain
    }
    pub fn visible(&self, cam: &Camera) -> Vec<usize> {
        let vp = cam.vp();
        let [bottom, top] = self.terrain.height_range().unwrap_or([0., 0.]);
        let bottom = (bottom as f32).min(0.) - 2.;
        let top = (top as f32).max(0.) + 150.;
        self.priority
            .iter()
            .copied()
            .filter(|j| {
                let [x0, y0, x1, y1] = self.manifest.chunks[*j].bounds;
                !self.sections.contains_key(j)
                    && intersects(vp, Vec3::new(x0, y0, bottom), Vec3::new(x1, y1, top))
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
    pub fn set_hidden(&mut self, ids: &[u32]) -> Result<()> {
        ensure!(
            ids.iter()
                .all(|&id| (id as usize) < self.manifest.buildings.len() && id < u32::from(NO_ID)),
            "bad hidden building index"
        );
        self.appearance.hidden_buildings = ids.iter().map(|&id| id as u16).collect();
        Ok(())
    }
    pub fn section_appearance_changed(&self, id: Option<usize>, old: &RoomAppearance) -> bool {
        let s = id.map_or(&self.eager, |i| &self.sections[&i]);
        s.instances.iter().any(|inst| {
            if id.is_none() && inst.coarse && self.hidden.contains(&inst.building) {
                return false;
            }
            let hidden_now = self.appearance.hides(inst);
            old.hides(inst) != hidden_now
                || (!hidden_now && old.vertex_code(inst) != self.appearance.vertex_code(inst))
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
            if self.appearance.hides(inst)
                || (eager && inst.coarse && self.hidden.contains(&inst.building))
            {
                continue;
            }
            let m = if inst.mesh < p {
                &self.palette.as_ref().expect("validated palette")[inst.mesh]
            } else {
                &s.meshes[inst.mesh - p]
            };
            if crowns && !eager && !inst.context && inst.building == NO_ID && inst.room == NO_ID {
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
            let building = self.building_meta.for_instance(inst);
            if building != 0 && !m.idx.is_empty() {
                let z = decode_base(building);
                g.building_bases = Some(
                    g.building_bases
                        .map_or((z, z), |(a, b)| (a.min(z), b.max(z))),
                );
            }
            for v in &m.verts {
                let mut v = *v;
                let p = inst.q * Vec3::from_array(v.position) + inst.pos;
                v.position = p.to_array();
                v.normal = (inst.q * Vec3::from_array(v.normal)).to_array();
                v.light = vertex_code;
                v.building = building;
                mn = mn.min(p);
                mx = mx.max(p);
                g.v.push(v)
            }
            g.i.extend(m.idx.iter().map(|i| base + i));
            if !m.idx.is_empty() {
                g.bounds = Some(g.bounds.map_or((mn, mx), |(a, b)| (a.min(mn), b.max(mx))));
            }
            let opaque_land = eager
                && m.verts.first().is_some_and(|v| {
                    let kind = self.manifest.materials[v.material as usize]
                        .pattern
                        .kind
                        .as_str();
                    is_land(kind) || kind == "water"
                });
            if !m.idx.is_empty() && (inst.building != NO_ID || inst.context || opaque_land) {
                g.pick.push(PickMesh {
                    building: inst.building,
                    room: inst.room,
                    indexes: ib..g.i.len(),
                    min: mn,
                    max: mx,
                    base_z: (building != 0).then(|| decode_base(building)),
                });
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
    pub fn scaled_bounds(&self, scale: f32) -> Option<(Vec3, Vec3)> {
        let (mut low, mut high) = self.bounds?;
        if let Some((a, b)) = self.building_bases {
            let transformed_low = flatten_z(low.z, if scale <= 1. { a } else { b }, scale);
            let transformed_high = flatten_z(high.z, if scale <= 1. { b } else { a }, scale);
            low.z = low.z.min(transformed_low);
            high.z = high.z.max(transformed_high);
        }
        Some((low, high))
    }

    pub fn hit_entity(&self, cam: &Camera, x: f32, y: f32) -> Option<EntityHit> {
        self.ray_hit(cam, x, y, 1., false)
    }
    pub fn hit_entity_scaled(&self, cam: &Camera, x: f32, y: f32, scale: f32) -> Option<EntityHit> {
        self.ray_hit_scaled(cam, x, y, scale)
            .filter(|h| h.building != NO_ID)
    }
    /// Includes opaque ground/context as a hit with no entity ID. Compare hits
    /// across batches by distance before discarding that sentinel.
    pub fn ray_hit_scaled(&self, cam: &Camera, x: f32, y: f32, scale: f32) -> Option<EntityHit> {
        self.ray_hit(cam, x, y, scale, true)
    }
    fn ray_hit(
        &self,
        cam: &Camera,
        x: f32,
        y: f32,
        scale: f32,
        blockers: bool,
    ) -> Option<EntityHit> {
        if !scale.is_finite() || scale < 0. {
            return None;
        }
        let inv = cam.vp().inverse();
        let near = inv.project_point3(Vec3::new(2. * x - 1., 1. - 2. * y, 0.));
        let dir = (inv.project_point3(Vec3::new(2. * x - 1., 1. - 2. * y, 1.)) - near).normalize();
        let mut best = f32::MAX;
        let mut hit = None;
        for shape in &self.pick {
            if !blockers && shape.building == NO_ID {
                continue;
            }
            let (mut mn, mut mx) = (shape.min, shape.max);
            if let Some(z) = shape.base_z {
                mn.z = flatten_z(mn.z, z, scale);
                mx.z = flatten_z(mx.z, z, scale);
            }
            if !ray_bounds(near, dir, mn, mx, best) {
                continue;
            }
            for t in self.i[shape.indexes.clone()].chunks_exact(3) {
                let p = |i: usize| {
                    let mut p = Vec3::from_array(self.v[t[i] as usize].position);
                    if let Some(z) = shape.base_z {
                        p.z = flatten_z(p.z, z, scale);
                    }
                    p
                };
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
                        building: shape.building,
                        room: (shape.room != NO_ID && scale > 0.).then_some(shape.room),
                        distance: d,
                    });
                }
            }
        }
        hit
    }
}
fn flatten_z(z: f32, base: f32, scale: f32) -> f32 {
    if scale == 1. {
        z
    } else {
        base + (z - base) * scale
    }
}
fn ray_bounds(o: Vec3, d: Vec3, low: Vec3, high: Vec3, limit: f32) -> bool {
    let (mut begin, mut end) = (0f32, limit);
    for axis in 0..3 {
        if d[axis].abs() <= 1e-10 {
            if o[axis] < low[axis] || o[axis] > high[axis] {
                return false;
            }
        } else {
            let (a, b) = (
                (low[axis] - o[axis]) / d[axis],
                (high[axis] - o[axis]) / d[axis],
            );
            begin = begin.max(a.min(b));
            end = end.min(a.max(b));
            if begin > end {
                return false;
            }
        }
    }
    true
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

#[cfg(test)]
mod visibility_tests {
    use super::*;

    fn instance(x: f32, z: f32, mesh: usize, building: u16, room: u16, coarse: bool) -> Instance {
        Instance {
            pos: Vec3::new(x, 0., z),
            q: Quat::IDENTITY,
            mesh,
            building,
            room,
            coarse,
            context: false,
        }
    }

    fn mesh(z: f32, material: u32) -> Mesh {
        let verts = [[-4., -4., z], [4., -4., z], [0., 4., z]].map(|position| Vertex {
            position,
            normal: [0., 0., 1.],
            uv: [0.; 2],
            ao: 1.,
            material,
            light: 0.,
            building: 0,
        });
        Mesh {
            verts: verts.into(),
            idx: vec![0, 1, 2],
            palette: false,
            crown: None,
        }
    }

    fn scene(context: bool) -> Scene {
        let mut manifest: Manifest = serde_json::from_str(
            r##"{
            "format":"njupt-twin/2", "pack":"twin.pack", "eager":{"offset":0,"length":14,"raw_length":32},
            "palette":{"count":0,"offset":14,"length":14,"raw_length":32}, "chunks":[],
            "buildings":["Main", "Neighbor"], "rooms":["Main-101"],
            "materials":[
                {"base_color":"#556677","metallic":0,"roughness":1,"pattern":{"kind":"plain"}},
                {"base_color":"#228844","metallic":0,"roughness":1,"pattern":{"kind":"grass"}},
                {"base_color":"#837194","metallic":0,"roughness":1,"pattern":{"kind":"paving"}}
            ]
        }"##,
        )
        .unwrap();
        let mut eager = Section {
            meshes: vec![mesh(0., 1), mesh(0., 2), mesh(6., 0)],
            instances: vec![
                instance(0., -1., 0, NO_ID, NO_ID, false),
                instance(20., 0., 1, NO_ID, NO_ID, false),
                instance(0., 1.234, 2, 0, NO_ID, true),
                instance(20., -2.127, 2, 1, NO_ID, true),
            ],
        };
        if context {
            eager.instances.push(Instance {
                context: true,
                ..instance(0., 3., 2, NO_ID, NO_ID, false)
            });
        }
        manifest.chunks = (0..2)
            .map(|id| Chunk {
                id: id.to_string(),
                bounds: [-128., -128., 128., 128.],
                buildings: vec![],
                span: Span {
                    offset: 28 + id * 14,
                    length: 14,
                    raw_length: 264,
                },
            })
            .collect();
        let building_meta = building_metadata(&manifest, &eager);
        let detail = Section {
            meshes: vec![mesh(1., 0)],
            instances: vec![instance(0., 6.234, 0, 0, 0, false)],
        };
        Scene {
            manifest,
            eager,
            palette: Some(vec![]),
            priority: vec![],
            sections: BTreeMap::from([(0, detail)]),
            hidden: HashSet::from([0]),
            appearance: RoomAppearance::default(),
            building_meta,
            terrain: Terrain::default(),
        }
    }

    #[test]
    fn canonical_mask_removes_coarse_and_detail_without_replacing_lod_state() {
        let mut scene = scene(false);
        let baseline = scene.appearance.clone();
        assert!(scene.set_hidden(&[0, 12]).is_err());
        assert!(!scene.section_appearance_changed(Some(0), &baseline));
        scene.set_hidden(&[0]).unwrap();
        assert!(!scene.section_appearance_changed(None, &baseline)); // its eager shell was already retired
        assert!(scene.section_appearance_changed(Some(0), &baseline));
        assert!(scene.bake_section(Some(0)).i.is_empty());
        scene.set_hidden(&[]).unwrap();
        assert_eq!(scene.bake_section(Some(0)).i.len(), 3);
        assert_eq!(scene.hidden_count(), 1);
        scene.set_hidden(&[1]).unwrap();
        assert!(scene.section_appearance_changed(None, &baseline));
        assert_eq!(scene.bake_section(None).i.len(), 6); // only the two land patches
    }

    #[test]
    fn ground_material_and_base_are_shared_by_all_building_parts() {
        let scene = scene(true);
        assert_eq!(std::mem::offset_of!(Vertex, building), 44);
        assert_eq!(std::mem::size_of::<Vertex>(), 48);
        let detail = scene.bake_section(Some(0));
        let eager = scene.bake_section(None);
        assert_eq!(detail.v[0].building >> 25, 2); // grass under Main
        assert!((decode_base(detail.v[0].building) - 1.234).abs() < 1e-6);
        assert_eq!(eager.v[6].building >> 25, 3); // paved Neighbor
        assert!((decode_base(eager.v[6].building) + 2.127).abs() < 1e-6);
        assert_eq!(eager.v[0].building, 0);
        assert_eq!(eager.v[9].building >> 25, 2); // contextual roof; never an entity
        assert!((decode_base(eager.v[9].building) - 3.).abs() < 1e-6);
    }

    #[test]
    fn streaming_context_parts_share_nearest_material_and_quantized_base() {
        // Distinct shell and window heights encoded in their mesh vertices.
        // They carry the same footprint transform in the NJTS instances.
        let mut raw = b"NJTS".to_vec();
        for count in [2u32, 2, 6, 6, 0, 0, 0] {
            raw.extend(count.to_le_bytes());
        }
        for offset in [0u32, 3] {
            for count in [offset, 3, offset, 3] {
                raw.extend(count.to_le_bytes());
            }
            raw.extend(1f32.to_le_bytes());
            raw.extend([0; 4]);
        }
        for z in [4i16, 3] {
            for pos in [[-1i16, -1, z], [1, -1, z], [0, 1, z]] {
                for value in pos {
                    raw.extend(value.to_le_bytes());
                }
                raw.extend([0; 10]);
            }
        }
        for i in [0u32, 1, 2, 0, 1, 2] {
            raw.extend(i.to_le_bytes());
        }
        for mesh in [0u16, 1] {
            for c in [20f32, 0., 2.345] {
                raw.extend(c.to_le_bytes());
            }
            for value in [0u16, 0, 0, 32767, mesh, NO_ID, NO_ID, 2] {
                raw.extend(value.to_le_bytes());
            }
            raw.extend([0; 4]);
        }
        let mut scene = scene(false);
        assert!(scene.building_meta.by_context.is_empty());
        assert!(scene.building_meta.ground.is_some());
        assert!(scene.add(1, &raw[..raw.len() - 1]).is_err());
        assert!(scene.building_meta.by_context.is_empty());
        scene.add(1, &raw).unwrap();
        assert!(scene.building_meta.ground.is_none()); // all chunks now loaded
        assert_eq!(scene.building_meta.by_context.len(), 1);
        let section = scene.bake_section(Some(1));
        let key = section.v[0].building;
        assert_eq!(key >> 25, 3); // nearest pavement; fallback is grass (2)
        assert!((decode_base(key) - 2.345).abs() < 1e-6);
        assert!(section.v.iter().all(|v| v.building == key));
        assert_ne!(section.v[0].position[2], section.v[3].position[2]);
    }

    #[test]
    fn scaled_hit_matches_transformed_triangle_and_respects_opaque_context() {
        let geom = scene(false).bake_section(Some(0));
        let cam = Camera::looking(Vec3::new(0., -0.01, 20.), Vec3::ZERO, 512, 512);
        let a = geom.hit_entity_scaled(&cam, 0.5, 0.5, 1.).unwrap();
        let b = geom.hit_entity_scaled(&cam, 0.5, 0.5, 0.5).unwrap();
        let z = geom.hit_entity_scaled(&cam, 0.5, 0.5, 0.).unwrap();
        assert_eq!((a.building, a.room), (0, Some(0)));
        assert_eq!(z.room, None);
        assert!((b.distance - a.distance - 3.).abs() < 0.005);
        let (min, max) = geom.scaled_bounds(0.).unwrap();
        assert!(min.z < 1.235 && max.z > 7.233);
        let both = scene(true).bake();
        assert_eq!(both.hit_entity(&cam, 0.5, 0.5).unwrap().room, Some(0));
        assert_eq!(
            both.ray_hit_scaled(&cam, 0.5, 0.5, 1.).unwrap().building,
            NO_ID
        );
        assert!(both.hit_entity_scaled(&cam, 0.5, 0.5, 1.).is_none());
    }
}
