mod geometry;
use axum::{
    extract::{DefaultBodyLimit, Path},
    http::{header, StatusCode},
    response::IntoResponse,
    routing::{get, post},
    Json, Router,
};
use axum_server::tls_rustls::RustlsConfig;
use kart_core::{
    control::{Event, PoseTracker, Session, TrajectoryPlanner, POSE_DEADLINE_MS},
    vision, Scan,
};
use std::{env, fs, net::SocketAddr};
use tower_http::services::ServeDir;

type ApiError = (StatusCode, String);
fn bad(error: String) -> ApiError {
    (StatusCode::UNPROCESSABLE_ENTITY, error)
}
#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args = env::args().skip(1).collect::<Vec<_>>();
    if let [command, file] = args.as_slice() {
        if command == "replay" {
            return replay(file);
        }
    }
    let [command, address, certificate, key] = args.as_slice() else {
        eprintln!("kart-server serve ADDRESS CERT.pem KEY.pem\nkart-server replay SESSION.json");
        std::process::exit(2);
    };
    if command != "serve" {
        return Err("Expected serve or replay".into());
    }
    let address: SocketAddr = address.parse()?;
    rustls::crypto::ring::default_provider()
        .install_default()
        .map_err(|_| "TLS provider already installed")?;
    let tls = RustlsConfig::from_pem_file(certificate, key).await?;
    let app = Router::new()
        .route(
            "/api/calibrate",
            post(|Json(data): Json<geometry::Calibration>| async move {
                tokio::task::spawn_blocking(move || geometry::calibrate(data))
                    .await
                    .map_err(|e| bad(e.to_string()))?
                    .map(Json)
                    .map_err(bad)
            }),
        )
        .route(
            "/api/map",
            post(|Json(scan): Json<Scan>| async move {
                tokio::task::spawn_blocking(move || geometry::map(scan))
                    .await
                    .map_err(|e| bad(e.to_string()))?
                    .map(Json)
                    .map_err(bad)
            }),
        )
        .route(
            "/api/tag/{id}",
            get(|Path(id): Path<u16>| async move {
                geometry::marker(id)
                    .map(|bmp| ([(header::CONTENT_TYPE, "image/bmp")], bmp).into_response())
                    .ok_or(StatusCode::NOT_FOUND)
            }),
        )
        .layer(DefaultBodyLimit::max(1024 * 1024))
        .fallback_service(ServeDir::new("web"));
    eprintln!("Serving https://{address}");
    axum_server::bind_rustls(address, tls)
        .serve(app.into_make_service())
        .await?;
    Ok(())
}

fn replay(file: &str) -> Result<(), Box<dyn std::error::Error>> {
    let session: Session = serde_json::from_slice(&fs::read(file)?)?;
    session.course.validate()?;
    let mut tracker = PoseTracker::default();
    let mut planner = TrajectoryPlanner::default();
    for event in session.events {
        match event {
            Event::Vision { at, captured, tags }
                if (0.0..POSE_DEADLINE_MS).contains(&(at - captured)) =>
            {
                if let Some(pose) = vision::locate(&session.course, &tags, geometry::fit) {
                    tracker.observe(pose, captured, at, session.course.rig.drive);
                }
            }
            Event::Tick { at, target } => {
                let computed = tracker.estimate(at).map(|pose| {
                    planner.command(session.course.track(), pose, Some(tracker.speed_mps()), at)
                });
                println!(
                    "{}",
                    serde_json::json!({"at_ms":at,"recorded":target,"computed":computed})
                );
            }
            Event::Stop { at, reason } => {
                tracker = PoseTracker::default();
                planner = TrajectoryPlanner::default();
                eprintln!("{at:.1}ms stop {reason}");
            }
            _ => {}
        }
    }
    Ok(())
}
