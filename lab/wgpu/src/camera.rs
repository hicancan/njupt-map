//! Host-independent campus camera. Positions are WGS84 until converted to the
//! pack's metre frame; heights are relative to the manifest's campus datum.
use crate::{
    scene::{Camera, Scene},
    terrain::Terrain,
};
use anyhow::{ensure, Context, Result};
use glam::{DQuat, DVec2, DVec3};
use serde::{Deserialize, Serialize};
use std::f64::consts::TAU;

const MAX_LAT: f64 = 85.051129;
const DELTA_DEG: f64 = 1e-5;
const HALF_FOV_TAN: f64 = 1. / 3.;
const FIT_TOLERANCE_PX: f64 = 0.03;
const MIN_FIT_DEPTH: f64 = 0.5;
const ABSOLUTE: CameraLimits = CameraLimits {
    min_zoom: -2.,
    max_zoom: 28.,
    min_pitch: 0.,
    max_pitch: 85.,
};

pub type LngLat = [f64; 2];
pub type LngLatHeight = [f64; 3];

#[derive(Clone, Copy, Debug, Default, Deserialize, PartialEq, Serialize)]
#[serde(default)]
pub struct CameraPadding {
    pub top: f64,
    pub right: f64,
    pub bottom: f64,
    pub left: f64,
}
impl CameraPadding {
    pub fn all(px: f64) -> Self {
        Self {
            top: px,
            right: px,
            bottom: px,
            left: px,
        }
    }
    fn check(self) -> Result<()> {
        ensure!(
            [self.top, self.right, self.bottom, self.left]
                .iter()
                .all(|x| x.is_finite() && *x >= 0.),
            "camera padding must be finite and nonnegative"
        );
        Ok(())
    }
    fn is_zero(&self) -> bool {
        *self == Self::default()
    }
    fn mix(self, to: Self, t: f64) -> Self {
        Self {
            top: mix(self.top, to.top, t),
            right: mix(self.right, to.right, t),
            bottom: mix(self.bottom, to.bottom, t),
            left: mix(self.left, to.left, t),
        }
    }
}
#[derive(Clone, Copy, Debug, Deserialize, PartialEq, Serialize)]
pub struct CameraPose {
    pub center: LngLat,
    pub zoom: f64,
    pub bearing: f64,
    pub pitch: f64,
    #[serde(default, skip_serializing_if = "CameraPadding::is_zero")]
    pub padding: CameraPadding,
}
impl CameraPose {
    pub fn updated(self, update: CameraUpdate, limits: CameraLimits) -> Result<Self> {
        limits.check()?;
        let result = Self {
            center: update.center.unwrap_or(self.center),
            zoom: update.zoom.unwrap_or(self.zoom),
            bearing: update.bearing.unwrap_or(self.bearing),
            pitch: update.pitch.unwrap_or(self.pitch),
            padding: update.padding.unwrap_or(self.padding),
        };
        result.padding.check()?;
        ensure!(
            geographic(result.center)
                && [result.zoom, result.bearing, result.pitch]
                    .iter()
                    .all(|x| x.is_finite()),
            "camera values must be finite WGS84 degrees, zoom and angles"
        );
        Ok(Self {
            center: [wrap(result.center[0]), result.center[1]],
            zoom: result.zoom.clamp(limits.min_zoom, limits.max_zoom),
            bearing: wrap(result.bearing),
            pitch: result.pitch.clamp(limits.min_pitch, limits.max_pitch),
            ..result
        })
    }
    pub fn steer(self, turn: f64, lean: f64, limits: CameraLimits) -> Result<Self> {
        self.updated(
            CameraUpdate {
                pitch: Some(self.pitch + lean),
                bearing: Some(self.bearing + turn),
                ..Default::default()
            },
            limits,
        )
    }
}
#[derive(Clone, Copy, Debug, Default, Deserialize, Serialize)]
#[serde(default)]
pub struct CameraUpdate {
    pub center: Option<LngLat>,
    pub zoom: Option<f64>,
    pub bearing: Option<f64>,
    pub pitch: Option<f64>,
    pub padding: Option<CameraPadding>,
}
#[derive(Clone, Copy, Debug, Deserialize, Serialize)]
#[serde(default, rename_all = "camelCase")]
pub struct CameraLimits {
    pub min_zoom: f64,
    pub max_zoom: f64,
    pub min_pitch: f64,
    pub max_pitch: f64,
}
impl Default for CameraLimits {
    fn default() -> Self {
        ABSOLUTE
    }
}
impl CameraLimits {
    pub fn check(self) -> Result<()> {
        ensure!(
            ABSOLUTE.min_zoom <= self.min_zoom
                && self.min_zoom <= self.max_zoom
                && self.max_zoom <= ABSOLUTE.max_zoom
                && ABSOLUTE.min_pitch <= self.min_pitch
                && self.min_pitch <= self.max_pitch
                && self.max_pitch <= ABSOLUTE.max_pitch,
            "invalid zoom or pitch limits"
        );
        Ok(())
    }
}
#[derive(Clone, Copy, Debug)]
pub struct Viewport {
    pub width: f64,
    pub height: f64,
    pub render_width: u32,
    pub render_height: u32,
}
impl Viewport {
    /// A viewport whose UI and render dimensions are expressed in the same pixels.
    pub fn pixels(width: u32, height: u32) -> Self {
        Self {
            width: f64::from(width),
            height: f64::from(height),
            render_width: width,
            render_height: height,
        }
    }
    fn check(self) -> Result<()> {
        ensure!(
            self.width.is_finite()
                && self.width >= 1.
                && self.height.is_finite()
                && self.height >= 1.
                && (1..=16384).contains(&self.render_width)
                && (1..=16384).contains(&self.render_height),
            "invalid camera viewport"
        );
        Ok(())
    }
}
#[derive(Clone, Copy, Debug, Default, Deserialize, Serialize)]
#[serde(default, rename_all = "camelCase")]
pub struct BoundsOptions {
    pub padding: CameraPadding,
    pub bearing: Option<f64>,
    pub pitch: Option<f64>,
    pub max_zoom: Option<f64>,
}
#[derive(Clone, Copy, Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ProjectedPoint {
    pub x: f64,
    pub y: f64,
    pub depth_m: f64,
}

