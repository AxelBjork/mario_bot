//! BuWizz 3 application protocol v3.22. Steering feedback from a configured PU port.
use serde::{Deserialize, Serialize};
pub const SERVICE: &str = "500592d1-74fb-4481-88b3-9919b1676e93";
pub const APPLICATION: &str = "50052901-74fb-4481-88b3-9919b1676e93";
pub const BRAKE_ON_TIMEOUT: [u8; 2] = [0x34, 0];
pub const WATCHDOG: [u8; 2] = [0x35, 1];
#[derive(Clone, Copy, Debug, Serialize, Deserialize)]
pub struct Feedback {
    pub steering: i32,
    pub steer_type: u8,
    pub healthy: bool,
    pub volts: f64,
}
pub fn status(data: &[u8], steering_pu_port: u8) -> Option<Feedback> {
    if data.len() < 54 || data[0] != 1 || !(1..=4).contains(&steering_pu_port) {
        return None;
    }
    let offset = 22 + 8 * usize::from(steering_pu_port - 1);
    let steer_type = data[offset];
    Some(Feedback {
        steering: i32::from_le_bytes(data[offset + 4..offset + 8].try_into().ok()?),
        steer_type,
        healthy: data[1] & 1 == 0 && data[1] & 0x18 != 0 && steer_type != 0,
        volts: 9. + 0.05 * data[2] as f64,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn steering_feedback_requires_only_the_configured_pu_port() {
        let mut data = [0; 54];
        data[0] = 1;
        data[1] = 0x18;
        data[38] = 46; // PU3 motor type.
        data[42..46].copy_from_slice(&(-124_i32).to_le_bytes());

        let feedback = status(&data, 3).unwrap();
        assert_eq!(feedback.steering, -124);
        assert_eq!(feedback.steer_type, 46);
        assert!(feedback.healthy);
        assert!(!status(&data, 1).unwrap().healthy);
        assert!(status(&data, 0).is_none());
    }
}
