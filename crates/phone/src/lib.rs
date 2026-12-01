//! Browser vision bindings shared by the synthetic and phone camera sources.

use js_sys::{Float64Array, Function};
use kart_core::{vision, Course, Tag};
use wasm_bindgen::prelude::*;

#[cfg(feature = "synthetic-camera")]
mod synthetic;

/// Mark the web page as loaded without implying camera or BLE support is ready.
#[wasm_bindgen]
pub fn start() {
    if let Some(status) = web_sys::window()
        .and_then(|window| window.document())
        .and_then(|document| document.get_element_by_id("status"))
    {
        status.set_text_content(Some(
            "Placeholder phone build loaded. Camera tracking and BuWizz control are not implemented yet.",
        ));
    }
}

/// Decode worker detections, and fit a rear-axle pose when a calibrated course is supplied.
#[wasm_bindgen]
pub fn analyze(
    corners: Float64Array,
    captured: f64,
    width: u32,
    height: u32,
    course: Option<String>,
    fit: Function,
) -> String {
    let values = corners.to_vec();
    let tags = values
        .as_chunks::<9>()
        .0
        .iter()
        .map(|&[id, ax, ay, bx, by, cx, cy, dx, dy]| Tag {
            id: id as u16,
            corners: [[ax, ay], [bx, by], [cx, cy], [dx, dy]],
        })
        .collect::<Vec<_>>();

    let pose = course.and_then(|course| {
        let course: Course = serde_json::from_str(&course).ok()?;
        if course.camera.width != width || course.camera.height != height {
            return None;
        }
        vision::locate(&course, &tags, |camera, points, pixels| {
            if points.len() < 4 {
                return None;
            }
            let objects: Vec<f64> = points.iter().flatten().copied().collect();
            let image: Vec<f64> = pixels.iter().flatten().copied().collect();
            let output: Float64Array = fit
                .call3(
                    &JsValue::UNDEFINED,
                    &Float64Array::from(camera.params().as_slice()),
                    &Float64Array::from(objects.as_slice()),
                    &Float64Array::from(image.as_slice()),
                )
                .ok()?
                .dyn_into()
                .ok()?;
            let result: vision::Extrinsic = output.to_vec().try_into().ok()?;
            result
                .iter()
                .all(|value| value.is_finite())
                .then_some(result)
        })
    });

    serde_json::json!({
        "kind": "observations",
        "captured_ms": captured,
        "width": width,
        "height": height,
        "tags": tags,
        "pose": pose,
    })
    .to_string()
}
