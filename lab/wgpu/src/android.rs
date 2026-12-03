//! NativeActivity host. The renderer and NJTS decoder are shared with desktop.
use crate::{
    gpu::Renderer,
    scene::{sun, Camera, Manifest, Scene, Span},
};
use anyhow::{ensure, Context, Result};
use glam::{Quat, Vec2, Vec3};
use std::{
    collections::BTreeMap,
    ffi::{c_char, CString},
    io::{Read, Seek, SeekFrom},
    sync::Arc,
    time::{Duration, Instant},
};
use winit::{
    application::ApplicationHandler,
    event::{ElementState, Touch, TouchPhase, WindowEvent},
    event_loop::{ActiveEventLoop, ControlFlow, EventLoop},
    keyboard::{KeyCode, PhysicalKey},
    platform::android::{activity::AndroidApp, EventLoopBuilderExtAndroid},
    window::{Fullscreen, Window, WindowId},
};

const CLOCKS: [&str; 3] = [
    "2026-09-21T12:00:00+08:00",
    "2026-09-21T17:30:00+08:00",
    "2026-09-21T20:00:00+08:00",
];
#[link(name = "log")]
extern "C" {
    fn __android_log_write(priority: i32, tag: *const c_char, message: *const c_char) -> i32;
}
fn log(priority: i32, message: impl AsRef<str>) {
    if let Ok(message) = CString::new(message.as_ref()) {
        // Android copies both strings within the call.
        unsafe { __android_log_write(priority, c"XianlinWgpu".as_ptr(), message.as_ptr()) };
    }
}

trait ReadSeek: Read + Seek {}
impl<T: Read + Seek> ReadSeek for T {}
fn span(reader: &mut dyn ReadSeek, range: &Span) -> Result<Vec<u8>> {
    let mut bytes = vec![0; range.length.try_into()?];
    reader.seek(SeekFrom::Start(range.offset))?;
    reader.read_exact(&mut bytes)?;
    Ok(bytes)
}

struct Offline {
    file: Box<dyn ReadSeek>,
    scene: Scene,
    rooms: Vec<usize>,
    ranges: usize,
}
impl Offline {
    fn open(app: &AndroidApp) -> Result<Self> {
        let assets = app.asset_manager();
        let mut manifest = String::new();
        assets
            .open(c"data/manifest.json")
            .context("APK lacks manifest")?
            .read_to_string(&mut manifest)?;
        let model: Manifest = serde_json::from_str(&manifest)?;
        ensure!(model.pack == "twin.pack", "unexpected APK pack name");
        let mut file = assets
            .open(c"data/twin.pack")
            .context("APK lacks scene pack")?;
        let mut rooms = String::new();
        assets
            .open(c"data/night.json")
            .context("APK lacks room control")?
            .read_to_string(&mut rooms)?;
        Ok(Self {
            scene: Scene::new(&manifest, &span(&mut file, &model.eager)?)?,
            file: Box::new(file),
            rooms: serde_json::from_str(&rooms)?,
            ranges: 1,
        })
    }
    fn stream(&mut self, cam: &Camera) -> Result<bool> {
        let sections = self.scene.visible(cam);
        if !sections.is_empty() && !self.scene.has_palette() {
            let bytes = span(&mut *self.file, &self.scene.manifest.palette.span)?;
            self.scene.set_palette(&bytes)?;
            self.ranges += 1;
        }
        for &id in sections.iter().take(1) {
            let bytes = span(&mut *self.file, &self.scene.manifest.chunks[id].span)?;
            self.scene.add(id, &bytes)?;
            self.ranges += 1;
        }
        Ok(!sections.is_empty())
    }
}

struct Pose {
    focus: Vec3,
    yaw: f32,
    pitch: f32,
    radius: f32,
    fov: f32,
}
impl Pose {
    fn preset(gate: bool) -> Result<Self> {
        let cam: Camera = serde_json::from_str(if gate {
            include_str!("../benchmarks/round2/gate.json")
        } else {
            include_str!("../benchmarks/round2/teaching.json")
        })?;
        cam.check()?;
        let eye = Vec3::from_array(cam.position);
        let dir = Quat::from_array(cam.quaternion).normalize() * Vec3::NEG_Z;
        let aim_z = if gate { 0. } else { 8. };
        let radius = (aim_z - eye.z) / dir.z;
        let focus = eye + dir * radius;
        let d = eye - focus;
        Ok(Self {
            focus,
            yaw: d.x.atan2(-d.y),
            pitch: (d.z / radius).asin(),
            radius,
            fov: cam.fov_v_deg,
        })
    }
    fn camera(&self, width: u32, height: u32) -> Camera {
        let r = self.radius * self.pitch.cos();
        let offset = Vec3::new(
            r * self.yaw.sin(),
            -r * self.yaw.cos(),
            self.radius * self.pitch.sin(),
        );
        let mut camera = Camera::looking(self.focus + offset, self.focus, width, height);
        camera.fov_v_deg = self.fov;
        camera
    }
}

