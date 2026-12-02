use kart_core::{Pixel, Pose};
use kart_sim::{
    camera::{Faults, Scene, Trial, View},
    remap_start, PlannerLimits, PoseSeed, SimulationCourse,
};
use serde::{de::DeserializeOwned, Deserialize, Serialize};
use wasm_bindgen::prelude::*;

#[derive(Deserialize)]
struct Setup {
    course: SimulationCourse,
    #[serde(default)]
    planner_limits: PlannerLimits,
    anchor_path: Vec<Pixel>,
    view: Option<View>,
    #[serde(default)]
    faults: Faults,
    #[serde(default)]
    skip_clearance: bool,
    seed: Option<PoseSeed>,
}

fn decode<T: DeserializeOwned>(json: &str) -> Result<T, JsError> {
    serde_json::from_str(json).map_err(|error| JsError::new(&error.to_string()))
}

fn encode(value: &impl Serialize) -> Result<String, JsError> {
    serde_json::to_string(value).map_err(|error| JsError::new(&error.to_string()))
}

fn decode_setup(json: &str) -> Result<Setup, JsError> {
    let mut setup: Setup = decode(json)?;
    setup
        .planner_limits
        .apply(&mut setup.course)
        .map_err(|error| JsError::new(&error))?;
    Ok(setup)
}

fn scene(setup: &Setup) -> Result<Scene, JsError> {
    Scene::new(&setup.course, &setup.anchor_path, setup.view).map_err(|error| JsError::new(&error))
}

#[wasm_bindgen]
pub fn synthetic_preview(setup: &str, pose: &str, at_ms: f64) -> Result<String, JsError> {
    let setup = decode_setup(setup)?;
    let scene = scene(&setup)?;
    encode(&serde_json::json!({
        "view": scene.view,
        "frame": scene.frame(decode(pose)?, at_ms, setup.faults),
        "course": scene.course,
    }))
}

#[wasm_bindgen]
pub struct SyntheticTrial(Trial);

#[wasm_bindgen]
impl SyntheticTrial {
    #[wasm_bindgen(constructor)]
    pub fn new(setup: &str, pose: &str) -> Result<SyntheticTrial, JsError> {
        let setup = decode_setup(setup)?;
        let scene = scene(&setup)?;
        let pose = match decode::<Option<Pose>>(pose)? {
            Some(pose) => pose,
            None => {
                let seed = setup
                    .seed
                    .ok_or_else(|| JsError::new("Missing reference start pose"))?;
                remap_start(&setup.anchor_path, &setup.course.path, seed).pose
            }
        };
        Trial::new(
            setup.course,
            pose,
            scene,
            setup.faults,
            !setup.skip_clearance,
        )
        .map(Self)
        .map_err(|error| JsError::new(&error))
    }

    pub fn course(&self) -> Result<String, JsError> {
        encode(&self.0.scene.course)
    }

    pub fn frame(&self) -> Result<String, JsError> {
        encode(&self.0.frame())
    }

    pub fn advance(&mut self, pose: &str) -> Result<bool, JsError> {
        self.0
            .advance(decode(pose)?)
            .map_err(|error| JsError::new(&error))
    }

    pub fn finish(self) -> Result<String, JsError> {
        let result = self.0.finish().map_err(|error| JsError::new(&error))?;
        encode(&result)
    }
}
