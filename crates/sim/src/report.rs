use crate::{CommandFrame, SimulationCourse, SimulationResult};
use kart_core::Pose;
use std::fmt::Write as _;

pub fn render_svg(course: &SimulationCourse, result: &SimulationResult) -> String {
    let map = SvgMap::new(course, result, 36.0, 78.0, 630.0, 550.0);
    let mut svg = String::new();
    writeln!(
        svg,
        r#"<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="680" viewBox="0 0 1120 680" role="img" aria-labelledby="title desc">"#
    )
    .unwrap();
    writeln!(svg, "<title id=\"title\">Mario Bot cart simulation</title>").unwrap();
    writeln!(
        svg,
        "<desc id=\"desc\">Closed-loop cart path, pose detections, and driving commands.</desc>"
    )
    .unwrap();
    writeln!(
        svg,
        "<rect width=\"100%\" height=\"100%\" fill=\"#f7f9fc\"/>"
    )
    .unwrap();
    writeln!(
        svg,
        "<text x=\"36\" y=\"38\" class=\"title\">Cart loop simulation</text>"
    )
    .unwrap();
    writeln!(svg, "<text x=\"36\" y=\"59\" class=\"subtitle\">Status: {:?} · {:.2} / {} laps · {:.3} m RMS cross-track</text>", result.status, result.metrics.completed_laps, result.metrics.requested_laps, result.metrics.cross_track_rmse_m).unwrap();
    writeln!(svg, "<style>text{{font:13px system-ui,sans-serif;fill:#344054}}.title{{font-size:22px;font-weight:650;fill:#101828}}.subtitle{{font-size:13px;fill:#667085}}.axis{{stroke:#98a2b3;stroke-width:1}}.grid{{stroke:#e4e7ec;stroke-width:1}}.legend{{font-size:12px}}</style>").unwrap();

    // Track map and closed-loop trails.
    let track_d = map.closed_path(&course.path);
    writeln!(svg, "<rect x=\"36\" y=\"78\" width=\"630\" height=\"550\" rx=\"8\" fill=\"#fff\" stroke=\"#d0d5dd\"/>").unwrap();
    writeln!(svg, "<path d=\"{track_d}\" fill=\"none\" stroke=\"#e4e7ec\" stroke-width=\"{:.1}\" stroke-linejoin=\"round\"/>", (course.lane_width * map.scale).max(2.0)).unwrap();
    writeln!(svg, "<path d=\"{track_d}\" fill=\"none\" stroke=\"#98a2b3\" stroke-width=\"1.5\" stroke-dasharray=\"5 5\" stroke-linejoin=\"round\"/>").unwrap();
    let actual = map.polyline(
        result
            .commands
            .iter()
            .map(|frame| frame.actual_pose)
            .chain([result.final_pose]),
    );
    writeln!(svg, "<polyline points=\"{actual}\" fill=\"none\" stroke=\"#175cd3\" stroke-width=\"2.5\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/>").unwrap();
    let estimated = map.polyline(
        result
            .commands
            .iter()
            .filter_map(|frame| frame.estimated_pose),
    );
    writeln!(svg, "<polyline points=\"{estimated}\" fill=\"none\" stroke=\"#f79009\" stroke-width=\"1.6\" stroke-dasharray=\"5 4\" stroke-linejoin=\"round\"/>").unwrap();
    for frame in result
        .commands
        .iter()
        .filter(|frame| frame.detection_pose.is_some())
    {
        let pose = frame.detection_pose.unwrap();
        let (x, y) = map.point(pose.x, pose.y);
        writeln!(svg, "<circle cx=\"{x:.1}\" cy=\"{y:.1}\" r=\"3.3\" fill=\"#12b76a\" stroke=\"white\" stroke-width=\"1\"/>").unwrap();
    }
    if let Some(first) = result.commands.first() {
        let (x, y) = map.point(first.actual_pose.x, first.actual_pose.y);
        writeln!(svg, "<circle cx=\"{x:.1}\" cy=\"{y:.1}\" r=\"6\" fill=\"#175cd3\" stroke=\"white\" stroke-width=\"2\"/>").unwrap();
    }
    let legend_y = 652.0;
    for (color, label, dash, x) in [
        ("#98a2b3", "track", "5 5", 48.0),
        ("#175cd3", "actual", "", 170.0),
        ("#f79009", "estimate", "5 4", 270.0),
        ("#12b76a", "detections", "", 375.0),
    ] {
        if label == "detections" {
            writeln!(
                svg,
                "<circle cx=\"{x:.1}\" cy=\"{legend_y:.1}\" r=\"3.3\" fill=\"{color}\"/>"
            )
            .unwrap();
        } else {
            writeln!(svg, "<line x1=\"{x:.1}\" y1=\"{legend_y:.1}\" x2=\"{:.1}\" y2=\"{legend_y:.1}\" stroke=\"{color}\" stroke-width=\"2.5\" stroke-dasharray=\"{dash}\"/>", x + 24.0).unwrap();
        }
        writeln!(
            svg,
            "<text x=\"{:.1}\" y=\"{:.1}\" class=\"legend\">{label}</text>",
            x + 30.0,
            legend_y + 4.0
        )
        .unwrap();
    }

    // Command channels over simulation time.
    writeln!(svg, "<rect x=\"690\" y=\"78\" width=\"394\" height=\"550\" rx=\"8\" fill=\"#fff\" stroke=\"#d0d5dd\"/>").unwrap();
    writeln!(svg, "<text x=\"714\" y=\"108\" class=\"title\" style=\"font-size:16px\">Driving commands</text>").unwrap();
    let speed_range = result
        .commands
        .iter()
        .map(|frame| frame.plant.actual_speed_mps.abs())
        .fold(
            course
                .rig
                .speed
                .max(result.final_state.actual_speed_mps.abs()),
            f64::max,
        );
    render_chart(
        &mut svg,
        result,
        132.,
        "Speed (m/s)",
        "#175cd3",
        speed_range,
        |frame| (frame.command.speed, frame.plant.actual_speed_mps),
    );
    render_chart(
        &mut svg,
        result,
        380.,
        "Steering (rad)",
        "#7f56d9",
        course.rig.max_steer,
        |frame| (frame.command.steering.0, frame.plant.actual_steering_rad),
    );
    writeln!(
        svg,
        "<text x=\"714\" y=\"602\" class=\"subtitle\">Solid: Applied · dashed: Command.</text>"
    )
    .unwrap();
    writeln!(svg, "</svg>").unwrap();
    svg
}

