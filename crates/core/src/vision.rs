use super::*;
use nalgebra::Point3;
/// Rodrigues vector followed by translation: object frame to camera frame.
pub type Extrinsic = [f64; 6];
pub fn iso(p: Extrinsic) -> Isometry3<f64> {
    Isometry3::new(
        Vector3::new(p[3], p[4], p[5]),
        Vector3::new(p[0], p[1], p[2]),
    )
}
pub fn extrinsic(t: Isometry3<f64>) -> Extrinsic {
    let r = t.rotation.scaled_axis();
    let v = t.translation.vector;
    [r.x, r.y, r.z, v.x, v.y, v.z]
}
pub fn transform(t: &Isometry3<f64>, p: Point) -> Point {
    (t * Point3::from(p)).into()
}
pub fn locate(
    c: &Course,
    tags: &[Tag],
    mut fit: impl FnMut(&Camera, &[Point], &[Pixel]) -> Option<Extrinsic>,
) -> Option<Pose> {
    let mut floor = Vec::new();
    let mut floor_pixels = Vec::new();
    for tag in tags {
        if let Some(p) = c.floor.tags.get(&tag.id) {
            floor.extend(square(c.floor.tag_size).map(|v| transform(&p.iso(), v)));
            floor_pixels.extend(tag.corners)
        }
    }
    let camera_floor = iso(fit(&c.camera, &floor, &floor_pixels)?);
    let floor_camera = camera_floor.inverse();
    if floor_camera.translation.vector.z <= 0.0 {
        return None;
    }
    // The rear axle stays on the calibrated floor. Intersect each detected ray
    // at its known mounting height and fit only the kart's x, y and yaw.
    let kart: Vec<_> = tags
        .iter()
        .filter_map(|tag| Some((c.rig.markers.get(&tag.id)?, &tag.corners)))
        .filter_map(|(corners, pixels)| {
            let mut observed = [[0.0; 2]; 4];
            for (i, (&point, &pixel)) in corners.iter().zip(pixels).enumerate() {
                observed[i] = intersect_height(&c.camera, &floor_camera, pixel, point[2])?;
            }
            Some((corners, pixels, observed))
        })
        .collect();
    let pairs = |indices: &[usize]| {
        let pairs = indices.iter().flat_map(|&i| {
            let (corners, _, observed) = &kart[i];
            corners
                .iter()
                .zip(observed)
                .map(|(point, &xy)| ([point[0], point[1]], xy))
        });
        fit_planar(pairs)
    };
    let error = |pose: Pose, index: usize| {
        let camera_kart = camera_floor * pose.iso();
        let (corners, pixels, _) = &kart[index];
        let mut squared = 0.0;
        for (&point, &Pixel([u, v])) in corners.iter().zip(*pixels) {
            let Pixel([x, y]) = c.camera.project(transform(&camera_kart, point))?;
            squared += (x - u).powi(2) + (y - v).powi(2);
        }
        Some((squared / 4.0).sqrt())
    };
    let all: Vec<_> = (0..kart.len()).collect();
    // Vote by complete tags so a grazing or partly obscured marker cannot
    // introduce several independent bad constraints.
    let inliers = |pose| {
        all.iter()
            .copied()
            .filter(|&i| error(pose, i).is_some_and(|rms| rms <= 3.0))
            .collect::<Vec<_>>()
    };
    let candidates = pairs(&all)
        .into_iter()
        .chain(all.iter().filter_map(|&i| pairs(&[i])));
    let best = candidates.map(inliers).max_by_key(Vec::len)?;
    if best.is_empty() || best.len() <= kart.len() / 2 {
        return None;
    }
    let pose = pairs(&best)?;
    best.iter()
        .all(|&i| error(pose, i).is_some_and(|rms| rms <= 3.0))
        .then_some(pose)
}