#[derive(Clone, Copy)]
struct Lens {
    eye: DVec3,
    rotation: DQuat,
    center: DVec2,
    pixels: DVec2,
}
impl Lens {
    fn new(camera: &Camera, viewport: Viewport) -> Self {
        let [ox, oy] = camera.center_offset.map(f64::from);
        let focal = 1. / (f64::from(camera.fov_v_deg).to_radians() * 0.5).tan();
        let aspect = f64::from(camera.width) / f64::from(camera.height);
        Self {
            eye: DVec3::from_array(camera.position.map(f64::from)),
            rotation: DQuat::from_array(camera.quaternion.map(f64::from)).normalize(),
            center: DVec2::new(
                viewport.width * (1. + ox) / 2.,
                viewport.height * (1. + oy) / 2.,
            ),
            pixels: DVec2::new(viewport.width / aspect, viewport.height) * focal * 0.5,
        }
    }
    fn project(self, point: DVec3, near: f64, far: f64) -> Option<ProjectedPoint> {
        let view = self.rotation.conjugate() * (point - self.eye);
        let depth = -view.z;
        if !(depth >= near && depth <= far) {
            return None;
        }
        let [x, y] = (self.center + self.pixels * DVec2::new(view.x, -view.y) / depth).to_array();
        Some(ProjectedPoint {
            x,
            y,
            depth_m: depth,
        })
    }
    fn direction(self, px: DVec2) -> DVec3 {
        let d = (px - self.center) / self.pixels;
        self.rotation * DVec3::new(d.x, -d.y, -1.)
    }
    fn plane(self, px: DVec2, z: f64) -> Option<DVec3> {
        let d = self.direction(px);
        if d.z.abs() < 1e-10 {
            return None;
        }
        let t = (z - self.eye.z) / d.z;
        (t > 0.).then(|| self.eye + d * t)
    }
}

