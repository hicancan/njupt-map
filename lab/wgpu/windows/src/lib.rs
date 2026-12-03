//! WinUI owns the control and its thread; the desktop kernel owns the DX12
//! surface, shared scene and progressively loaded GPU resources.
#![cfg(target_os = "windows")]
mod panel;

use anyhow::{ensure, Context, Result};
use glam::Vec3;
use panel::Panel;
use std::{
    any::Any,
    cell::RefCell,
    ffi::c_void,
    io::Cursor,
    panic::{catch_unwind, AssertUnwindSafe},
    ptr, slice, str,
    thread::{self, ThreadId},
    time::Instant,
};
use twinview::{
    gpu::Renderer,
    scene::{sun, Camera, Manifest, Scene},
};

const ABI: u32 = 1;
const FAILED: i32 = -1;
const MAX_MANIFEST: usize = 32 * 1024 * 1024;
const MAX_PACK: usize = 512 * 1024 * 1024;
const NO_ENTITY: u32 = u32::MAX;

thread_local! {
    static LAST_ERROR: RefCell<String> = const { RefCell::new(String::new()) };
}

#[repr(C)]
pub struct FrameStats {
    pub frames: u64,
    pub triangles: u64,
    pub chunks: u32,
    pub draws: u32,
}

#[repr(C)]
pub struct View {
    pub position: [f32; 3],
    pub quaternion: [f32; 4],
    pub fov_v_deg: f32,
}

impl View {
    fn camera(&self, width: u32, height: u32) -> Result<Camera> {
        let camera = Camera {
            position: self.position,
            quaternion: self.quaternion,
            fov_v_deg: self.fov_v_deg,
            ..Camera::looking(Vec3::new(0., -1., 1.), Vec3::ZERO, width, height)
        };
        camera.check()?;
        Ok(camera)
    }
}

pub struct Session {
    // Drop the surface before the panel reference, so the panel remains valid
    // for every call made by the surface backend.
    surface: wgpu::Surface<'static>,
    panel: Panel,
    gpu: Renderer,
    config: wgpu::SurfaceConfiguration,
    scene: Scene,
    pack: Cursor<Vec<u8>>,
    camera: Camera,
    light: Vec3,
    owner: ThreadId,
    started: Instant,
    frames: u64,
    draws: u32,
    chunks: u32,
}

fn panic_text(value: Box<dyn Any + Send>) -> String {
    value
        .downcast_ref::<String>()
        .cloned()
        .or_else(|| value.downcast_ref::<&str>().map(|s| s.to_string()))
        .unwrap_or_else(|| "unexpected renderer failure".into())
}

fn guard<T>(on_error: T, work: impl FnOnce() -> Result<T>) -> T {
    let failure = match catch_unwind(AssertUnwindSafe(work)) {
        Ok(Ok(value)) => return value,
        Ok(Err(e)) => format!("{e:#}"),
        Err(e) => panic_text(e),
    };
    LAST_ERROR.with(|text| *text.borrow_mut() = failure);
    on_error
}

unsafe fn input<'a, T>(data: *const T, len: usize, maximum: usize) -> Result<&'a [T]> {
    ensure!(len <= maximum, "input exceeds length limit");
    if len == 0 {
        return Ok(&[]);
    }
    ensure!(!data.is_null() && data.is_aligned(), "invalid input buffer");
    Ok(slice::from_raw_parts(data, len))
}

fn size(width: u32, height: u32, scale: [f32; 2]) -> Result<()> {
    ensure!(
        (1..=16_384).contains(&width)
            && (1..=16_384).contains(&height)
            && scale
                .iter()
                .all(|s| s.is_finite() && (0.1..=8.).contains(s)),
        "invalid panel extent or composition scale"
    );
    Ok(())
}

