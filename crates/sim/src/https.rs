use crate::{AppResult, TlsOptions};
use axum::{
    body::Bytes,
    extract::{DefaultBodyLimit, State},
    http::{header, StatusCode},
    response::{IntoResponse, Response},
    routing::{get, post},
    Json, Router,
};
use axum_server::tls_rustls::RustlsConfig;
use kart_core::{DriveModel, Pixel};
use kart_sim::{simulate, PoseSeed, SimulationCourse, SimulationOptions, SimulationResult};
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
    })?);
    let state = Arc::new(ServerState {
        rig: course.rig,
        initial,
        start: TrackStart::from_path(&course.path).expect("validated course"),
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
        .layer(DefaultBodyLimit::max(1024 * 1024))
        .with_state(state))
}

struct ServerState {
    rig: DriveModel,
    initial: PoseSeed,
    start: TrackStart,
    options: SimulationOptions,
    demo: Bytes,
    worker: Arc<Semaphore>,
}

#[derive(Clone, Copy, PartialEq)]
struct TrackStart {
    point: Pixel,
    heading: f64,
}

impl TrackStart {
    fn from_path(path: &[Pixel]) -> Option<Self> {
        let [first, second, ..] = path else {
            return None;
        };
        Some(Self {
            point: *first,
            heading: (second[1] - first[1]).atan2(second[0] - first[0]),
        })
    }

    fn move_seed(self, mut seed: PoseSeed, edited: Self) -> PoseSeed {
        if self == edited {
            return seed;
        }
        // Preserve the configured offset and orientation in the start segment's frame.
        let delta = edited.heading - self.heading;
        let (sin, cos) = delta.sin_cos();
        let x = seed.pose.x - self.point[0];
        let y = seed.pose.y - self.point[1];
        seed.pose.x = edited.point[0] + cos * x - sin * y;
        seed.pose.y = edited.point[1] + sin * x + cos * y;
        seed.pose.yaw += delta;
        seed
    }
}

#[derive(Serialize)]
struct DemoPayload<'a> {
    course: &'a SimulationCourse,
    result: &'a SimulationResult,
}

#[derive(Deserialize)]
struct TrackEdit {
    path: Vec<Pixel>,
    lane_width: f64,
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
    let permit = Arc::clone(&state.worker).try_acquire_owned().map_err(|_| {
        (
            StatusCode::SERVICE_UNAVAILABLE,
            "A simulation is already running. Try again shortly.".into(),
        )
    })?;
    let course = SimulationCourse {
        rig: state.rig,
        path: edit.path,
        lane_width: edit.lane_width,
    };
    tokio::task::spawn_blocking(move || {
        let _permit = permit;
        let initial = TrackStart::from_path(&course.path).map_or(state.initial, |start| {
            state.start.move_seed(state.initial, start)
        });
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