/// Geometry and projection shared by browser and native hosts. It does not own a surface or clock.
pub struct CameraModel<'s> {
    origin: DVec2,
    terrain: &'s Terrain,
}
impl<'s> CameraModel<'s> {
    pub fn new(origin_easting_northing: [f64; 2], terrain: &'s Terrain) -> Result<Self> {
        let origin = DVec2::from_array(origin_easting_northing);
        ensure!(origin.is_finite(), "invalid campus origin");
        Ok(Self { origin, terrain })
    }
    pub fn from_scene(scene: &'s Scene) -> Result<Self> {
        Self::new(
            scene
                .manifest
                .origin_easting_northing
                .context("missing campus origin")?,
            scene.terrain(),
        )
    }
    pub fn local_xy(&self, point: LngLat) -> Option<[f64; 2]> {
        geographic(point).then(|| (utm(point) - self.origin).to_array())
    }
    pub fn lng_lat(&self, point: [f64; 2]) -> Option<LngLat> {
        unutm(DVec2::from_array(point) + self.origin)
    }
    pub fn ground_height(&self, center: LngLat) -> Option<f64> {
        self.terrain.height(self.local_xy(center)?)
    }
    pub fn scene_camera(&self, pose: &CameraPose, viewport: Viewport) -> Result<Camera> {
        viewport.check()?;
        let pose = pose.updated(CameraUpdate::default(), ABSOLUTE)?;
        let [lng, lat] = pose.center;
        let point = utm(pose.center);
        let e = utm([lng + DELTA_DEG, lat]) - point;
        let n = utm([lng, lat + DELTA_DEG]) - point;
        // Match local Mercator scale and true north rather than UTM grid north.
        let m_lon = e.length() / DELTA_DEG.to_radians();
        let m_lat = n.length() * lat.to_radians().cos() / DELTA_DEG.to_radians();
        let meter_per_pixel = (m_lon * m_lat).sqrt() * TAU / (512. * pose.zoom.exp2());
        let az = -pose.bearing.to_radians() - n.x.atan2(n.y);
        let pitch = pose.pitch.to_radians();
        let radius = meter_per_pixel * viewport.height / (2. * HALF_FOV_TAN);
        let location = point - self.origin;
        let z = self.terrain.height(location.to_array()).unwrap_or(0.);
        let target = DVec3::new(location.x, location.y, z);
        let rotation = DQuat::from_rotation_z(az) * DQuat::from_rotation_x(pitch);
        let eye = target + rotation * DVec3::new(0., 0., radius);
        let camera = Camera {
            position: eye.to_array().map(|v| v as f32),
            quaternion: rotation.to_array().map(|v| v as f32),
            fov_v_deg: (2. * HALF_FOV_TAN.atan()).to_degrees() as f32,
            width: viewport.render_width,
            height: viewport.render_height,
            center_offset: [
                ((pose.padding.left - pose.padding.right) / viewport.width).clamp(-1., 1.) as f32,
                ((pose.padding.top - pose.padding.bottom) / viewport.height).clamp(-1., 1.) as f32,
            ],
        };
        camera.check()?;
        Ok(camera)
    }
    pub fn project(
        &self,
        camera: &Camera,
        viewport: Viewport,
        [lng, lat, z]: LngLatHeight,
    ) -> Option<ProjectedPoint> {
        if !z.is_finite() {
            return None;
        }
        let [x, y] = self.local_xy([lng, lat])?;
        Lens::new(camera, viewport).project(
            DVec3::new(x, y, z),
            f64::from(Camera::NEAR_M),
            f64::from(Camera::FAR_M),
        )
    }
    fn on_surface(&self, lens: Lens, point: DVec2) -> Option<DVec3> {
        self.terrain.intersect(
            lens.eye,
            lens.direction(point),
            f64::from(Camera::NEAR_M),
            f64::from(Camera::FAR_M),
        )
    }
    pub fn unproject(
        &self,
        camera: &Camera,
        viewport: Viewport,
        point: [f64; 2],
        height: Option<f64>,
    ) -> Option<LngLatHeight> {
        let point = DVec2::from_array(point);
        if !point.is_finite() {
            return None;
        }
        let lens = Lens::new(camera, viewport);
        let p = match height {
            None => self.on_surface(lens, point)?,
            Some(z) if z.is_finite() => {
                let p = lens.plane(point, z)?;
                lens.project(p, f64::from(Camera::NEAR_M), f64::from(Camera::FAR_M))?;
                p
            }
            _ => return None,
        };
        let [lng, lat] = self.lng_lat([p.x, p.y])?;
        Some([lng, lat, p.z])
    }
    /// Move a real surface point from one UI pixel to another, while applying the requested pose.
    /// When no surface is represented under the first pixel, leave the requested pose unchanged.
    pub fn anchored(
        &self,
        from: &CameraPose,
        to: &CameraPose,
        viewport: Viewport,
        before: [f64; 2],
        after: [f64; 2],
    ) -> Result<CameraPose> {
        let points = [DVec2::from_array(before), DVec2::from_array(after)];
        ensure!(points.iter().all(|p| p.is_finite()), "invalid screen point");
        let from_lens = Lens::new(&self.scene_camera(from, viewport)?, viewport);
        let Some(hit) = self.on_surface(from_lens, points[0]) else {
            return Ok(*to);
        };
        let Some(start) = self.local_xy(to.center).map(DVec2::from_array) else {
            return Ok(*to);
        };
        let max_move = (hit - from_lens.eye).length().max(3.) * 3.;
        let evaluate = |xy: DVec2| -> Option<(CameraPose, DVec2)> {
            let pose = CameraPose {
                center: self.lng_lat(xy.to_array())?,
                ..*to
            };
            let lens = Lens::new(&self.scene_camera(&pose, viewport).ok()?, viewport);
            let p = lens.project(hit, f64::from(Camera::NEAR_M), f64::from(Camera::FAR_M))?;
            Some((pose, DVec2::new(p.x, p.y) - points[1]))
        };
        let step = (max_move * 0.0002).clamp(0.02, 0.5);
        Ok(solve(start, step, max_move, evaluate)
            .map(|(pose, _)| pose)
            .unwrap_or(*to))
    }