fn render_chart(
    svg: &mut String,
    result: &SimulationResult,
    y: f64,
    label: &str,
    color: &str,
    range: f64,
    channel: impl Fn(&CommandFrame) -> (f64, f64),
) {
    let x = 714.0;
    writeln!(
        svg,
        "<text x=\"{x:.1}\" y=\"{:.1}\" class=\"legend\">{label}</text>",
        y + 15.0
    )
    .unwrap();
    let left = x + 42.0;
    let top = y + 24.0;
    let plot_w = 294.0;
    let plot_h = 135.0;
    for fraction in 0..=4 {
        let grid_y = top + plot_h * fraction as f64 / 4.0;
        writeln!(svg, "<line x1=\"{left:.1}\" y1=\"{grid_y:.1}\" x2=\"{:.1}\" y2=\"{grid_y:.1}\" class=\"grid\"/>", left + plot_w).unwrap();
    }
    writeln!(
        svg,
        "<line x1=\"{left:.1}\" y1=\"{top:.1}\" x2=\"{left:.1}\" y2=\"{:.1}\" class=\"axis\"/>",
        top + plot_h
    )
    .unwrap();
    writeln!(
        svg,
        "<line x1=\"{left:.1}\" y1=\"{:.1}\" x2=\"{:.1}\" y2=\"{:.1}\" class=\"axis\"/>",
        top + plot_h,
        left + plot_w,
        top + plot_h
    )
    .unwrap();
    let start = result.initial_detection.at_ms;
    let time_span = result.elapsed_ms.max(1.0);
    let mut requested = String::new();
    let mut actual = String::new();
    for frame in &result.commands {
        let px = left + (frame.at_ms - start) / time_span * plot_w;
        let (target, applied) = channel(frame);
        for (points, value) in [(&mut requested, target), (&mut actual, applied)] {
            let py = top + (1.0 - (value / range).clamp(-1.0, 1.0)) * 0.5 * plot_h;
            write!(points, "{px:.1},{py:.1} ").unwrap();
        }
    }
    writeln!(svg, "<polyline points=\"{requested}\" fill=\"none\" stroke=\"{color}\" stroke-opacity=\".50\" stroke-dasharray=\"3 3\" stroke-width=\"1.5\"/>").unwrap();
    writeln!(svg, "<polyline points=\"{actual}\" fill=\"none\" stroke=\"{color}\" stroke-width=\"2\" stroke-linejoin=\"round\"/>").unwrap();
    writeln!(
        svg,
        "<text x=\"{left:.1}\" y=\"{:.1}\" class=\"subtitle\">0 s</text>",
        top + plot_h + 20.0
    )
    .unwrap();
    writeln!(
        svg,
        "<text x=\"{:.1}\" y=\"{:.1}\" text-anchor=\"end\" class=\"subtitle\">{:.1} s</text>",
        left + plot_w,
        top + plot_h + 20.0,
        time_span / 1000.0
    )
    .unwrap();
    writeln!(svg, "<text x=\"{x:.1}\" y=\"{:.1}\" class=\"subtitle\">+{range:.2}</text><text x=\"{x:.1}\" y=\"{:.1}\" class=\"subtitle\">−{range:.2}</text>", top + 5.0, top + plot_h).unwrap();
}

