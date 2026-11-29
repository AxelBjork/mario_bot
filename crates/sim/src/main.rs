use axum::{
    extract::{DefaultBodyLimit, State},
    http::{header, StatusCode},
    response::IntoResponse,
    routing::{get, post},
    Json, Router,
};
use axum_server::tls_rustls::RustlsConfig;
use kart_core::Course;
use kart_sim::{render_svg, simulate, PoseSeed, SimulationOptions, SimulationResult};
use serde::Serialize;
use std::{env, fs, net::SocketAddr, path::PathBuf, process::ExitCode, sync::Arc};

const DEFAULT_COURSE: &str = "examples/demo-course.json";
const DEFAULT_POSE: &str = "examples/demo-pose.json";
const DEFAULT_OUTPUT: &str = "runs/demo";
const DEFAULT_ADDRESS: &str = "127.0.0.1:8444";
const DEFAULT_CERTIFICATE: &str = "certs/server.pem";
const DEFAULT_KEY: &str = "certs/server-key.pem";

#[tokio::main]
async fn main() -> ExitCode {
    match run().await {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("kart-sim: {error}");
            ExitCode::FAILURE
        }
    }
}

async fn run() -> Result<(), Box<dyn std::error::Error>> {
    let args = env::args().skip(1).collect::<Vec<_>>();
    if args.first().is_some_and(|arg| arg == "serve") {
        return serve(&args[1..]).await;
    }
    if args
        .first()
        .is_some_and(|arg| arg == "--help" || arg == "-h")
    {
        print_help();
        return Ok(());
    }

    run_cli(&args)
}

fn run_cli(args: &[String]) -> Result<(), Box<dyn std::error::Error>> {
    if args.iter().any(|arg| arg == "--help" || arg == "-h") {
        print_help();
        return Ok(());
    }
    let (course_path, pose_path, output_dir, options) = parse_simulation_args(args)?;
    let course: Course = serde_json::from_slice(&fs::read(&course_path)?)?;
    let seed: PoseSeed = serde_json::from_slice(&fs::read(&pose_path)?)?;
    let result = simulate(&course, seed, options)?;
    fs::create_dir_all(&output_dir)?;
    let result_path = output_dir.join("result.json");
    let svg_path = output_dir.join("result.svg");
    let mut json = serde_json::to_vec_pretty(&result)?;
    json.push(b'\n');
    fs::write(&result_path, json)?;
    fs::write(&svg_path, render_svg(&course, &result))?;

    println!("Status: {:?}", result.status);
    println!(
        "Completed laps: {:.2}/{}",
        result.metrics.completed_laps, result.metrics.requested_laps
    );
    println!(
        "Cross-track RMSE: {:.3} m",
        result.metrics.cross_track_rmse_m
    );
    println!("Commands: {}", result.metrics.command_count);
    println!("Driving command trace: {}", result_path.display());
    println!("SVG result: {}", svg_path.display());
    Ok(())
}

fn parse_simulation_args(
    args: &[String],
) -> Result<(PathBuf, PathBuf, PathBuf, SimulationOptions), Box<dyn std::error::Error>> {
    let mut course_path = PathBuf::from(DEFAULT_COURSE);
    let mut pose_path = PathBuf::from(DEFAULT_POSE);
    let mut output_dir = PathBuf::from(DEFAULT_OUTPUT);
    let mut options = SimulationOptions::default();

    let mut args = args.iter();
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--course" => course_path = PathBuf::from(value(&mut args, "--course")?),
            "--pose" => pose_path = PathBuf::from(value(&mut args, "--pose")?),
            "--output-dir" => output_dir = PathBuf::from(value(&mut args, "--output-dir")?),
            "--laps" => options.laps = value(&mut args, "--laps")?.parse()?,
            "--seed" => options.seed = value(&mut args, "--seed")?.parse()?,
            other => return Err(format!("Unknown argument {other:?}; use --help for usage").into()),
        }
    }

    Ok((course_path, pose_path, output_dir, options))
}