    /// Fit the rendered terrain footprint in the rectangle remaining after both current
    /// camera padding and the fit-only insets. The latter do not persist on the camera.
    pub fn fit_bounds(
        &self,
        base: &CameraPose,
        viewport: Viewport,
        limits: CameraLimits,
        [[w, s], [e, n]]: [LngLat; 2],
        options: BoundsOptions,
    ) -> Result<Option<CameraPose>> {
        viewport.check()?;
        limits.check()?;
        options.padding.check()?;
        ensure!(
            geographic([w, s]) && geographic([e, n]) && s <= n && w <= e && e - w <= 180.,
            "invalid campus bounds; expected southwest and northeast"
        );
        if let Some(max) = options.max_zoom {
            ensure!(max.is_finite(), "invalid fit maxZoom");
        }
        let max = limits
            .max_zoom
            .min(options.max_zoom.unwrap_or(limits.max_zoom));
        let t = base.updated(
            CameraUpdate {
                bearing: Some(options.bearing.unwrap_or(0.)),
                pitch: options.pitch,
                ..Default::default()
            },
            limits,
        )?;
        let low = DVec2::new(
            t.padding.left + options.padding.left,
            t.padding.top + options.padding.top,
        );
        let high = DVec2::new(
            viewport.width - t.padding.right - options.padding.right,
            viewport.height - t.padding.bottom - options.padding.bottom,
        );
        if (high - low).min_element() <= 0. || max < limits.min_zoom {
            return Ok(None);
        }
        let center = (high + low) * 0.5;
        let dimensions = (high - low) * 0.5;
        let corners =
            [[w, s], [e, s], [e, n], [w, n]].map(|p| DVec2::from_array(self.local_xy(p).unwrap()));
        let from = (corners[0] + corners[2]) * 0.5;
        let mut ground: Vec<DVec3> = corners
            .iter()
            .map(|xy| xy.extend(self.terrain.height(xy.to_array()).unwrap_or(0.)))
            .collect();
        if e > w && n > s {
            let a = corners.iter().copied().reduce(DVec2::min).unwrap();
            let b = corners.iter().copied().reduce(DVec2::max).unwrap();
            // A perspective projection has its extrema at clipped face vertices.
            // Clip the actual eager surface to the local footprint (no elevation guessing).
            for tri in self.terrain.triangles_in([a.x, a.y, b.x, b.y]) {
                clipped_vertices(tri.map(DVec3::from_array), corners, &mut ground);
            }
        }
        for i in 1..8 {
            let k = f64::from(i) / 8.;
            for (a, b) in [
                (corners[0], corners[1]),
                (corners[1], corners[2]),
                (corners[2], corners[3]),
                (corners[3], corners[0]),
            ] {
                let p = a.lerp(b, k);
                ground.push(p.extend(self.terrain.height(p.to_array()).unwrap_or(0.)));
            }
        }
        let fit = |zoom| -> Option<CameraPose> {
            let measure = |xy: DVec2| {
                let pose = CameraPose {
                    center: self.lng_lat(xy.to_array())?,
                    zoom,
                    ..t
                };
                let lens = Lens::new(&self.scene_camera(&pose, viewport).ok()?, viewport);
                let mut lo = DVec2::splat(f64::INFINITY);
                let mut hi = -lo;
                for p in &ground {
                    let p = lens.project(*p, MIN_FIT_DEPTH, f64::INFINITY)?;
                    let p = DVec2::new(p.x, p.y);
                    lo = lo.min(p);
                    hi = hi.max(p);
                }
                Some(((pose, (hi - lo) * 0.5), (lo + hi) * 0.5 - center))
            };
            let metres = self
                .scene_camera(
                    &CameraPose {
                        center: self.lng_lat(from.to_array())?,
                        zoom,
                        ..t
                    },
                    viewport,
                )
                .ok()
                .map(|cam| {
                    (f64::from(cam.position[2])
                        - self.terrain.height(from.to_array()).unwrap_or(0.))
                    .abs()
                })
                .unwrap_or(1.);
            let step = (metres * 0.0002).clamp(0.02, 4.);
            let ((pose, width), error) = solve(from, step, metres.max(2.) * 6., measure)?;
            ((width + error.abs() - dimensions).max_element() <= FIT_TOLERANCE_PX)
                .then_some(pose)
        };
        if let Some(pose) = fit(max) {
            return Ok(Some(pose));
        }
        let (mut low, mut high) = (limits.min_zoom, max);
        let mut best = fit(low);
        for _ in 0..24 {
            let mid = (low + high) * 0.5;
            if let Some(candidate) = fit(mid) {
                best = Some(candidate);
                low = mid;
            } else {
                high = mid;
            }
        }
        Ok(best)
    }
}

