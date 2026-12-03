//! Shared renderer on a retained Android Surface, loaded through UniFFI.
use crate::{file_range::FileRange, window};
use anyhow::{ensure, Context, Result};
use glam::Vec3;
use std::{sync::Mutex, time::Instant};
use twinview::{
    gpu::Renderer,
    scene::{sun, Camera, Manifest, Scene},
};

#[derive(Debug, thiserror::Error, uniffi::Error)]
pub enum TwinRenderError {
    #[error("{reason}")]
    Failed { reason: String },
}

impl From<anyhow::Error> for TwinRenderError {
    fn from(value: anyhow::Error) -> Self {
        Self::Failed {
            reason: format!("{value:#}"),
        }
    }
}

#[derive(uniffi::Record)]
pub struct PresentedFrame {
    pub first: bool,
    pub adapter: String,
    pub width: u32,
    pub height: u32,
    pub draws: u32,
    pub eager_wire_bytes: u64,
    pub elapsed_ms: f64,
    pub more_visible: bool,
}

struct Attached {
    // Drop the surface and GPU before dropping the NDK reference.
    surface: wgpu::Surface<'static>,
    gpu: Renderer,
    config: wgpu::SurfaceConfiguration,
    _window: window::NativeWindow,
    presented: bool,
}

fn dimensions(width: u32, height: u32) -> Result<()> {
    ensure!(
        (1..=4096).contains(&width) && (1..=4096).contains(&height),
        "invalid Android render viewport"
    );
    Ok(())
}

impl Attached {
    fn new(window: window::NativeWindow, scene: &Scene, width: u32, height: u32) -> Result<Self> {
        dimensions(width, height)?;
        let instance = wgpu::Instance::new(wgpu::InstanceDescriptor {
            backends: wgpu::Backends::VULKAN,
            ..Default::default()
        });
        // SAFETY: Attached owns the window reference until after its wgpu surface drops.
        let surface = unsafe { instance.create_surface_unsafe(window.handles()) }
            .context("create Android Vulkan surface")?;
        let (gpu, config) = pollster::block_on(Renderer::create(
            &instance,
            Some(&surface),
            scene,
            width,
            height,
        ))
        .context("initialize Android renderer")?;
        Ok(Self {
            surface,
            gpu,
            config: config.context("Android Vulkan surface has no configuration")?,
            _window: window,
            presented: false,
        })
    }

    fn resize(&mut self, width: u32, height: u32) -> Result<()> {
        dimensions(width, height)?;
        if self.config.width != width || self.config.height != height {
            self.config.width = width;
            self.config.height = height;
            self.surface.configure(&self.gpu.device, &self.config);
            self.gpu.resize(width, height);
        }
        Ok(())
    }
}

struct State {
    pack: FileRange,
    scene: Scene,
    attached: Option<Attached>,
    camera: Camera,
    solar: Vec3,
    start: Instant,
}

impl State {
    fn open(
        manifest_json: &str,
        fd: i32,
        pack_offset: u64,
        pack_length: u64,
        camera_json: &str,
        iso_time: &str,
    ) -> Result<Self> {
        let start = Instant::now();
        let manifest: Manifest =
            serde_json::from_str(manifest_json).context("decode scene manifest")?;
        ensure!(
            manifest.pack_size()? == pack_length,
            "pack span length disagrees with asset"
        );
        let mut pack = FileRange::duplicate(fd, pack_offset, pack_length)?;
        let eager = manifest.eager.read(&mut pack)?;
        let scene = Scene::from_manifest(manifest, &eager)?;
        let camera: Camera = serde_json::from_str(camera_json).context("decode frame camera")?;
        camera.check()?;
        Ok(Self {
            pack,
            scene,
            attached: None,
            camera,
            solar: sun(iso_time)?,
            start,
        })
    }

    fn frame(&mut self) -> Result<Option<PresentedFrame>> {
        let Some(view) = &mut self.attached else {
            return Ok(None);
        };
        let target = match view.surface.get_current_texture() {
            Ok(texture) => texture,
            Err(wgpu::SurfaceError::Lost | wgpu::SurfaceError::Outdated) => {
                view.surface.configure(&view.gpu.device, &view.config);
                return Ok(None);
            }
            Err(wgpu::SurfaceError::Timeout) => return Ok(None),
            Err(error) => return Err(error).context("acquire Android frame"),
        };
        let camera = &mut self.camera;
        camera.width = view.config.width;
        camera.height = view.config.height;
        let first = !view.presented;
        if !first {
            if let Some(id) = self.scene.visible(camera).into_iter().next() {
                if !self.scene.has_palette() {
                    let bytes = self.scene.manifest.palette.span.read(&mut self.pack)?;
                    self.scene.set_palette(&bytes)?;
                }
                let bytes = self.scene.manifest.chunks[id].span.read(&mut self.pack)?;
                self.scene.add(id, &bytes)?;
                view.gpu.reload(&self.scene);
            }
        }
        let texture_view = target.texture.create_view(&Default::default());
        let draws = view.gpu.draw(
            &texture_view,
            camera,
            self.solar,
            self.start.elapsed().as_secs_f32(),
        );
        target.present();
        view.presented = true;
        view.gpu.device.poll(wgpu::Maintain::Poll);
        Ok(Some(PresentedFrame {
            first,
            adapter: view.gpu.adapter_name.clone(),
            width: camera.width,
            height: camera.height,
            draws,
            eager_wire_bytes: self.scene.manifest.eager.length,
            elapsed_ms: self.start.elapsed().as_secs_f64() * 1000.0,
            more_visible: !self.scene.visible(camera).is_empty(),
        }))
    }
}

#[derive(uniffi::Object)]
pub struct TwinRenderer {
    state: Mutex<State>,
}

impl TwinRenderer {
    fn state(&self) -> Result<std::sync::MutexGuard<'_, State>> {
        self.state
            .lock()
            .ok()
            .context("Android renderer state is unavailable")
    }
}

#[uniffi::export]
impl TwinRenderer {
    #[uniffi::constructor]
    pub fn open_asset(
        manifest_json: String,
        fd: i32,
        pack_offset: u64,
        pack_length: u64,
        camera_json: String,
        iso_time: String,
    ) -> std::result::Result<Self, TwinRenderError> {
        Ok(Self {
            state: Mutex::new(State::open(
                &manifest_json,
                fd,
                pack_offset,
                pack_length,
                &camera_json,
                &iso_time,
            )?),
        })
    }

    pub fn attach(
        &self,
        surface_token: u64,
        width: u32,
        height: u32,
    ) -> std::result::Result<(), TwinRenderError> {
        let window =
            window::take(surface_token).context("Android window token is missing or consumed")?;
        let mut state = self.state()?;
        state.attached = None;
        state.attached = Some(Attached::new(window, &state.scene, width, height)?);
        Ok(())
    }

    pub fn resize(&self, width: u32, height: u32) -> std::result::Result<(), TwinRenderError> {
        if let Some(view) = &mut self.state()?.attached {
            view.resize(width, height)?;
        }
        Ok(())
    }

    pub fn draw_frame(&self) -> std::result::Result<Option<PresentedFrame>, TwinRenderError> {
        Ok(self.state()?.frame()?)
    }

    pub fn detach(&self) -> std::result::Result<(), TwinRenderError> {
        self.state()?.attached = None;
        Ok(())
    }
}
