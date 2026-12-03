//! wasm-bindgen boundary: transfer each NJTS section once, keep geometry in Rust.
use crate::{
    gpu::Renderer,
    scene::{sun, Camera, Scene},
};
use wasm_bindgen::prelude::*;

#[path = "browser_camera.rs"]
mod camera_bridge;
#[wasm_bindgen]
pub fn supports_webgl() -> bool {
    cfg!(feature = "webgl-fallback")
}
fn err(e: impl std::fmt::Display) -> JsValue {
    JsValue::from_str(&e.to_string())
}
#[wasm_bindgen]
pub struct Viewer {
    surface: wgpu::Surface<'static>,
    instance: wgpu::Instance,
    gl: bool,
    renderer: Renderer,
    scene: Scene,
    config: wgpu::SurfaceConfiguration,
    appearance: u8,
}
#[wasm_bindgen]
impl Viewer {
    #[wasm_bindgen(js_name=create)]
    pub async fn create(
        canvas: web_sys::HtmlCanvasElement,
        manifest: String,
        eager: Vec<u8>,
        gl: bool,
        transparent_sky: Option<bool>,
    ) -> Result<Viewer, JsValue> {
        if gl && !supports_webgl() {
            return Err(err("This WebGPU-only build has no WebGL 2 fallback."));
        }
        console_error_panic_hook::set_once();
        let scene = Scene::new(&manifest, &eager).map_err(err)?;
        let width = canvas.width().max(1);
        let height = canvas.height().max(1);
        let inst = wgpu::Instance::new(wgpu::InstanceDescriptor {
            backends: if gl {
                wgpu::Backends::GL
            } else {
                wgpu::Backends::BROWSER_WEBGPU
            },
            ..Default::default()
        });
        let surface = inst
            .create_surface(wgpu::SurfaceTarget::Canvas(canvas))
            .map_err(err)?;
        let (renderer, config) = Renderer::create_with_alpha(
            &inst,Some(&surface),&scene,width,height,transparent_sky.unwrap_or(false),
        )
        .await
        .map_err(err)?;
        Ok(Self {
            surface,
            instance: inst,
            gl,
            renderer,
            scene,
            config: config.ok_or_else(|| err("no surface configuration"))?,
            appearance: 0,
        })
    }
    pub fn bind_canvas(&mut self, canvas: web_sys::HtmlCanvasElement) -> Result<(), JsValue> {
        if self.gl {
            return Err(err("WebGL 2 cannot move between canvas contexts."));
        }
        let (width, height) = (canvas.width().max(1), canvas.height().max(1));
        let surface = self
            .instance
            .create_surface(wgpu::SurfaceTarget::Canvas(canvas))
            .map_err(err)?;
        self.config.width = width;
        self.config.height = height;
        surface.configure(&self.renderer.device, &self.config);
        self.renderer.resize(width, height);
        self.surface = surface;
        Ok(())
    }
    pub fn adapter(&self) -> String {
        self.renderer.adapter_name.clone()
    }
    pub fn needed(&self, json: &str) -> Result<Vec<u32>, JsValue> {
        let c: Camera = serde_json::from_str(json).map_err(err)?;
        c.check().map_err(err)?;
        Ok(self.scene.visible(&c).iter().map(|i| *i as u32).collect())
    }
    pub fn priority(&self) -> Vec<u32> {
        self.scene.priority().iter().map(|&i| i as u32).collect()
    }
    pub fn set_palette(&mut self, bytes: &[u8]) -> Result<(), JsValue> {
        self.scene.set_palette(bytes).map_err(err)
    }
    pub fn detail_in_view(&self, id: u32, camera: &str) -> Result<bool, JsValue> {
        let c: Camera = serde_json::from_str(camera).map_err(err)?;
        Ok(self.renderer.detail_in_view(id as usize, &c))
    }
    pub fn add(&mut self, idx: u32, bytes: &[u8]) -> Result<(), JsValue> {
        self.scene.add(idx as usize, bytes).map_err(err)?;
        self.renderer.reload(&self.scene);
        Ok(())
    }
    pub fn lights(&mut self, ids: &[u32]) -> Result<(), JsValue> {
        self.scene
            .set_lights(&ids.iter().map(|i| *i as usize).collect::<Vec<_>>())
            .map_err(err)?;
        self.renderer.reload(&self.scene);
        Ok(())
    }
    pub fn room_states(&mut self, ids: &[u32], states: &[u8]) -> Result<(), JsValue> {
        self.scene.set_room_states(ids, states).map_err(err)?;
        self.renderer.reload(&self.scene);
        Ok(())
    }
    pub fn set_hidden(&mut self, ids: &[u32]) -> Result<(), JsValue> {
        self.scene.set_hidden(ids).map_err(err)?;
        self.renderer.reload(&self.scene);
        Ok(())
    }
    pub fn set_appearance(&mut self, value: u8) -> Result<(), JsValue> {
        if value > 2 {
            return Err(err("appearance must be auto (0), light (1), or dark (2)"));
        }
        self.appearance = value;
        Ok(())
    }
    pub fn set_building_view(&mut self, flatten: f32, fade: f32) -> Result<(), JsValue> {
        self.renderer.set_building_view(flatten, fade).map_err(err)
    }
    pub fn highlight(&mut self, building: u32, room: u32) -> Result<(), JsValue> {
        self.scene.set_highlight(building, room).map_err(err)?;
        self.renderer.reload(&self.scene);
        Ok(())
    }
    pub fn frame(&mut self, json: &str, iso: &str, t: f32) -> Result<u32, JsValue> {
        let c: Camera = serde_json::from_str(json).map_err(err)?;
        c.check().map_err(err)?;
        if self.config.width != c.width || self.config.height != c.height {
            self.config.width = c.width;
            self.config.height = c.height;
            self.surface.configure(&self.renderer.device, &self.config);
            self.renderer.resize(c.width, c.height);
        }
        let frame = self.surface.get_current_texture().map_err(err)?;
        let view = frame.texture.create_view(&Default::default());
        let solar = match self.appearance {
            1 => glam::Vec3::new(-0.36, -0.32, 0.87).normalize(),
            2 => glam::Vec3::new(-0.04, 0.52, -0.85).normalize(),
            _ => sun(iso).map_err(err)?,
        };
        let draws = self.renderer.draw(&view, &c, solar, t);
        frame.present();
        Ok(draws)
    }
    pub fn pick(&self, json: &str, x: f32, y: f32) -> Result<Option<String>, JsValue> {
        let c: Camera = serde_json::from_str(json).map_err(err)?;
        Ok(self
            .renderer
            .pick(&c, x, y)
            .map(|i| self.scene.manifest.buildings[i as usize].clone()))
    }
    pub fn pick_entity(&self, json: &str, x: f32, y: f32) -> Result<String, JsValue> {
        let c: Camera = serde_json::from_str(json).map_err(err)?;
        c.check().map_err(err)?;
        let hit = if (0.0..=1.0).contains(&x) && (0.0..=1.0).contains(&y) {
            self.renderer.pick_entity(&c, x, y)
        } else {
            None
        };
        let building = hit.map(|h| &self.scene.manifest.buildings[h.building as usize]);
        let room = hit
            .and_then(|h| h.room)
            .map(|r| &self.scene.manifest.rooms[r as usize]);
        Ok(serde_json::json!({ "building":building, "room":room }).to_string())
    }
}
#[wasm_bindgen]
pub fn orbit_camera(x: f32, y: f32, z: f32, az: f32, elev: f32, r: f32, w: u32, h: u32) -> String {
    let target = glam::Vec3::new(x, y, z);
    let eye =
        target + r * glam::Vec3::new(az.sin() * elev.cos(), -az.cos() * elev.cos(), elev.sin());
    serde_json::to_string(&Camera::looking(eye, target, w, h)).unwrap()
}