// A damped two-dimensional Newton iteration. The rendered terrain is piecewise
// linear; checking the real residual keeps movement stable across slope breaks.
fn solve<T>(
    initial: DVec2,
    step: f64,
    limit: f64,
    measure: impl Fn(DVec2) -> Option<(T, DVec2)>,
) -> Option<(T, DVec2)> {
    let mut center = initial;
    let mut best = measure(center)?;
    for _ in 0..10 {
        let err = best.1;
        if err.length() <= FIT_TOLERANCE_PX {
            break;
        }
        let derivative = |d: DVec2| {
            measure(center + d)
                .map(|p| (p.1 - err) / step)
                .or_else(|| measure(center - d).map(|p| (err - p.1) / step))
        };
        let (Some(dx), Some(dy)) = (
            derivative(DVec2::new(step, 0.)),
            derivative(DVec2::new(0., step)),
        ) else {
            break;
        };
        let det = dx.perp_dot(dy);
        if det.abs() < 1e-12 {
            break;
        }
        let correction = -DVec2::new(err.perp_dot(dy), dx.perp_dot(err)) / det;
        if !correction.is_finite() {
            break;
        }
        let correction = correction.clamp_length_max(limit);
        let mut accepted = false;
        for factor in [1., 0.5, 0.25, 0.125, 0.0625] {
            let next = center + correction * factor;
            if (next - initial).length() > limit {
                continue;
            }
            if let Some(candidate) = measure(next) {
                if candidate.1.length_squared() < err.length_squared() {
                    center = next;
                    best = candidate;
                    accepted = true;
                    break;
                }
            }
        }
        if !accepted {
            break;
        }
    }
    Some(best)
}

