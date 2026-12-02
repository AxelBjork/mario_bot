use crate::{AppResult, TlsOptions};
use axum::{
    body::Bytes,
    extract::{DefaultBodyLimit, Path, State},
    http::{header, StatusCode},
    response::{IntoResponse, Response},
    routing::{get, post},
    Json, Router,
};
use axum_server::tls_rustls::RustlsConfig;
use kart_core::{DriveModel, FloorMap, Pixel, Pose};
use kart_sim::{
    remap_start, simulate, PhysicsConfig, PlannerLimitOptions, PlannerLimits, PoseSeed,
    SimulationCourse, SimulationOptions, SimulationResult,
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
        course: &course,
        result: &result,
        planner_limit_options: PlannerLimitOptions::new(course.rig, result.physics.vehicle.gravity),
        floor: kart_sim::camera::floor_layout(&course.path, course.lane_width).ok(),
        camera_footprint: kart_sim::camera::Scene::new(&course, &course.path, None)
            .ok()
            .and_then(|scene| scene.ground_footprint()),
    })?);
    let state = Arc::new(ServerState {
        rig: course.rig,
        physics: course.physics,
        initial,
        original_path: course.path,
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
        .layer(DefaultBodyLimit::max(1024 * 1024))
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
        Err(_) => (
            StatusCode::NOT_FOUND,
            "Build camera assets with scripts/build-web.sh.",
        )
            .into_response(),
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
    rig: DriveModel,
    physics: Option<PhysicsConfig>,
    initial: PoseSeed,
    original_path: Vec<Pixel>,
    options: SimulationOptions,
    demo: Bytes,
    worker: Arc<Semaphore>,
}

#[derive(Serialize)]
struct DemoPayload<'a> {
    course: &'a SimulationCourse,
    result: &'a SimulationResult,
    planner_limit_options: PlannerLimitOptions,
    floor: Option<FloorMap>,
    camera_footprint: Option<[Pixel; 4]>,
}

#[derive(Deserialize)]
struct TrackEdit {
    path: Vec<Pixel>,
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
    let mut course = SimulationCourse {
        rig: state.rig,
        path: edit.path,
        anchors: None,
        lane_width: edit.lane_width,
        physics: state.physics,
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
            || remap_start(&state.original_path, &course.path, state.initial),
            |pose| PoseSeed { at_ms: 0.0, pose },
        );
        simulate(&course, initial, state.options)
            .map(|result| Json(result).into_response())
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
