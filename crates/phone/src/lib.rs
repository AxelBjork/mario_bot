//! Browser vision bindings shared by the synthetic and phone camera sources.

use js_sys::{Float64Array, Function};
use kart_core::{vision, Course, Pixel, Tag};
use std::{cell::RefCell, rc::Rc};
use wasm_bindgen::prelude::*;

mod live;

#[cfg(feature = "synthetic-camera")]
mod synthetic;

/// Start with no camera or Bluetooth permissions requested.
#[wasm_bindgen]
pub fn start() {
    if let Some(status) = web_sys::window()
        .and_then(|window| window.document())
        .and_then(|document| document.get_element_by_id("status"))
    {
        status.set_text_content(Some("Disarmed · Mock output"));
    }
}

// One validated course per worker. Release the borrow before calling JS.
thread_local! {
    static COURSE: RefCell<Option<(String, Rc<Course>)>> = const { RefCell::new(None) };
}

fn cached_course(json: String, width: u32, height: u32) -> Option<Rc<Course>> {
    COURSE.with_borrow_mut(|entry| {
        if entry.as_ref().is_none_or(|(key, _)| key != &json) {
            let course: Course = serde_json::from_str(&json).ok()?;
            course.validate().ok()?;
            *entry = Some((json, Rc::new(course)));
        }
        let (_, course) = entry.as_ref()?;
        (course.camera.width == width && course.camera.height == height).then(|| Rc::clone(course))
    })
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
            corners: [[ax, ay], [bx, by], [cx, cy], [dx, dy]].map(Pixel),
        })
        .collect::<Vec<_>>();

    let mut camera_pose = None;
    let mut heading = None;
    let pose = course.and_then(|course| {
        let course = cached_course(course, width, height)?;
        let mut extrinsic = None;
        let pose = vision::locate(&course, &tags, |camera, points, pixels| {
            if points.len() < 4 {
                return None;
            }
            let objects: Vec<f64> = points.iter().flatten().copied().collect();
            let image: Vec<f64> = pixels.iter().flat_map(|p| &p.0).copied().collect();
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
            if !result.iter().all(|value| value.is_finite()) {
                return None;
            }
            let transform = vision::iso(result);
            extrinsic = Some(transform);
            let inverse = transform.inverse();
            let position: [f64; 3] = inverse.translation.vector.into();
            let axes: [[f64; 3]; 3] = inverse.rotation.to_rotation_matrix().into_inner().into();
            camera_pose = Some(serde_json::json!({"position":position, "axes":axes}));
            Some(result)
        })?;
        // Project the fitted rear axle and forward direction for the overlay.
        // Never paint this annotation into pixels used for tracking.
        let camera_kart = extrinsic? * pose.iso();
        heading = [0., course.rig.drive.wheelbase]
            .into_iter()
            .map(|x| {
                course
                    .camera
                    .project(vision::transform(&camera_kart, [x, 0., 0.]))
            })
            .collect::<Option<Vec<_>>>();
        Some(pose)
    });

    serde_json::json!({
        "kind": "observations",
        "camera_pose": camera_pose,
        "heading": heading,
        "captured_ms": captured,
        "width": width,
        "height": height,
        "tags": tags,
        "pose": pose,
    })
    .to_string()
}

#[cfg(all(test, feature = "synthetic-camera"))]
mod tests {
    use super::*;
    use kart_sim::{camera::Scene, SimulationCourse};

    #[test]
    fn one_course_per_worker_checks_geometry_and_image_size_before_reuse() {
        let demo: SimulationCourse =
            serde_json::from_str(include_str!("../../../examples/demo-course.json")).unwrap();
        let mut course = Scene::new(&demo, &demo.path, None).unwrap().course;
        let json = serde_json::to_string(&course).unwrap();
        let old = cached_course(json.clone(), 960, 720).unwrap();
        assert!(Rc::ptr_eq(
            &old,
            &cached_course(json.clone(), 960, 720).unwrap()
        ));
        assert!(cached_course(json, 720, 960).is_none());
        assert!(cached_course("{}".into(), 960, 720).is_none());
        course.camera.fx += 1.;
        let new = cached_course(serde_json::to_string(&course).unwrap(), 960, 720).unwrap();
        assert_eq!(new.camera.fx, old.camera.fx + 1.);
        course.path.clear();
        assert!(cached_course(serde_json::to_string(&course).unwrap(), 960, 720).is_none());
    }
}
