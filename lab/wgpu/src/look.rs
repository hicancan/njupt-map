//! Render-only proxies derived from authored mesh dimensions and material kinds.
use bytemuck::{Pod, Zeroable};
use glam::{Mat4, Quat, Vec3};
use serde::Serialize;

pub const CROWN_CARDS: u32 = 7;
#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
pub struct Crown {
    center_seed: [f32; 4],
    half_taper: [f32; 4],
    rotation: [f32; 2],
    material: u32,
    drape: f32,
}

#[derive(Clone, Copy)]
pub(crate) struct CrownShape {
    center: Vec3,
    half: Vec3,
    taper: f32,
    drape: f32,
}
impl CrownShape {
    pub(crate) fn read(vertices: &[crate::scene::Vertex]) -> Option<Self> {
        let (mut lo, mut hi) = (Vec3::splat(f32::MAX), Vec3::splat(f32::MIN));
        for v in vertices {
            let p = Vec3::from_array(v.position);
            lo = lo.min(p);
            hi = hi.max(p);
        }
        let half = (hi - lo) * 0.5;
        if !half.is_finite() || half.min_element() < 0.15 {
            return None;
        }
        let center = (lo + hi) * 0.5;
        // The authored cross-section narrows toward the tip on conical trees;
        // the sign distinguishes broad-topped, hanging crowns.
        let mut by_height = [0.0_f32; 2];
        for v in vertices {
            let p = (Vec3::from_array(v.position) - center) / half;
            if (0.24..0.77).contains(&p.z.abs()) {
                let j = usize::from(p.z > 0.);
                by_height[j] = by_height[j].max(p.truncate().length());
            }
        }
        let taper = (by_height[0] - by_height[1]).clamp(-0.26, 0.52);
        let trunk_fraction = lo.z / hi.z.max(0.01);
        Some(Self {
            center,
            half,
            taper,
            drape: ((0.33 - trunk_fraction) * 7.0).clamp(0., 0.8),
        })
    }
    pub(crate) fn instance(self, pos: Vec3, q: Quat, mat: u32) -> Option<(Crown, Vec3, Vec3)> {
        // Existing foliage trees are vertical. Preserve unfamiliar rotations as mesh geometry.
        if !(q * Vec3::Z).abs_diff_eq(Vec3::Z, 1e-4) {
            return None;
        }
        let center = q * self.center + pos;
        let axis = (q * Vec3::X).truncate();
        let seed = pos.x.to_bits().wrapping_mul(0x8da6_b343)
            ^ pos.y.to_bits().rotate_left(13).wrapping_mul(0xd816_3841);
        let radius = Vec3::new(
            self.half.truncate().length(),
            self.half.truncate().length(),
            self.half.z,
        );
        Some((
            Crown {
                center_seed: center.extend((seed & 0xffff) as f32 / 65_535.).to_array(),
                half_taper: self.half.extend(self.taper).to_array(),
                rotation: axis.to_array(),
                material: mat,
                drape: self.drape,
            },
            center - radius,
            center + radius,
        ))
    }
}

#[derive(Clone, Copy, Debug)]
pub struct WaterPlane {
    pub level: f32,
    pub min: Vec3,
    pub max: Vec3,
}
impl WaterPlane {
    pub fn view_projection(self, vp: Mat4) -> Mat4 {
        vp * Mat4::from_translation(Vec3::Z * (2. * self.level))
            * Mat4::from_scale(Vec3::new(1., 1., -1.))
    }
}

#[derive(Clone, Copy, Default, Serialize)]
pub struct GeometryBudget {
    pub mesh_bytes: usize,
    pub crown_instance_bytes: usize,
    pub legacy_foliage_bytes: usize,
    pub crown_instances: usize,
}
impl GeometryBudget {
    pub fn total(self) -> usize {
        self.mesh_bytes + self.crown_instance_bytes
    }
    pub fn legacy_total(self) -> usize {
        self.mesh_bytes + self.legacy_foliage_bytes
    }
    pub fn merge(&mut self, other: Self) {
        self.mesh_bytes += other.mesh_bytes;
        self.crown_instance_bytes += other.crown_instance_bytes;
        self.legacy_foliage_bytes += other.legacy_foliage_bytes;
        self.crown_instances += other.crown_instances;
    }
}
