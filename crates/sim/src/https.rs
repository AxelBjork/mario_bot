use crate::{run_log, AppResult, TlsOptions};
use axum::{
    body::Bytes,
    extract::{DefaultBodyLimit, Path, State},
    http::{header, StatusCode},
    response::{IntoResponse, Response},
    routing::{get, post},
    Json, Router,
};
use axum_server::tls_rustls::RustlsConfig;
use kart_core::{FloorMap, Pose, WorldPoint};
use kart_sim::{
    remap_start, simulate, PlannerLimitOptions, PlannerLimits, PoseSeed, SimulationCourse,
    SimulationOptions, SimulationResult,
};
use serde::{Deserialize, Serialize};
use std::{net::TcpListener, sync::Arc};
use tokio::sync::Semaphore;

pub async fn serve(
    tls: TlsOptions,
    course: SimulationCourse,
    initial: PoseSeed,
    options: SimulationOptions,
    result: SimulationResult,
) -> AppResult<()> {
    let app = router(course, initial, options, result)?;
    rustls::crypto::ring::default_provider()
        .install_default()
        .map_err(|_| "TLS provider already installed")?;
    let config = RustlsConfig::from_pem_file(&tls.certificate, &tls.key)
        .await
        .map_err(|error| {
            format!(
                "TLS ({}, {}): {error}",
                tls.certificate.display(),
                tls.key.display()
            )
        })?;
    let listener = TcpListener::bind(tls.address)
        .map_err(|error| format!("could not bind {}: {error}", tls.address))?;
    listener.set_nonblocking(true)?;
    let address = listener.local_addr()?;
    let server = axum_server::from_tcp_rustls(listener, config)?;
    eprintln!("Kart simulator listening at https://{address}/");
    server.serve(app.into_make_service()).await?;
    Ok(())
}

fn router(
    course: SimulationCourse,
    initial: PoseSeed,
    options: SimulationOptions,
    result: SimulationResult,
) -> Result<Router, serde_json::Error> {
    let demo = Bytes::from(serde_json::to_vec(&DemoPayload {
        physics_profile: if Some(result.physics)
            == serde_json::from_str::<SimulationCourse>(crate::DEFAULT_COURSE)?.physics
        {
            "Prototype"
        } else {
            "Custom"
        },
        course: &course,
        result: &result,
        planner_limit_options: PlannerLimitOptions::new(course.rig, result.physics),
        floor: kart_sim::camera::floor_layout(&course.path, course.lane_width).ok(),
        camera_footprint: kart_sim::camera::Scene::new(&course, &course.path, None)
            .ok()
            .and_then(|scene| scene.ground_footprint()),
    })?);
    let state = Arc::new(ServerState {
        initial,
        original_course: course,
        reference: result,
        options,
        demo,
        worker: Arc::new(Semaphore::new(1)),
    });
    Ok(Router::new()
        .route(
            "/",
            get(|| async {
                (
                    [(header::CONTENT_TYPE, "text/html; charset=utf-8")],
                    include_str!("../../../web/sim.html"),
                )
            }),
        )
        .route(
            "/app.js",
            get(|| async {
                (
                    [(header::CONTENT_TYPE, "text/javascript; charset=utf-8")],
                    include_str!("../../../web/sim.js"),
                )
            }),
        )
        .route(
            "/app.css",
            get(|| async {
                (
                    [(header::CONTENT_TYPE, "text/css; charset=utf-8")],
                    include_str!("../../../web/sim.css"),
                )
            }),
        )
        .route("/api/demo", get(demo_response))
        .route("/api/simulate", post(recalculate))
        .route(
            "/sim-track.js",
            get(|| async { javascript(include_str!("../../../web/sim-track.js")) }),
        )
        .route(
            "/sim-camera-worker.js",
            get(|| async { javascript(include_str!("../../../web/sim-camera-worker.js")) }),
        )
        .route(
            "/frame-vision.js",
            get(|| async { javascript(include_str!("../../../web/frame-vision.js")) }),
        )
        .route(
            "/vision.js",
            get(|| generated("web/vision.js", "text/javascript; charset=utf-8")),
        )
        .route(
            "/vision.wasm",
            get(|| generated("web/vision.wasm", "application/wasm")),
        )
        .route("/sim-pkg/{asset}", get(synthetic_package))
        .route("/pkg/{asset}", get(synthetic_package))
        .route(
            "/camera.js",
            get(|| async { javascript(include_str!("../../../web/camera.js")) }),
        )
        .route(
            "/worker.js",
            get(|| async { javascript(include_str!("../../../web/worker.js")) }),
        )
        .route(
            "/video-worker.js",
            get(|| async { javascript(include_str!("../../../web/video-worker.js")) }),
        )
        .route(
            "/video-lab.js",
            get(|| async { javascript(include_str!("../../../web/video-lab.js")) }),
        )
        .route(
            "/video-media.js",
            get(|| async { javascript(include_str!("../../../web/video-media.js")) }),
        )
        .route(
            "/video-effects.js",
            get(|| async { javascript(include_str!("../../../web/video-effects.js")) }),
        )
        .layer(DefaultBodyLimit::max(1024 * 1024))
        .route("/api/recordings", post(crate::recordings::upload))
        .route("/api/recordings/live", get(crate::recordings::usage))
        .route(
            "/live-clips.js",
            get(|| async { javascript(include_str!("../../../web/live-clips.js")) }),
        )
        .route(
            "/clip-buffer.js",
            get(|| async { javascript(include_str!("../../../web/clip-buffer.js")) }),
        )
        .route(
            "/clip-worker.js",
            get(|| generated("web/clip-worker.js", "text/javascript; charset=utf-8")),
        )
        // Up to 30,000 control ticks plus the corresponding camera frames.
        .route(
            "/api/runs",
            post(record_run).layer(DefaultBodyLimit::max(64 * 1024 * 1024)),
        )
        .route(
            "/sim-chart.js",
            get(|| async { javascript(include_str!("../../../web/sim-chart.js")) }),
        )
        .route(
            "/sim-3d.js",
            get(|| generated("web/sim-3d.js", "text/javascript; charset=utf-8")),
        )
        .route(
            "/kart-v5.glb",
            get(|| generated("web/kart-v5.glb", "model/gltf-binary")),
        )
        .with_state(state))
}