fn clipped_vertices(tri: [DVec3; 3], polygon: [DVec2; 4], to: &mut Vec<DVec3>) {
    let mut face = [DVec3::ZERO; 8];
    let mut scratch = [DVec3::ZERO; 8];
    let mut count = 3;
    face[..3].copy_from_slice(&tri);
    for i in 0..4 {
        if count == 0 {
            return;
        }
        let start = polygon[i];
        let edge = polygon[(i + 1) % 4] - start;
        let side = |p: DVec3| edge.perp_dot(p.truncate() - start);
        let mut previous = face[count - 1];
        let mut prev_d = side(previous);
        let mut out = 0;
        for &point in &face[..count] {
            let d = side(point);
            if (d < 0. && prev_d > 0.) || (d > 0. && prev_d < 0.) {
                scratch[out] = previous.lerp(point, prev_d / (prev_d - d));
                out += 1;
            }
            if d >= 0. {
                scratch[out] = point;
                out += 1;
            }
            previous = point;
            prev_d = d;
        }
        count = out;
        std::mem::swap(&mut face, &mut scratch);
    }
    to.extend_from_slice(&face[..count]);
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TransitionKind {
    Ease,
    Fly,
}

/// Clock-free animation. Pass elapsed host milliseconds to obtain the same camera on every target.
pub struct CameraTransition {
    from: CameraPose,
    to: CameraPose,
    duration: f64,
    mercator: [DVec2; 2],
    fly: Option<Fly>,
}
struct Fly {
    r: [f64; 2],
    path: f64,
    rho: f64,
}
impl CameraTransition {
    pub fn new(
        from: CameraPose,
        to: CameraPose,
        kind: TransitionKind,
        duration_ms: f64,
        curve: f64,
    ) -> Result<Self> {
        Self::with_viewport(
            from,
            to,
            kind,
            Some(duration_ms),
            curve,
            Viewport::pixels(1024, 768),
        )
    }
    pub fn with_viewport(
        from: CameraPose,
        to: CameraPose,
        kind: TransitionKind,
        duration_ms: Option<f64>,
        curve: f64,
        viewport: Viewport,
    ) -> Result<Self> {
        viewport.check()?;
        let from = from.updated(CameraUpdate::default(), ABSOLUTE)?;
        let to = to.updated(CameraUpdate::default(), ABSOLUTE)?;
        ensure!(
            curve.is_finite() && curve > 0. && duration_ms.is_none_or(|d| d.is_finite() && d >= 0.),
            "duration must be nonnegative and curve positive"
        );
        let merc =
            |[lon, lat]: LngLat| DVec2::new(lon / 360., lat.to_radians().tan().asinh() / TAU);
        let a = merc(from.center);
        let b = merc([
            from.center[0] + wrap(to.center[0] - from.center[0]),
            to.center[1],
        ]);
        let span = viewport.width.max(viewport.height);
        let path = (b - a).length() * 512. * from.zoom.exp2() / span;
        let w1 = (from.zoom - to.zoom).exp2();
        let fly = if kind == TransitionKind::Fly && path * span > 0.000002 {
            // Hyperbolic smooth zoom/pan curve of van Wijk and Nuij (2003).
            let d = curve * curve * path;
            let span_change = w1 * w1 - 1.;
            let r = [
                -((span_change + d * d) / (2. * d)).asinh(),
                -((span_change - d * d) / (2. * w1 * d)).asinh(),
            ];
            (r.iter().all(|x| x.is_finite()) && (r[1] - r[0]).abs() >= 1e-9).then_some(Fly {
                r,
                path,
                rho: curve,
            })
        } else {
            None
        };
        let duration = duration_ms.unwrap_or_else(|| match (&fly, kind) {
            (Some(f), _) => 1000. * (f.r[1] - f.r[0]).abs() / (1.2 * f.rho),
            (None, TransitionKind::Fly) if (1. - w1).abs() >= 1e-6 => {
                1000. * w1.ln().abs() / (1.2 * curve)
            }
            _ => 500.,
        });
        ensure!(duration.is_finite(), "invalid camera animation duration");
        Ok(Self {
            from,
            to,
            duration,
            mercator: [a, b],
            fly,
        })
    }
    pub fn duration_ms(&self) -> f64 {
        self.duration
    }
    pub fn at(&self, elapsed_ms: f64) -> CameraPose {
        if self.duration == 0. || elapsed_ms >= self.duration {
            return self.to;
        }
        if !elapsed_ms.is_finite() || elapsed_ms <= 0. {
            return self.from;
        }
        let t = easing(elapsed_ms / self.duration);
        let (spatial, zoom) = self.fly.as_ref().map_or_else(
            || (t, mix(self.from.zoom, self.to.zoom, t)),
            |f| {
                let r = mix(f.r[0], f.r[1], t);
                let u = (r - f.r[0]).sinh() / r.cosh() / (f.rho * f.rho * f.path);
                (
                    u.clamp(0., 1.),
                    self.from.zoom + (r.cosh() / f.r[0].cosh()).log2(),
                )
            },
        );
        let [lon, y] = self.mercator[0].lerp(self.mercator[1], spatial).to_array();
        CameraPose {
            center: [wrap(lon * 360.), (y * TAU).sinh().atan().to_degrees()],
            zoom,
            bearing: wrap(self.from.bearing + wrap(self.to.bearing - self.from.bearing) * t),
            pitch: mix(self.from.pitch, self.to.pitch, t),
            padding: self.from.padding.mix(self.to.padding, t),
        }
    }
}
fn mix(a: f64, b: f64, t: f64) -> f64 {
    a + (b - a) * t
}
fn easing(t: f64) -> f64 {
    // CSS "ease": solve x on the cubic before evaluating y.
    let cubic = |s: f64, a: f64, b: f64| 3. * (1. - s) * s * ((1. - s) * a + s * b) + s.powi(3);
    let (mut a, mut b) = (0., 1.);
    for _ in 0..25 {
        let m = (a + b) * 0.5;
        if cubic(m, 0.25, 0.25) < t {
            a = m;
        } else {
            b = m;
        }
    }
    cubic((a + b) * 0.5, 0.1, 1.)
}
fn geographic([lon, lat]: LngLat) -> bool {
    lon.is_finite() && lat.abs() <= MAX_LAT
}
fn wrap(v: f64) -> f64 {
    if (-180. ..180.).contains(&v) {
        v
    } else {
        (v + 180.).rem_euclid(360.) - 180.
    }
}

// EPSG:32650 transverse Mercator; the supported map is the campus and its context.
fn utm([lng, lat]: LngLat) -> DVec2 {
    const A: f64 = 6378137.;
    const F: f64 = 1. / 298.257223563;
    const E2: f64 = F * (2. - F);
    const E4: f64 = E2 * E2;
    const E6: f64 = E4 * E2;
    const EP2: f64 = E2 / (1. - E2);
    const SCALE: f64 = 0.9996;
    let l = wrap(lng - 117.).to_radians();
    let t = lat.to_radians();
    let (s, c) = t.sin_cos();
    let n = A / (1. - E2 * s * s).sqrt();
    let tt = t.tan().powi(2);
    let cc = EP2 * c * c;
    let aa = c * l;
    let m = A
        * ((1. - E2 / 4. - 3. * E4 / 64. - 5. * E6 / 256.) * t
            - (3. * E2 / 8. + 3. * E4 / 32. + 45. * E6 / 1024.) * (2. * t).sin()
            + (15. * E4 / 256. + 45. * E6 / 1024.) * (4. * t).sin()
            - 35. * E6 / 3072. * (6. * t).sin());
    DVec2::new(
        500000.
            + SCALE
                * n
                * (aa
                    + (1. - tt + cc) * aa.powi(3) / 6.
                    + (5. - 18. * tt + tt * tt + 72. * cc - 58. * EP2) * aa.powi(5) / 120.),
        SCALE
            * (m + n
                * t.tan()
                * (aa.powi(2) / 2.
                    + (5. - tt + 9. * cc + 4. * cc * cc) * aa.powi(4) / 24.
                    + (61. - 58. * tt + tt * tt + 600. * cc - 330. * EP2) * aa.powi(6) / 720.)),
    )
}
fn unutm(xy: DVec2) -> Option<LngLat> {
    if !xy.is_finite() {
        return None;
    }
    let lat = (xy.y / 110850.).clamp(-MAX_LAT, MAX_LAT);
    let mut guess = DVec2::new(
        117. + (xy.x - 500000.) / (111320. * lat.to_radians().cos()),
        lat,
    );
    for _ in 0..7 {
        let p = utm(guess.to_array());
        let diff = xy - p;
        if diff.length_squared() < 1e-14 {
            let g = [wrap(guess.x), guess.y];
            return geographic(g).then_some(g);
        }
        let d = DELTA_DEG;
        let e = utm([guess.x + d, guess.y]) - p;
        let n = utm([guess.x, guess.y + d]) - p;
        let denom = e.perp_dot(n);
        if denom.abs() < 1e-10 {
            return None;
        }
        guess += DVec2::new(diff.perp_dot(n), e.perp_dot(diff)) * d / denom;
        if !guess.is_finite() {
            return None;
        }
    }
    None
}