struct SvgMap {
    min_x: f64,
    min_y: f64,
    scale: f64,
    x: f64,
    y: f64,
    height: f64,
}

impl SvgMap {
    fn new(
        course: &SimulationCourse,
        result: &SimulationResult,
        x: f64,
        y: f64,
        width: f64,
        height: f64,
    ) -> Self {
        let pad = course.lane_width * 0.5 + 0.08;
        let mut min_x = course
            .path
            .iter()
            .map(|p| p[0])
            .fold(f64::INFINITY, f64::min)
            - pad;
        let mut max_x = course
            .path
            .iter()
            .map(|p| p[0])
            .fold(f64::NEG_INFINITY, f64::max)
            + pad;
        let mut min_y = course
            .path
            .iter()
            .map(|p| p[1])
            .fold(f64::INFINITY, f64::min)
            - pad;
        let mut max_y = course
            .path
            .iter()
            .map(|p| p[1])
            .fold(f64::NEG_INFINITY, f64::max)
            + pad;
        for pose in result
            .commands
            .iter()
            .map(|frame| frame.actual_pose)
            .chain([result.final_pose])
        {
            min_x = min_x.min(pose.x);
            max_x = max_x.max(pose.x);
            min_y = min_y.min(pose.y);
            max_y = max_y.max(pose.y);
        }
        let scale = (width / (max_x - min_x)).min(height / (max_y - min_y));
        let extent_x = (max_x - min_x) * scale;
        let extent_y = (max_y - min_y) * scale;
        Self {
            min_x,
            min_y,
            scale,
            x: x + (width - extent_x) * 0.5,
            y: y + (height - extent_y) * 0.5,
            height: max_y - min_y,
        }
    }

    fn point(&self, x: f64, y: f64) -> (f64, f64) {
        (
            self.x + (x - self.min_x) * self.scale,
            self.y + (self.height - (y - self.min_y)) * self.scale,
        )
    }

    fn polyline(&self, poses: impl Iterator<Item = Pose>) -> String {
        let mut points = String::new();
        for pose in poses {
            let (x, y) = self.point(pose.x, pose.y);
            write!(points, "{x:.1},{y:.1} ").unwrap();
        }
        points
    }

    fn closed_path(&self, path: &[[f64; 2]]) -> String {
        let mut d = String::new();
        for (i, point) in path.iter().enumerate() {
            let (x, y) = self.point(point[0], point[1]);
            if i == 0 {
                write!(d, "M {x:.1} {y:.1}").unwrap();
            } else {
                write!(d, " L {x:.1} {y:.1}").unwrap();
            }
        }
        d.push_str(" Z");
        d
    }
}
