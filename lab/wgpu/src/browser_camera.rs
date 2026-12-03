//! The browser host calls the same camera and terrain maths as native hosts.
use super::{err, Viewer};
use crate::camera::{CameraModel, CameraPose, CameraTransition, TransitionKind, Viewport};
use serde::{de::DeserializeOwned, Serialize};
use wasm_bindgen::prelude::*;

fn parse<T: DeserializeOwned>(json: &str) -> Result<T, JsValue> {
    serde_json::from_str(json).map_err(err)
}
fn encode<T: Serialize>(v: &T) -> Result<String, JsValue> {
    serde_json::to_string(v).map_err(err)
}
fn viewport(width: f64, height: f64, render_width: u32, render_height: u32) -> Viewport {
    Viewport {
        width,
        height,
        render_width,
        render_height,
    }
}
#[wasm_bindgen]
pub struct CameraMotion(CameraTransition);

#[wasm_bindgen]
impl CameraMotion {
    pub fn duration_ms(&self) -> f64 {
        self.0.duration_ms()
    }
    pub fn at(&self, elapsed_ms: f64) -> Result<String, JsValue> {
        encode(&self.0.at(elapsed_ms))
    }
}
#[wasm_bindgen]
impl Viewer {
    pub fn map_camera(
        &self,
        pose: &str,
        width: f64,
        height: f64,
        render_width: u32,
        render_height: u32,
    ) -> Result<String, JsValue> {
        let model = CameraModel::from_scene(&self.scene).map_err(err)?;
        let vp = viewport(width, height, render_width, render_height);
        encode(
            &model
                .scene_camera(&parse::<CameraPose>(pose)?, vp)
                .map_err(err)?,
        )
    }
    pub fn map_height(&self, lng: f64, lat: f64) -> Result<Option<f64>, JsValue> {
        Ok(CameraModel::from_scene(&self.scene)
            .map_err(err)?
            .ground_height([lng, lat]))
    }
    pub fn map_unproject(
        &self,
        rendered: &str,
        width: f64,
        height: f64,
        x: f64,
        y: f64,
        z: Option<f64>,
    ) -> Result<String, JsValue> {
        let cam: crate::scene::Camera = parse(rendered)?;
        let vp = viewport(width, height, cam.width, cam.height);
        let model = CameraModel::from_scene(&self.scene).map_err(err)?;
        encode(&model.unproject(&cam, vp, [x, y], z))
    }
    pub fn map_bounds(&self, request: &str) -> Result<String, JsValue> {
        #[derive(serde::Deserialize)]
        struct FitRequest {
            current: CameraPose,
            bounds: [[f64; 2]; 2],
            options: crate::camera::BoundsOptions,
            limits: crate::camera::CameraLimits,
            width: f64,
            height: f64,
            render_width: u32,
            render_height: u32,
        }
        let r = parse::<FitRequest>(request)?;
        let model = CameraModel::from_scene(&self.scene).map_err(err)?;
        let vp = viewport(r.width, r.height, r.render_width, r.render_height);
        encode(
            &model
                .fit_bounds(&r.current, vp, r.limits, r.bounds, r.options)
                .map_err(err)?,
        )
    }
    pub fn map_anchor(&self, request: &str) -> Result<String, JsValue> {
        #[derive(serde::Deserialize)]
        struct AnchorRequest {
            from: CameraPose,
            to: CameraPose,
            before: [f64; 2],
            after: [f64; 2],
            width: f64,
            height: f64,
            render_width: u32,
            render_height: u32,
        }
        let r = parse::<AnchorRequest>(request)?;
        let model = CameraModel::from_scene(&self.scene).map_err(err)?;
        let vp = viewport(r.width, r.height, r.render_width, r.render_height);
        encode(
            &model
                .anchored(&r.from, &r.to, vp, r.before, r.after)
                .map_err(err)?,
        )
    }
    pub fn map_motion(&self, request: &str) -> Result<CameraMotion, JsValue> {
        #[derive(serde::Deserialize)]
        struct MotionRequest {
            from: CameraPose,
            to: CameraPose,
            duration: Option<f64>,
            curve: f64,
            fly: bool,
            width: f64,
            height: f64,
            render_width: u32,
            render_height: u32,
        }
        let r = parse::<MotionRequest>(request)?;
        let kind = if r.fly {
            TransitionKind::Fly
        } else {
            TransitionKind::Ease
        };
        let vp = viewport(r.width, r.height, r.render_width, r.render_height);
        CameraTransition::with_viewport(r.from, r.to, kind, r.duration, r.curve, vp)
            .map(CameraMotion)
            .map_err(err)
    }
}