fn javascript(content: &'static str) -> impl IntoResponse {
    (
        [(header::CONTENT_TYPE, "text/javascript; charset=utf-8")],
        content,
    )
}

async fn generated(path: &'static str, mime: &'static str) -> Response {
    match tokio::fs::read(path).await {
        Ok(bytes) => ([(header::CONTENT_TYPE, mime)], bytes).into_response(),
        Err(_) => (StatusCode::NOT_FOUND, "Simulator asset unavailable.").into_response(),
    }
}

async fn synthetic_package(Path(asset): Path<String>) -> Response {
    match asset.as_str() {
        "kart_phone.js" => {
            generated(
                "web/sim-pkg/kart_phone.js",
                "text/javascript; charset=utf-8",
            )
            .await
        }
        "kart_phone_bg.wasm" => {
            generated("web/sim-pkg/kart_phone_bg.wasm", "application/wasm").await
        }
        _ => StatusCode::NOT_FOUND.into_response(),
    }
}

struct ServerState {
    initial: PoseSeed,
    original_course: SimulationCourse,
    reference: SimulationResult,
    options: SimulationOptions,
    demo: Bytes,
    worker: Arc<Semaphore>,
}

#[derive(Serialize)]
struct DemoPayload<'a> {
    physics_profile: &'static str,
    course: &'a SimulationCourse,
    result: &'a SimulationResult,
    planner_limit_options: PlannerLimitOptions,
    floor: Option<FloorMap>,
    camera_footprint: Option<[WorldPoint; 4]>,
}

#[derive(Deserialize)]
struct TrackEdit {
    anchors: Option<Vec<WorldPoint>>,
    path: Vec<WorldPoint>,
    lane_width: f64,
    start: Option<Pose>,
    #[serde(default)]
    planner_limits: PlannerLimits,
}

async fn demo_response(State(state): State<Arc<ServerState>>) -> impl IntoResponse {
    (
        [(header::CONTENT_TYPE, "application/json")],
        state.demo.clone(),
    )
}

