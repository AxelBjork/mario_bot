//! Hardware-free phone entry points used while the browser driver is being built.

use js_sys::{Float64Array, Function};
use wasm_bindgen::prelude::*;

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

/// Return the tag observations so the worker-to-Rust binding can be smoke-tested.
/// Pose estimation and control are intentionally not implemented in this stub.
#[wasm_bindgen]
pub fn analyze(
    corners: Float64Array,
    captured: f64,
    width: u32,
    height: u32,
    _course: JsValue,
    _fit: Function,
) -> String {
    let values = corners.to_vec();
    let tags = values
        .chunks_exact(9)
        .map(|tag| {
            serde_json::json!({
                "id": tag[0] as u32,
                "corners": [
                    [tag[1], tag[2]],
                    [tag[3], tag[4]],
                    [tag[5], tag[6]],
                    [tag[7], tag[8]],
                ],
            })
        })
        .collect::<Vec<_>>();

    serde_json::json!({
        "kind": "placeholder_observations",
        "captured_ms": captured,
        "width": width,
        "height": height,
        "tags": tags,
    })
    .to_string()
}
