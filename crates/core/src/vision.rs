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
    let mut kart = Vec::new();
    let mut kart_pixels = Vec::new();
    for tag in tags {
        if let Some(p) = c.floor.tags.get(&tag.id) {
            floor.extend(square(c.floor.tag_size).map(|v| transform(&p.iso(), v)));
            floor_pixels.extend(tag.corners)
        }
        if let Some(corners) = c.rig.markers.get(&tag.id) {
            kart.extend(*corners);
            kart_pixels.extend(tag.corners)
        }
    }
    let camera_floor = iso(fit(&c.camera, &floor, &floor_pixels)?);
    let camera_kart = iso(fit(&c.camera, &kart, &kart_pixels)?);
    let world_kart = camera_floor.inverse() * camera_kart;
    let xyz = world_kart.translation.vector;
    let (roll, pitch, yaw) = world_kart.rotation.euler_angles();
    if xyz.z.abs() > 0.05 || roll.abs() > 0.35 || pitch.abs() > 0.35 {
        return None;
    }
    Some(Pose {
        x: xyz.x,
        y: xyz.y,
        yaw,
    })
}