async fn recalculate(
    State(state): State<Arc<ServerState>>,
    Json(edit): Json<TrackEdit>,
) -> Result<Response, (StatusCode, String)> {
    if edit
        .anchors
        .as_ref()
        .is_some_and(|a| !(3..=64).contains(&a.len()))
    {
        return Err((
            StatusCode::UNPROCESSABLE_ENTITY,
            "Invalid anchor count".into(),
        ));
    }
    let mut course = SimulationCourse {
        rig: state.original_course.rig,
        path: edit.path,
        anchors: edit.anchors,
        lane_width: edit.lane_width,
        physics: state.original_course.physics,
    };
    edit.planner_limits
        .apply(&mut course)
        .map_err(|error| (StatusCode::UNPROCESSABLE_ENTITY, error))?;
    let permit = Arc::clone(&state.worker).try_acquire_owned().map_err(|_| {
        (
            StatusCode::SERVICE_UNAVAILABLE,
            "A simulation is already running. Try again shortly.".into(),
        )
    })?;
    tokio::task::spawn_blocking(move || {
        let _permit = permit;
        let initial = edit.start.map_or_else(
            || remap_start(&state.original_course.path, &course.path, state.initial),
            |pose| PoseSeed { at_ms: 0.0, pose },
        );
        simulate(&course, initial, state.options)
            .map(|result| {
                let response = Json(&result).into_response();
                if let Err(error) = run_log::save(
                    run_log::ROOT.as_ref(),
                    &run_log::new_id(),
                    &course,
                    &result,
                    None,
                ) {
                    eprintln!("Fast preview log failed: {error}");
                }
                response
            })
            .map_err(|error| (StatusCode::UNPROCESSABLE_ENTITY, error))
    })
    .await
    .map_err(|error| {
        eprintln!("Simulation worker failed: {error}");
        (
            StatusCode::INTERNAL_SERVER_ERROR,
            "Simulation worker failed".into(),
        )
    })?
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Submission {
    run_id: String,
    // A cached preview needs only its new playback ID. Use the original
    // server result, preserving the full u64 seed across the JS boundary.
    projected: Option<ProjectedRun>,
}

#[derive(Deserialize)]
struct ProjectedRun {
    path: Vec<WorldPoint>,
    anchors: Option<Vec<WorldPoint>>,
    planner_limits: PlannerLimits,
    result: SimulationResult,
    camera: run_log::Observations,
}

async fn record_run(
    State(state): State<Arc<ServerState>>,
    Json(submission): Json<Submission>,
) -> Result<StatusCode, (StatusCode, String)> {
    let invalid = |reason: &str| (StatusCode::UNPROCESSABLE_ENTITY, reason.to_string());
    let id = submission.run_id;
    if !run_log::valid_id(&id) {
        return Err(invalid("Invalid run ID"));
    }
    tokio::task::spawn_blocking(move || {
        let root = run_log::ROOT.as_ref();
        let write = if let Some(mut trace) = submission.projected {
            if trace
                .anchors
                .as_ref()
                .is_some_and(|a| !(3..=64).contains(&a.len()))
            {
                return Err(invalid("Invalid anchor count"));
            }
            let mut course = SimulationCourse {
                path: trace.path,
                anchors: trace.anchors,
                ..state.original_course.clone()
            };
            trace
                .planner_limits
                .apply(&mut course)
                .map_err(|e| invalid(&e))?;
            trace
                .result
                .validate_camera_trace(&course)
                .map_err(|e| invalid(&e))?;
            trace.camera.validate(&trace.result).map_err(invalid)?;
            let mut scene =
                kart_sim::camera::Scene::new(&course, &state.original_course.path, None)
                    .map_err(|e| invalid(&e))?;
            if trace.camera.roof_tags() {
                scene.mount_roof_tags();
            }
            run_log::save(
                root,
                &id,
                &course,
                &trace.result,
                Some((&trace.camera, scene.course)),
            )
        } else {
            run_log::save(root, &id, &state.original_course, &state.reference, None)
        };
        write.map_err(|error| {
            eprintln!("Run {id} log failed: {error}");
            (
                StatusCode::INTERNAL_SERVER_ERROR,
                "Run logging failed".into(),
            )
        })?;
        Ok(StatusCode::NO_CONTENT)
    })
    .await
    .map_err(|e| (StatusCode::INTERNAL_SERVER_ERROR, e.to_string()))?
}