struct View {
    surface: wgpu::Surface<'static>,
    window: Arc<Window>,
    gpu: Renderer,
    config: wgpu::SurfaceConfiguration,
    stage: u8,
}
impl View {
    fn create(el: &ActiveEventLoop, scene: &Scene) -> Result<Self> {
        let window = Arc::new(
            el.create_window(
                Window::default_attributes()
                    .with_title("南邮仙林")
                    .with_fullscreen(Some(Fullscreen::Borderless(None))),
            )?,
        );
        let size = window.inner_size();
        let instance = wgpu::Instance::new(wgpu::InstanceDescriptor {
            backends: wgpu::Backends::VULKAN,
            ..Default::default()
        });
        let surface = instance.create_surface(window.clone())?;
        let (gpu, config) = pollster::block_on(Renderer::create(
            &instance,
            Some(&surface),
            scene,
            size.width.max(1),
            size.height.max(1),
        ))?;
        let config = config.context("Android Vulkan surface has no configuration")?;
        log(
            4,
            format!(
                "surface-created: {} {}x{}",
                gpu.adapter_name, config.width, config.height
            ),
        );
        Ok(Self {
            surface,
            window,
            gpu,
            config,
            stage: 0,
        })
    }
    fn resize(&mut self, w: u32, h: u32) {
        if w == 0 || h == 0 || (w == self.config.width && h == self.config.height) {
            return;
        }
        self.config.width = w;
        self.config.height = h;
        self.surface.configure(&self.gpu.device, &self.config);
        self.gpu.resize(w, h);
    }
}

struct App {
    offline: Offline,
    view: Option<View>,
    pose: Pose,
    time: usize,
    solar: Vec3,
    start: Instant,
    next: Instant,
    focused: bool,
    fingers: BTreeMap<u64, Vec2>,
    down: Option<Vec2>,
    last_tap: Option<(Instant, Vec2)>,
}
impl App {
    fn clock(&mut self, clock: usize) -> Result<()> {
        self.time = clock;
        self.solar = sun(CLOCKS[clock])?;
        self.offline
            .scene
            .set_lights(if clock == 2 { &self.offline.rooms } else { &[] })?;
        if let Some(v) = &mut self.view {
            v.gpu.reload(&self.offline.scene);
            v.window.request_redraw();
        }
        log(
            4,
            format!(
                "time={} rooms={}",
                CLOCKS[clock],
                if clock == 2 {
                    self.offline.rooms.len()
                } else {
                    0
                }
            ),
        );
        Ok(())
    }
    fn frame(&mut self) -> Result<()> {
        let Some(v) = &mut self.view else {
            return Ok(());
        };
        let cam = self.pose.camera(v.config.width, v.config.height);
        if v.stage > 0 && self.offline.stream(&cam)? {
            v.gpu.reload(&self.offline.scene);
        }
        let frame = match v.surface.get_current_texture() {
            Ok(frame) => frame,
            Err(wgpu::SurfaceError::Lost | wgpu::SurfaceError::Outdated) => {
                v.surface.configure(&v.gpu.device, &v.config);
                v.window.request_redraw();
                return Ok(());
            }
            Err(wgpu::SurfaceError::Timeout) => return Ok(()),
            Err(e) => return Err(e.into()),
        };
        let target = frame.texture.create_view(&Default::default());
        let draws = v.gpu.draw(
            &target,
            &cam,
            self.solar,
            self.start.elapsed().as_secs_f32(),
        );
        frame.present();
        if v.stage == 0 {
            v.stage = 1;
            v.window.request_redraw();
        } else if v.stage == 1 {
            v.stage = 2;
            log(
                4,
                format!(
                    "scene-ready: {} ranges={} triangles={} draws={}",
                    v.gpu.adapter_name,
                    self.offline.ranges,
                    v.gpu.triangles(),
                    draws
                ),
            );
        }
        if !self.offline.scene.visible(&cam).is_empty() {
            v.window.request_redraw();
        }
        Ok(())
    }
    fn touch(&mut self, touch: Touch) -> Result<()> {
        let Some(v) = &self.view else { return Ok(()) };
        let here = Vec2::new(touch.location.x as f32, touch.location.y as f32);
        let units = v.config.height.max(1) as f32;
        match touch.phase {
            TouchPhase::Started => {
                self.fingers.insert(touch.id, here);
                self.down = if self.fingers.len() == 1 {
                    Some(here)
                } else {
                    None
                };
            }
            TouchPhase::Moved => {
                let Some(pos) = self.fingers.get_mut(&touch.id) else {
                    return Ok(());
                };
                let old = std::mem::replace(pos, here);
                let delta = here - old;
                if self.fingers.len() == 1 {
                    self.pose.yaw -= delta.x * 3.5 / units;
                    self.pose.pitch = (self.pose.pitch + delta.y * 3.5 / units).clamp(0.08, 1.52);
                } else if self.fingers.len() == 2 {
                    let other = *self
                        .fingers
                        .iter()
                        .find(|(id, _)| **id != touch.id)
                        .unwrap()
                        .1;
                    self.pose.radius = (self.pose.radius * (other - old).length().max(8.)
                        / (other - here).length().max(8.))
                    .clamp(12., 1800.);
                    let right = Vec3::new(self.pose.yaw.cos(), self.pose.yaw.sin(), 0.);
                    let ahead = Vec3::Z.cross(right);
                    self.pose.focus +=
                        (-delta.x * right + delta.y * ahead) * (self.pose.radius / units * 0.6);
                }
                if self.down.is_some_and(|p| p.distance(here) > units * 0.018) {
                    self.down = None;
                }
                v.window.request_redraw();
            }
            TouchPhase::Ended => {
                self.fingers.remove(&touch.id);
                if self.fingers.is_empty()
                    && self
                        .down
                        .take()
                        .is_some_and(|p| p.distance(here) <= units * 0.018)
                {
                    if self.last_tap.is_some_and(|(t, p)| {
                        t.elapsed() <= Duration::from_millis(400) && p.distance(here) < units * 0.07
                    }) {
                        self.last_tap = None;
                        self.clock((self.time + 1) % CLOCKS.len())?;
                    } else {
                        self.last_tap = Some((Instant::now(), here));
                        let cam = self.pose.camera(v.config.width, v.config.height);
                        if let Some(id) =
                            v.gpu
                                .pick(&cam, here.x / v.config.width as f32, here.y / units)
                        {
                            log(
                                4,
                                format!(
                                    "picked: {}",
                                    self.offline.scene.manifest.buildings[id as usize]
                                ),
                            );
                        }
                    }
                }
            }
            TouchPhase::Cancelled => {
                self.fingers.remove(&touch.id);
                self.down = None;
            }
        }
        Ok(())
    }
}

