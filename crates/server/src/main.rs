mod geometry;
use axum::{
    extract::{DefaultBodyLimit, Path, State},
    http::{header, StatusCode},
    response::IntoResponse,
    routing::{get, post},
    Json, Router,
};
use axum_server::tls_rustls::RustlsConfig;
use kart_core::control::Session;
use std::{
    env, fs,
    io::{self, Write},
    net::SocketAddr,
    sync::Arc,
};
use tokio::sync::Semaphore;
use tower_http::services::ServeDir;

type ApiError = (StatusCode, String);
fn bad(error: String) -> ApiError {
    (StatusCode::UNPROCESSABLE_ENTITY, error)
}
// Calibration and bundle adjustment share a CPU and memory budget. Keep the
// permit on the worker even if the HTTP client cancels its request.
async fn solve<I: Send + 'static, O: Send + 'static>(
    slots: Arc<Semaphore>,
    input: I,
    solver: fn(I) -> Result<O, String>,
) -> Result<Json<O>, ApiError> {
    let permit = slots.try_acquire_owned().map_err(|_| {
        (
            StatusCode::SERVICE_UNAVAILABLE,
            "Geometry solver busy. Try again shortly.".into(),
        )
    })?;
    tokio::task::spawn_blocking(move || {
        let _permit = permit;
        solver(input)
    })
    .await
    .map_err(|error| {
        eprintln!("Geometry worker failed: {error}");
        (
            StatusCode::INTERNAL_SERVER_ERROR,
            "Geometry worker failed".into(),
        )
    })?
    .map(Json)
    .map_err(bad)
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
            post(|State(slots), Json(data)| async move {
                solve(slots, data, geometry::calibrate).await
            }),
        )
        .route(
            "/api/map",
            post(|State(slots), Json(scan)| async move { solve(slots, scan, geometry::map).await }),
        )
        .with_state(Arc::new(Semaphore::new(1)))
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
    let mut stdout = io::BufWriter::new(io::stdout().lock());
    let mut written = Ok(());
    session.replay(geometry::fit, |tick| {
        if written.is_ok() {
            written = serde_json::to_writer(&mut stdout, &tick)
                .map_err(io::Error::other)
                .and_then(|_| writeln!(stdout));
        }
    })?;
    written?;
    stdout.flush()?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[tokio::test]
    async fn busy_solver_does_not_queue_and_worker_panics_are_server_errors() {
        let slots = Arc::new(Semaphore::new(1));
        let permit = slots.clone().acquire_owned().await.unwrap();
        assert_eq!(
            solve(slots.clone(), (), Ok).await.unwrap_err().0,
            StatusCode::SERVICE_UNAVAILABLE
        );
        drop(permit);
        assert_eq!(
            solve(slots.clone(), (), |_| -> Result<(), String> { panic!() })
                .await
                .unwrap_err()
                .0,
            StatusCode::INTERNAL_SERVER_ERROR
        );
        let _ = solve(slots, (), Ok).await.unwrap();
    }
}