impl Session {
    unsafe fn create(
        panel: *mut c_void,
        manifest: &[u8],
        archive: &[u8],
        width: u32,
        height: u32,
        scale: [f32; 2],
        view: &View,
        iso: &str,
    ) -> Result<Self> {
        ensure!(
            !panel.is_null(),
            "the panel has no native composition interface"
        );
        size(width, height, scale)?;
        let camera = view.camera(width, height)?;
        let light = sun(iso)?;
        let manifest: Manifest =
            serde_json::from_slice(manifest).context("reading campus twin manifest")?;
        ensure!(
            manifest.pack_size()? == archive.len() as u64,
            "pack size disagrees with manifest"
        );
        let mut pack = Cursor::new(archive.to_vec());
        let eager = manifest.eager.read(&mut pack)?;
        let scene = Scene::from_manifest(manifest, &eager)?;
        let panel = Panel::new(panel, scale);
        let instance = wgpu::Instance::new(wgpu::InstanceDescriptor {
            backends: wgpu::Backends::DX12,
            ..Default::default()
        });
        let surface = instance.create_surface_unsafe(panel.target())?;
        let (gpu, config) = pollster::block_on(Renderer::create(
            &instance,
            Some(&surface),
            &scene,
            width,
            height,
        ))?;
        let config = config.context("DX12 panel has no surface configuration")?;
        Ok(Self {
            surface,
            panel,
            gpu,
            config,
            scene,
            pack,
            camera,
            light,
            owner: thread::current().id(),
            started: Instant::now(),
            frames: 0,
            draws: 0,
            chunks: 0,
        })
    }

    unsafe fn from_handle<'a>(handle: *mut Self) -> Result<&'a mut Self> {
        let current = handle.as_ref().context("no active campus view")?;
        ensure!(
            current.owner == thread::current().id(),
            "campus view must run on the panel thread"
        );
        Ok(&mut *handle)
    }

    fn resize(&mut self, width: u32, height: u32, scale: [f32; 2]) -> Result<()> {
        size(width, height, scale)?;
        if (self.config.width, self.config.height) != (width, height) {
            self.config.width = width;
            self.config.height = height;
            self.surface.configure(&self.gpu.device, &self.config);
            self.gpu.resize(width, height);
            self.camera.width = width;
            self.camera.height = height;
        }
        self.panel.set_scale(scale)
    }

    fn stream_one(&mut self) -> Result<()> {
        let Some(id) = self.scene.visible(&self.camera).first().copied() else {
            return Ok(());
        };
        if !self.scene.has_palette() {
            let palette = self.scene.manifest.palette.span.read(&mut self.pack)?;
            self.scene.set_palette(&palette)?;
        }
        let chunk = self.scene.manifest.chunks[id].span.read(&mut self.pack)?;
        self.scene.add(id, &chunk)?;
        self.chunks += 1;
        self.gpu.reload(&self.scene);
        Ok(())
    }

    fn draw(&mut self) -> Result<i32> {
        let frame = match self.surface.get_current_texture() {
            Ok(frame) => frame,
            Err(wgpu::SurfaceError::Lost | wgpu::SurfaceError::Outdated) => {
                self.surface.configure(&self.gpu.device, &self.config);
                return Ok(0);
            }
            Err(wgpu::SurfaceError::Timeout) => return Ok(0),
            Err(e) => return Err(e.into()),
        };
        if self.frames > 0 {
            self.stream_one()?;
        }
        let target = frame.texture.create_view(&Default::default());
        self.draws = self.gpu.draw(
            &target,
            &self.camera,
            self.light,
            self.started.elapsed().as_secs_f32(),
        );
        frame.present();
        self.frames += 1;
        Ok(1)
    }
}

#[no_mangle]
pub extern "C" fn twinview_native_abi_version() -> u32 {
    ABI
}

#[no_mangle]
pub unsafe extern "C" fn twinview_native_create(
    panel: *mut c_void,
    manifest: *const u8,
    manifest_len: usize,
    pack: *const u8,
    pack_len: usize,
    width: u32,
    height: u32,
    scale_x: f32,
    scale_y: f32,
    view: *const View,
    iso: *const u8,
    iso_len: usize,
) -> *mut Session {
    guard(ptr::null_mut(), || {
        let manifest = input(manifest, manifest_len, MAX_MANIFEST)?;
        let pack = input(pack, pack_len, MAX_PACK)?;
        Ok(Box::into_raw(Box::new(Session::create(
            panel,
            manifest,
            pack,
            width,
            height,
            [scale_x, scale_y],
            view.as_ref().context("missing initial view")?,
            str::from_utf8(input(iso, iso_len, 128)?)?,
        )?)))
    })
}

