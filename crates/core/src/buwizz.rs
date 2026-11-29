//! BuWizz 3 application protocol v3.22. PU1 drive, PU2 relative-position steering.
use serde::{Deserialize, Serialize};
pub const SERVICE: &str = "500592d1-74fb-4481-88b3-9919b1676e93";
pub const APPLICATION: &str = "50052901-74fb-4481-88b3-9919b1676e93";
pub const PORT_MODES: [u8; 5] = [0x50, 0x14, 0x15, 0x10, 0x10];
pub const BRAKE_ON_TIMEOUT: [u8; 2] = [0x34, 0];
pub const WATCHDOG: [u8; 2] = [0x35, 1];
pub fn motor_packet(speed: i32, steering: i32) -> [u8; 21] {
    let mut bytes = [0; 21];
    bytes[0] = 0x31;
    bytes[1..5].copy_from_slice(&speed.to_le_bytes());
    bytes[5..9].copy_from_slice(&steering.to_le_bytes());
    bytes[19] = 3;
    bytes
}
#[derive(Clone, Copy, Debug, Serialize, Deserialize)]
pub struct Feedback {
    pub drive: i32,
    pub steering: i32,
    pub drive_type: u8,
    pub steer_type: u8,
    pub healthy: bool,
    pub volts: f64,
}
pub fn status(data: &[u8]) -> Option<Feedback> {
    if data.len() < 54 || data[0] != 1 {
        return None;
    }
    Some(Feedback {
        drive: i32::from_le_bytes(data[26..30].try_into().ok()?),
        steering: i32::from_le_bytes(data[34..38].try_into().ok()?),
        drive_type: data[22],
        steer_type: data[30],
        healthy: data[1] & 1 == 0 && data[1] & 0x18 != 0 && data[22] != 0 && data[30] != 0,
        volts: 9. + 0.05 * data[2] as f64,
    })
}
