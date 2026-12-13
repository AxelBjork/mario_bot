mod https;
mod recordings;
mod run_log;

use kart_sim::{benchmark, render_svg, simulate, PoseSeed, SimulationCourse, SimulationOptions};
use serde::de::DeserializeOwned;
use std::{
    env,
    error::Error,
    fs,
    net::SocketAddr,
    path::{Path, PathBuf},
    process::ExitCode,
};

type AppResult<T> = Result<T, Box<dyn Error>>;
const DEFAULT_ADDRESS: &str = "127.0.0.1:8444";
const DEFAULT_CERTIFICATE: &str = "certs/server.pem";
const DEFAULT_KEY: &str = "certs/server-key.pem";
const DEFAULT_COURSE: &str = include_str!("../../../examples/demo-course.json");
const DEFAULT_POSE: &str = include_str!("../../../examples/demo-pose.json");
const DEFAULT_TURNS: &str = include_str!("../../../examples/benchmark-turns.json");
const BENCHMARK_USAGE: &str =
    "kart-sim benchmark PHYSICS_JSON OUT_JSON [--course FILE] [--pose FILE] [--turns FILE]";

struct TlsOptions {
    address: SocketAddr,
    certificate: PathBuf,
    key: PathBuf,
}

struct Args {
    course: Option<PathBuf>,
    pose: Option<PathBuf>,
    output_dir: PathBuf,
    simulation: SimulationOptions,
    tls: Option<TlsOptions>,
}

impl Args {
    fn parse(mut args: impl Iterator<Item = String>) -> AppResult<Option<Self>> {
        let first = args.next();
        let serving = first.as_deref() == Some("serve");
        let mut simulation = SimulationOptions::default();
        if serving {
            simulation.laps = 1;
        }
        let mut config = Self {
            course: None,
            pose: None,
            output_dir: "runs/demo".into(),
            simulation,
            tls: if serving {
                Some(TlsOptions {
                    address: DEFAULT_ADDRESS.parse()?,
                    certificate: DEFAULT_CERTIFICATE.into(),
                    key: DEFAULT_KEY.into(),
                })
            } else {
                None
            },
        };
        let mut input = first.into_iter().filter(|_| !serving).chain(args);
        while let Some(flag) = input.next() {
            let mut value = || {
                input
                    .next()
                    .ok_or_else(|| format!("missing value for {flag}"))
            };
            match flag.as_str() {
                "-h" | "--help" => return Ok(None),
                "--course" => config.course = Some(value()?.into()),
                "--pose" => config.pose = Some(value()?.into()),
                "--laps" => config.simulation.laps = value()?.parse()?,
                "--seed" => config.simulation.seed = value()?.parse()?,
                "--output-dir" if !serving => config.output_dir = value()?.into(),
                "--address" | "--cert" | "--key" if serving => {
                    let tls = config.tls.as_mut().expect("serve options available");
                    match flag.as_str() {
                        "--address" => tls.address = value()?.parse()?,
                        "--cert" => tls.certificate = value()?.into(),
                        _ => tls.key = value()?.into(),
                    }
                }
                _ => return Err(format!("unknown argument {flag:?}, see --help").into()),
            }
        }
        Ok(Some(config))
    }
}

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