#[no_mangle]
pub unsafe extern "C" fn twinview_native_destroy(handle: *mut Session) -> i32 {
    guard(FAILED, || {
        if !handle.is_null() {
            Session::from_handle(handle)?;
            drop(Box::from_raw(handle));
        }
        Ok(0)
    })
}

#[no_mangle]
pub unsafe extern "C" fn twinview_native_resize(
    handle: *mut Session,
    width: u32,
    height: u32,
    scale_x: f32,
    scale_y: f32,
) -> i32 {
    guard(FAILED, || {
        Session::from_handle(handle)?.resize(width, height, [scale_x, scale_y])?;
        Ok(0)
    })
}

#[no_mangle]
pub unsafe extern "C" fn twinview_native_present(handle: *mut Session) -> i32 {
    guard(FAILED, || Session::from_handle(handle)?.draw())
}

#[no_mangle]
pub unsafe extern "C" fn twinview_native_set_view(handle: *mut Session, view: *const View) -> i32 {
    guard(FAILED, || {
        let v = view.as_ref().context("missing view")?;
        let s = Session::from_handle(handle)?;
        s.camera = v.camera(s.config.width, s.config.height)?;
        Ok(0)
    })
}

#[no_mangle]
pub unsafe extern "C" fn twinview_native_set_time(
    handle: *mut Session,
    iso: *const u8,
    n: usize,
) -> i32 {
    guard(FAILED, || {
        Session::from_handle(handle)?.light = sun(str::from_utf8(input(iso, n, 128)?)?)?;
        Ok(0)
    })
}

#[no_mangle]
pub unsafe extern "C" fn twinview_native_set_lights(
    handle: *mut Session,
    rooms: *const u32,
    n: usize,
) -> i32 {
    guard(FAILED, || {
        let s = Session::from_handle(handle)?;
        let indices: Vec<_> = input(rooms, n, s.scene.manifest.rooms.len())?
            .iter()
            .map(|&i| i as usize)
            .collect();
        s.scene.set_lights(&indices)?;
        s.gpu.reload(&s.scene);
        Ok(0)
    })
}

#[no_mangle]
pub unsafe extern "C" fn twinview_native_pick(
    handle: *mut Session,
    x: f32,
    y: f32,
    out: *mut u32,
) -> i32 {
    guard(FAILED, || {
        let s = Session::from_handle(handle)?;
        let out = out.as_mut().context("missing pick output")?;
        ensure!(
            (0. ..=1.).contains(&x) && (0. ..=1.).contains(&y),
            "invalid normalized pick point"
        );
        *out = s
            .gpu
            .pick(&s.camera, x, y)
            .map(u32::from)
            .unwrap_or(NO_ENTITY);
        Ok(0)
    })
}

#[no_mangle]
pub unsafe extern "C" fn twinview_native_stats(handle: *mut Session, out: *mut FrameStats) -> i32 {
    guard(FAILED, || {
        let s = Session::from_handle(handle)?;
        *out.as_mut().context("missing frame stats output")? = FrameStats {
            frames: s.frames,
            triangles: s.gpu.triangles(),
            chunks: s.chunks,
            draws: s.draws,
        };
        Ok(0)
    })
}

unsafe fn copy_text(text: &str, out: *mut u8, capacity: usize) -> usize {
    if !out.is_null() && capacity > 0 {
        let size = text.len().min(capacity - 1);
        ptr::copy_nonoverlapping(text.as_ptr(), out, size);
        *out.add(size) = 0;
    }
    text.len() + 1
}

#[no_mangle]
pub unsafe extern "C" fn twinview_native_adapter(
    handle: *mut Session,
    out: *mut u8,
    capacity: usize,
) -> usize {
    guard(0, || {
        Ok(copy_text(
            &Session::from_handle(handle)?.gpu.adapter_name,
            out,
            capacity,
        ))
    })
}

#[no_mangle]
pub unsafe extern "C" fn twinview_native_last_error(out: *mut u8, capacity: usize) -> usize {
    LAST_ERROR.with(|text| copy_text(&text.borrow(), out, capacity))
}
