#[cfg(target_os = "android")]
mod android;
#[cfg(target_arch = "wasm32")]
mod browser;
pub mod camera;
pub mod gpu;
pub mod look;
pub mod scene;
pub mod terrain;
pub fn orbit(seconds: f32, w: u32, h: u32) -> scene::Camera {
    let a = seconds * std::f32::consts::TAU / 30.;
    let target = glam::Vec3::new(-40., -545., 8.);
    scene::Camera::looking(
        target + glam::Vec3::new(a.sin() * 160., -a.cos() * 160., 105.),
        target,
        w,
        h,
    )
}
