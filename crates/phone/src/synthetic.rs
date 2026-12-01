use kart_core::{Pixel, Pose};
use kart_sim::{
    camera::{Faults, Scene, Trial, View},
    SimulationCourse,
};
use serde::{de::DeserializeOwned, Deserialize, Serialize};
use wasm_bindgen::prelude::*;

#[derive(Deserialize)]
struct Setup {
    course: SimulationCourse,
    anchor_path: Vec<Pixel>,
    view: Option<View>,
    #[serde(default)]
    faults: Faults,
}

fn decode<T: DeserializeOwned>(json: &str) -> Result<T, JsError> {
    serde_json::from_str(json).map_err(|error| JsError::new(&error.to_string()))
}

fn encode(value: &impl Serialize) -> Result<String, JsError> {
    serde_json::to_string(value).map_err(|error| JsError::new(&error.to_string()))
}

fn scene(setup: &Setup) -> Result<Scene, JsError> {
    Scene::new(&setup.course, &setup.anchor_path, setup.view).map_err(|error| JsError::new(&error))
}

#[wasm_bindgen]
pub fn synthetic_preview(setup: &str, pose: &str, at_ms: f64) -> Result<String, JsError> {
    let setup: Setup = decode(setup)?;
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
        let setup: Setup = decode(setup)?;
        let scene = scene(&setup)?;
        let pose: Pose = decode(pose)?;
        Trial::new(setup.course, pose, scene, setup.faults)
            .map(Self)
            .map_err(|error| JsError::new(&error))
    }

    pub fn course(&self) -> Result<String, JsError> {
        encode(&self.0.scene.course)
    }

    pub fn view(&self) -> Result<String, JsError> {
        encode(&self.0.scene.view)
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