async fn run() -> AppResult<()> {
    let mut input = env::args().skip(1).peekable();
    if input.peek().is_some_and(|arg| arg == "benchmark") {
        return run_benchmark(input.skip(1));
    }
    if input.peek().is_some_and(|arg| arg == "track-study") {
        input.next();
        const USAGE: &str =
            "Usage: kart-sim track-study PHYSICS_JSON OUT_JSON [COURSE_JSON POSE_JSON]";
        let input_path = input.next().ok_or(USAGE)?;
        let output_path = input.next().ok_or(USAGE)?;
        let course_path = input.next();
        let pose_path = input.next();
        if course_path.is_some() != pose_path.is_some() || input.next().is_some() {
            return Err(USAGE.into());
        }
        let physics = load_input(Some(Path::new(&input_path)), "")?;
        let course = load_input(course_path.as_deref().map(Path::new), DEFAULT_COURSE)?;
        let pose = load_input(pose_path.as_deref().map(Path::new), DEFAULT_POSE)?;
        let study = kart_sim::track_study(physics, &course, pose)?;
        fs::write(output_path, serde_json::to_vec_pretty(&study)?)?;
        return Ok(());
    }
    let Some(args) = Args::parse(input)? else {
        println!(
            "kart-sim [--course FILE] [--pose FILE] [--output-dir DIR] [--laps N] [--seed N]\n\
             kart-sim serve [--address IP:PORT] [--cert FILE] [--key FILE] [--course FILE] [--pose FILE] [--laps N] [--seed N]\n\
             {BENCHMARK_USAGE}\n\
             Defaults include the bundled stadium course and seed pose, 3 batch laps or 1 interactive lap, and seed 1.\n\
             The server listens on {DEFAULT_ADDRESS} with {DEFAULT_CERTIFICATE} and {DEFAULT_KEY}."
        );
        return Ok(());
    };
    let course: SimulationCourse = load_input(args.course.as_deref(), DEFAULT_COURSE)?;
    let initial: PoseSeed = load_input(args.pose.as_deref(), DEFAULT_POSE)?;
    let result = simulate(&course, initial, args.simulation)?;

    if let Some(tls) = args.tls {
        return https::serve(tls, course, initial, args.simulation, result).await;
    }

    fs::create_dir_all(&args.output_dir)?;
    let trace_path = args.output_dir.join("result.json");
    let report_path = args.output_dir.join("result.svg");
    let mut trace = serde_json::to_vec_pretty(&result)?;
    trace.push(b'\n');
    fs::write(&trace_path, trace)?;
    fs::write(&report_path, render_svg(&course, &result))?;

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
    println!("Driving command trace: {}", trace_path.display());
    println!("SVG result: {}", report_path.display());
    Ok(())
}

fn run_benchmark(mut args: impl Iterator<Item = String>) -> AppResult<()> {
    let profile = args.next().ok_or(BENCHMARK_USAGE)?;
    if profile == "--help" || profile == "-h" {
        println!("{BENCHMARK_USAGE}");
        return Ok(());
    }
    let output = args.next().ok_or(BENCHMARK_USAGE)?;
    let (mut course, mut pose, mut turns) = (None, None, None);
    while let Some(flag) = args.next() {
        let destination = match flag.as_str() {
            "--course" => &mut course,
            "--pose" => &mut pose,
            "--turns" => &mut turns,
            _ => return Err(format!("unknown benchmark option {flag:?}").into()),
        };
        *destination = Some(PathBuf::from(args.next().ok_or(BENCHMARK_USAGE)?));
    }
    let report = benchmark(
        load_input(Some(Path::new(&profile)), "")?,
        &load_input(course.as_deref(), DEFAULT_COURSE)?,
        load_input(pose.as_deref(), DEFAULT_POSE)?,
        load_input(turns.as_deref(), DEFAULT_TURNS)?,
    )?;
    let path = Path::new(&output);
    if let Some(parent) = path
        .parent()
        .filter(|parent| !parent.as_os_str().is_empty())
    {
        fs::create_dir_all(parent)?;
    }
    fs::write(path, serde_json::to_vec_pretty(&report)?)?;
    println!("Chassis benchmark report: {}", path.display());
    Ok(())
}

fn load_input<T: DeserializeOwned>(path: Option<&Path>, bundled: &str) -> AppResult<T> {
    match path {
        Some(path) => {
            let bytes = fs::read(path).map_err(|error| format!("{}: {error}", path.display()))?;
            Ok(serde_json::from_slice(&bytes)
                .map_err(|error| format!("{}: {error}", path.display()))?)
        }
        None => Ok(serde_json::from_str(bundled)?),
    }
}