impl ApplicationHandler for App {
    fn resumed(&mut self, el: &ActiveEventLoop) {
        if self.view.is_some() {
            return;
        }
        match View::create(el, &self.offline.scene) {
            Ok(v) => {
                v.window.request_redraw();
                self.view = Some(v);
            }
            Err(e) => {
                log(6, format!("startup failed: {e:#}"));
                el.exit();
            }
        }
    }
    fn suspended(&mut self, _: &ActiveEventLoop) {
        // Android destroys the window after suspend; release the swapchain now.
        self.view = None;
        self.focused = false;
        self.fingers.clear();
        self.down = None;
        self.last_tap = None;
    }
    fn about_to_wait(&mut self, el: &ActiveEventLoop) {
        let now = Instant::now();
        if let Some(v) = self.view.as_ref().filter(|_| self.focused) {
            if now >= self.next {
                v.window.request_redraw();
                self.next = now + Duration::from_millis(33);
            }
            el.set_control_flow(ControlFlow::WaitUntil(self.next));
        } else {
            el.set_control_flow(ControlFlow::Wait);
        }
    }
    fn window_event(&mut self, el: &ActiveEventLoop, id: WindowId, event: WindowEvent) {
        if !self.view.as_ref().is_some_and(|v| v.window.id() == id) {
            return;
        }
        let res = match event {
            WindowEvent::CloseRequested => {
                el.exit();
                Ok(())
            }
            WindowEvent::Resized(s) => {
                let v = self.view.as_mut().unwrap();
                v.resize(s.width, s.height);
                v.window.request_redraw();
                Ok(())
            }
            WindowEvent::Focused(f) => {
                self.focused = f;
                Ok(())
            }
            WindowEvent::RedrawRequested => self.frame(),
            WindowEvent::Touch(touch) => self.touch(touch),
            WindowEvent::KeyboardInput { event, .. }
                if event.state == ElementState::Pressed && !event.repeat =>
            {
                match event.physical_key {
                    PhysicalKey::Code(KeyCode::Digit1) => self.clock(0),
                    PhysicalKey::Code(KeyCode::Digit2) => self.clock(1),
                    PhysicalKey::Code(KeyCode::Digit3) => self.clock(2),
                    PhysicalKey::Code(KeyCode::KeyG | KeyCode::KeyT) => {
                        Pose::preset(event.physical_key == PhysicalKey::Code(KeyCode::KeyG))
                            .map(|pose| self.pose = pose)
                    }
                    _ => Ok(()),
                }
            }
            _ => Ok(()),
        };
        if let Err(e) = res {
            log(6, format!("rendering failed: {e:#}"));
            el.exit();
        }
    }
}

fn run(android: AndroidApp) -> Result<()> {
    let mut b = EventLoop::builder();
    b.with_android_app(android.clone());
    let loop_ = b.build()?;
    let mut app = App {
        offline: Offline::open(&android)?,
        view: None,
        pose: Pose::preset(false)?,
        time: 0,
        solar: sun(CLOCKS[0])?,
        start: Instant::now(),
        next: Instant::now(),
        focused: false,
        fingers: BTreeMap::new(),
        down: None,
        last_tap: None,
    };
    loop_.run_app(&mut app)?;
    Ok(())
}

#[no_mangle]
fn android_main(app: AndroidApp) {
    if let Err(e) = run(app) {
        log(6, format!("startup failed: {e:#}"));
    }
}
