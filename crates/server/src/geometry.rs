//! Native OpenCV bridge and geometry services.
mod calibration;
mod mapping;
pub use calibration::calibrate;
pub use mapping::map;

use kart_core::{vision::Extrinsic, Camera, Pixel, Point};

extern "C" {
    fn fit_pose(
        camera: *const f64,
        objects: *const f64,
        pixels: *const f64,
        count: i32,
        output: *mut f64,
    ) -> i32;
    fn marker_image(id: i32, output: *mut u8) -> i32;
}
pub fn fit(camera: &Camera, points: &[Point], pixels: &[Pixel]) -> Option<Extrinsic> {
    let mut out = [0.; 6];
    if points.len() != pixels.len() || points.len() < 4 {
        return None;
    }
    let count = i32::try_from(points.len()).ok()?;
    // SAFETY: Point is [f64; 3] and Pixel is repr(transparent) over [f64; 2].
    // Both slices contain count elements and the bridge writes six doubles.
    let ok = unsafe {
        fit_pose(
            camera.params().as_ptr(),
            points.as_ptr().cast(),
            pixels.as_ptr().cast(),
            count,
            out.as_mut_ptr(),
        )
    };
    (ok == 1 && out.iter().all(|v| v.is_finite())).then_some(out)
}
pub fn marker(id: u16) -> Option<Vec<u8>> {
    if id >= 587 {
        return None;
    }
    let mut pixels = vec![255; 96 * 96];
    // SAFETY: marker_image writes one byte per pixel of a fixed 96×96 image.
    if unsafe { marker_image(id.into(), pixels.as_mut_ptr()) } != 1 {
        return None;
    }
    // Portable, uncompressed 24-bit BMP in bottom-up row order.
    let mut out = vec![0; 54];
    out[0..2].copy_from_slice(b"BM");
    out[2..6].copy_from_slice(&(54u32 + 96 * 96 * 3).to_le_bytes());
    out[10] = 54;
    out[14] = 40;
    out[18] = 96;
    out[22] = 96;
    out[26] = 1;
    out[28] = 24;
    for row in pixels.as_chunks::<96>().0.iter().rev() {
        for &pixel in row {
            out.extend([pixel; 3]);
        }
    }
    Some(out)
}
