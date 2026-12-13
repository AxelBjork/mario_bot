use crate::PhysicsConfig;
use kart_core::{DriveModel, Pose, Track, WorldPoint};
use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct SimulationCourse {
    /// Vehicle dimensions and planner settings.
    pub rig: DriveModel,
    pub path: Vec<WorldPoint>,
    /// Optional control points for the browser's smooth track editor.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub anchors: Option<Vec<WorldPoint>>,
    pub lane_width: f64,
    /// Optional physics overrides. Omission retains legacy rig geometry.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub physics: Option<PhysicsConfig>,
}

#[derive(Clone, Copy, Debug, Default, Deserialize)]
pub struct PlannerLimits {
    pub speed_mps: Option<f64>,
    pub corner_accel_g: Option<f64>,
}

#[derive(Serialize)]
pub struct PlannerLimitOptions {
    speed_mps: LimitRange,
    corner_accel_g: LimitRange,
}

#[derive(Serialize)]
struct LimitRange {
    default: f64,
    min: f64,
    max: f64,
}

impl LimitRange {
    fn new(default: f64, min: f64, max: f64) -> Self {
        Self {
            default,
            min: min.min(default),
            max: max.max(default),
        }
    }

    fn validate(&self, value: f64, label: &str, unit: &str) -> Result<(), String> {
        if (self.min..=self.max).contains(&value) {
            Ok(())
        } else {
            Err(format!(
                "{label} must be between {} and {} {unit}",
                self.min, self.max
            ))
        }
    }
}

impl PlannerLimitOptions {
    pub fn new(rig: DriveModel, physics: PhysicsConfig) -> Self {
        let max_speed = ((physics.steady_speed_mps() * 100.0).round() / 100.0).max(0.15);
        Self {
            speed_mps: LimitRange::new(rig.speed, 0.15, max_speed),
            corner_accel_g: LimitRange::new(
                rig.corner_accel_mps2 / physics.vehicle.gravity,
                0.015,
                0.600,
            ),
        }
    }
}

impl PlannerLimits {
    pub fn apply(self, course: &mut SimulationCourse) -> Result<(), String> {
        if self.speed_mps.is_none() && self.corner_accel_g.is_none() {
            return Ok(());
        }
        let physics = course.physics_config()?;
        let mut rig = course.rig;
        let options = PlannerLimitOptions::new(rig, physics);
        if let Some(speed) = self.speed_mps {
            options.speed_mps.validate(speed, "Speed limit", "m/s")?;
            rig.speed = speed;
        }
        if let Some(accel) = self.corner_accel_g {
            options
                .corner_accel_g
                .validate(accel, "Cornering limit", "g")?;
            rig.corner_accel_mps2 = accel * physics.vehicle.gravity;
        }
        course.rig = rig;
        Ok(())
    }
}

impl SimulationCourse {
    pub(crate) fn track(&self) -> Track<'_> {
        Track {
            path: &self.path,
            lane_width: self.lane_width,
            drive: &self.rig,
        }
    }

    pub(crate) fn physics_config(&self) -> Result<PhysicsConfig, String> {
        if let Some(config) = self.physics {
            if (self.rig.wheelbase - config.vehicle.wheelbase_m).abs() > 1e-6
                || (self.rig.max_steer - config.steering.max_angle_rad).abs() > 1e-6
            {
                return Err(
                    "Explicit physics wheelbase and steering limit must agree with the rig".into(),
                );
            }
            return Ok(config);
        }

        // Older course files specified geometry only in the controller rig.
        let mut config = PhysicsConfig::default();
        let geometry_scale = self.rig.wheelbase / config.vehicle.wheelbase_m;
        config.vehicle.wheelbase_m = self.rig.wheelbase;
        config.vehicle.cg_to_front_m *= geometry_scale;
        config.vehicle.cg_to_rear_m *= geometry_scale;
        config.steering.max_angle_rad = self.rig.max_steer;
        config.steering.mechanical_stop_rad =
            config.steering.mechanical_stop_rad.max(self.rig.max_steer);
        Ok(config)
    }
}

#[derive(Clone, Copy, Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct PoseSeed {
    pub at_ms: f64,
    pub pose: Pose,
}

/// Keep the initial pose in the start segment's coordinate frame after an edit.
pub fn remap_start(original: &[WorldPoint], edited: &[WorldPoint], mut seed: PoseSeed) -> PoseSeed {
    let ([a, b, ..], [c, d, ..]) = (original, edited) else {
        return seed;
    };
    if a == c && b == d {
        return seed;
    }
    let heading = |from: &WorldPoint, to: &WorldPoint| (to[1] - from[1]).atan2(to[0] - from[0]);
    let delta = heading(c, d) - heading(a, b);
    let (sin, cos) = delta.sin_cos();
    let x = seed.pose.x - a[0];
    let y = seed.pose.y - a[1];
    seed.pose.x = c[0] + cos * x - sin * y;
    seed.pose.y = c[1] + sin * x + cos * y;
    seed.pose.yaw += delta;
    seed
}

#[derive(Clone, Copy, Debug)]
pub struct SimulationOptions {
    pub laps: u32,
    pub seed: u64,
}

impl Default for SimulationOptions {
    fn default() -> Self {
        Self { laps: 3, seed: 1 }
    }
}