async fn serve(args: &[String]) -> Result<(), Box<dyn std::error::Error>> {
    let mut address = DEFAULT_ADDRESS.to_owned();
    let mut certificate = PathBuf::from(DEFAULT_CERTIFICATE);
    let mut key = PathBuf::from(DEFAULT_KEY);
    let mut course_path = PathBuf::from(DEFAULT_COURSE);
    let mut pose_path = PathBuf::from(DEFAULT_POSE);
    let mut options = SimulationOptions::default();

    let mut args = args.iter();
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--help" | "-h" => {
                print_help();
                return Ok(());
            }
            "--address" => address = value(&mut args, "--address")?.to_owned(),
            "--cert" => certificate = PathBuf::from(value(&mut args, "--cert")?),
            "--key" => key = PathBuf::from(value(&mut args, "--key")?),
            "--course" => course_path = PathBuf::from(value(&mut args, "--course")?),
            "--pose" => pose_path = PathBuf::from(value(&mut args, "--pose")?),
            "--laps" => options.laps = value(&mut args, "--laps")?.parse()?,
            "--seed" => options.seed = value(&mut args, "--seed")?.parse()?,
            other => return Err(format!("Unknown server argument {other:?}; use --help").into()),
        }
    }

    let address: SocketAddr = address.parse()?;
    let course: Course = serde_json::from_slice(&fs::read(&course_path)?)?;
    let initial: PoseSeed = serde_json::from_slice(&fs::read(&pose_path)?)?;
    let initial_result = simulate(&course, initial, options)?;

    rustls::crypto::ring::default_provider()
        .install_default()
        .map_err(|_| "TLS provider already installed")?;
    let tls = RustlsConfig::from_pem_file(certificate, key).await?;
    let state = Arc::new(ServerState {
        course,
        initial,
        options,
        initial_result,
    });
    let app = Router::new()
        .route("/", get(index))
        .route("/app.js", get(script))
        .route("/app.css", get(styles))
        .route("/api/demo", get(demo))
        .route("/api/simulate", post(recalculate))
        .layer(DefaultBodyLimit::max(2 * 1024 * 1024))
        .with_state(state);

    eprintln!("Serving the kart simulator at https://{address}");
    eprintln!("Drag path markers to edit; drag the empty map to pan; shift-drag to move the path.");
    axum_server::bind_rustls(address, tls)
        .serve(app.into_make_service())
        .await?;
    Ok(())
}

struct ServerState {
    course: Course,
    initial: PoseSeed,
    options: SimulationOptions,
    initial_result: SimulationResult,
}

#[derive(Serialize)]
struct DemoPayload {
    course: Course,
    result: SimulationResult,
}

async fn demo(State(state): State<Arc<ServerState>>) -> Json<DemoPayload> {
    Json(DemoPayload {
        course: state.course.clone(),
        result: state.initial_result.clone(),
    })
}

async fn recalculate(
    State(state): State<Arc<ServerState>>,
    Json(course): Json<Course>,
) -> Result<Json<SimulationResult>, (StatusCode, String)> {
    tokio::task::spawn_blocking(move || simulate(&course, state.initial, state.options))
        .await
        .map_err(|error| (StatusCode::INTERNAL_SERVER_ERROR, error.to_string()))?
        .map(Json)
        .map_err(|error| (StatusCode::UNPROCESSABLE_ENTITY, error))
}

async fn index() -> impl IntoResponse {
    (
        [(header::CONTENT_TYPE, "text/html; charset=utf-8")],
        include_str!("../../../web/sim.html"),
    )
}

async fn script() -> impl IntoResponse {
    (
        [(header::CONTENT_TYPE, "text/javascript; charset=utf-8")],
        include_str!("../../../web/sim.js"),
    )
}

async fn styles() -> impl IntoResponse {
    (
        [(header::CONTENT_TYPE, "text/css; charset=utf-8")],
        include_str!("../../../web/sim.css"),
    )
}

fn value<'a>(
    args: &mut impl Iterator<Item = &'a String>,
    name: &str,
) -> Result<&'a str, Box<dyn std::error::Error>> {
    args.next()
        .map(String::as_str)
        .ok_or_else(|| format!("Missing value for {name}").into())
}

fn print_help() {
    println!(
        "kart-sim [--course FILE] [--pose FILE] [--output-dir DIR] [--laps N] [--seed N]\n\
         kart-sim serve [--address IP:PORT] [--cert FILE] [--key FILE] [--course FILE] [--pose FILE] [--laps N] [--seed N]\n\
         Defaults: {DEFAULT_COURSE}, {DEFAULT_POSE}, 3 laps, seed 1.\n\
         The server defaults to https://127.0.0.1:8444 using {DEFAULT_CERTIFICATE} and {DEFAULT_KEY}."
    );
}