fn intersect_height(
    camera: &Camera,
    floor_camera: &Isometry3<f64>,
    Pixel([u, v]): Pixel,
    height: f64,
) -> Option<WorldPoint> {
    let target_x = (u - camera.cx) / camera.fx;
    let target_y = (v - camera.cy) / camera.fy;
    let [k1, k2, p1, p2, k3] = camera.distortion;
    let (mut x, mut y) = (target_x, target_y);
    for _ in 0..8 {
        let r2 = x * x + y * y;
        let scale = 1.0 + r2 * (k1 + r2 * (k2 + r2 * k3));
        let residual_x = x * scale + 2.0 * p1 * x * y + p2 * (r2 + 2.0 * x * x) - target_x;
        let residual_y = y * scale + p1 * (r2 + 2.0 * y * y) + 2.0 * p2 * x * y - target_y;
        if residual_x.hypot(residual_y) < 1e-10 {
            break;
        }
        let slope = 2.0 * (k1 + r2 * (2.0 * k2 + 3.0 * r2 * k3));
        let xx = scale + slope * x * x + 2.0 * p1 * y + 6.0 * p2 * x;
        let xy = slope * x * y + 2.0 * p1 * x + 2.0 * p2 * y;
        let yy = scale + slope * y * y + 6.0 * p1 * y + 2.0 * p2 * x;
        let determinant = xx * yy - xy * xy;
        if !determinant.is_finite() || determinant <= 1e-8 {
            return None;
        }
        x -= (yy * residual_x - xy * residual_y) / determinant;
        y -= (xx * residual_y - xy * residual_x) / determinant;
    }
    let Pixel([projected_u, projected_v]) = camera.project([x, y, 1.0])?;
    let reprojection_error = (projected_u - u).hypot(projected_v - v);
    if !reprojection_error.is_finite() || reprojection_error > 0.1 {
        return None;
    }
    let ray = floor_camera.rotation * Vector3::new(x, y, 1.0);
    let origin = floor_camera.translation.vector;
    let depth = (height - origin.z) / ray.z;
    if !depth.is_finite() || depth <= 0.0 || ray.z.abs() < 0.05 {
        return None;
    }
    let intersection = origin + ray * depth;
    Some([intersection.x, intersection.y])
}

fn fit_planar(pairs: impl Iterator<Item = (WorldPoint, WorldPoint)> + Clone) -> Option<Pose> {
    let (mut local, mut world, count) =
        pairs
            .clone()
            .fold(([0.0; 2], [0.0; 2], 0), |(local, world, count), (a, b)| {
                (
                    [local[0] + a[0], local[1] + a[1]],
                    [world[0] + b[0], world[1] + b[1]],
                    count + 1,
                )
            });
    if count < 4 {
        return None;
    }
    for i in 0..2 {
        local[i] /= f64::from(count);
        world[i] /= f64::from(count);
    }
    let (dot, cross) = pairs.fold((0.0, 0.0), |(dot, cross), (a, b)| {
        let [ax, ay] = [a[0] - local[0], a[1] - local[1]];
        let [bx, by] = [b[0] - world[0], b[1] - world[1]];
        (dot + ax * bx + ay * by, cross + ax * by - ay * bx)
    });
    if dot.hypot(cross) < 1e-8 {
        return None;
    }
    let yaw = cross.atan2(dot);
    let (sin, cos) = yaw.sin_cos();
    Some(Pose {
        x: world[0] - cos * local[0] + sin * local[1],
        y: world[1] - sin * local[0] - cos * local[1],
        yaw,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn intersects_distorted_pixel_rays_at_the_known_tag_height() {
        let camera = Camera {
            width: 1280,
            height: 720,
            fx: 820.0,
            fy: 790.0,
            cx: 640.0,
            cy: 360.0,
            distortion: [-0.12, 0.05, 0.003, -0.002, 0.01],
        };
        let floor_camera = iso([-2.8, 0.1, 0.2, 0.0, -0.85, 1.6]);
        let point = [0.95, 0.10, 0.20];
        let pixel = camera
            .project(transform(&floor_camera.inverse(), point))
            .unwrap();
        let [x, y] = intersect_height(&camera, &floor_camera, pixel, point[2]).unwrap();
        assert!((x - point[0]).hypot(y - point[1]) < 1e-6);
    }
}
