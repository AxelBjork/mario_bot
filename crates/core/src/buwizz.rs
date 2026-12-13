//! BuWizz 3 application protocol v3.22. All port arguments are one-based.
use serde::{Deserialize, Serialize};

pub const SERVICE: &str = "500592d1-74fb-4481-88b3-9919b1676e93";
pub const APPLICATION: &str = "50052901-74fb-4481-88b3-9919b1676e93";
pub const BRAKE_ON_TIMEOUT: [u8; 2] = [0x34, 0];
pub const WATCHDOG: [u8; 2] = [0x35, 1];
pub const TECHNIC_LARGE: u8 = 46; // LEGO 88013
pub const SIMPLE_PWM: [u8; 5] = [0x50, 0x10, 0x10, 0x10, 0x10];
/// Zero duty with active braking on all six outputs in PWM mode.
pub const BRAKE: [u8; 9] = [0x30, 0, 0, 0, 0, 0, 0, BRAKE_ALL, 0];
const BRAKE_ALL: u8 = 0x3f;
const BYPASS_PF_LUT: u8 = 0x30;
pub const STATUS_ID: u8 = 0x01;
const HUB_ERROR: u8 = 0x01;
const BATTERY_LEVEL: u8 = 0x18;

fn pu_index(port: u8) -> Option<usize> {
    (1..=4).contains(&port).then(|| usize::from(port - 1))
}

pub fn position_mode(port: u8) -> Option<[u8; 5]> {
    let mut packet = SIMPLE_PWM;
    packet[1 + pu_index(port)?] = 0x15;
    Some(packet)
}

/// 0x31 combines signed PU references and two raw signed PF duties.
/// A zero reference in servo mode actively seeks encoder zero. Use PWM for stopping.
pub fn motor_data(port: u8, position: i32, pf5: i8, pf6: i8) -> Option<[u8; 21]> {
    if pf5 == i8::MIN || pf6 == i8::MIN {
        return None;
    }
    let mut packet = [0; 21];
    packet[0] = 0x31;
    let offset = 1 + 4 * pu_index(port)?;
    packet[offset..offset + 4].copy_from_slice(&position.to_le_bytes());
    packet[17..].copy_from_slice(&[pf5 as u8, pf6 as u8, BRAKE_ALL, BYPASS_PF_LUT]);
    Some(packet)
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize)]
pub struct Feedback {
    pub steering: i32,
    pub steer_type: u8,
    pub healthy: bool,
    pub volts: f64,
}

/// Live telemetry. Keep the smaller Feedback wire format for saved sessions.
#[derive(Clone, Copy, Debug)]
pub struct Status {
    pub feedback: Feedback,
    pub flags: u8,
    pub temperature_c: u8,
    pub currents_a: [f32; 6],
}

impl Status {
    /// The base status is 54 bytes. Optional PID data follows it.
    /// Interpret the encoder counter as two's complement around zero pending
    /// direction and wrap checks on the actual firmware.
    pub fn decode(data: &[u8], steering_pu_port: u8) -> Option<Self> {
        let base = data.first_chunk::<54>()?;
        if base[0] != STATUS_ID {
            return None;
        }
        let offset = 22 + 8 * pu_index(steering_pu_port)?;
        let steer_type = base[offset];
        let flags = base[1];
        Some(Self {
            feedback: Feedback {
                steering: i32::from_le_bytes(base[offset + 4..offset + 8].try_into().ok()?),
                steer_type,
                healthy: flags & HUB_ERROR == 0
                    && flags & BATTERY_LEVEL != 0
                    && steer_type == TECHNIC_LARGE,
                volts: 9.0 + 0.05 * f64::from(base[2]),
            },
            flags,
            temperature_c: base[9],
            currents_a: std::array::from_fn(|i| f32::from(base[3 + i]) * 0.015),
        })
    }
}

/// Extract the steering feedback used by replay and control.
pub fn status(data: &[u8], steering_pu_port: u8) -> Option<Feedback> {
    Some(Status::decode(data, steering_pu_port)?.feedback)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn extended_command_and_mode_use_the_same_port() {
        assert_eq!(position_mode(3), Some([0x50, 0x10, 0x10, 0x15, 0x10]));
        assert_eq!(
            motor_data(3, -15, 25, -25).unwrap(),
            [
                0x31, 0, 0, 0, 0, 0, 0, 0, 0, 0xf1, 0xff, 0xff, 0xff, 0, 0, 0, 0, 25, 231, 0x3f,
                0x30
            ]
        );
        for port in [0, 5, 255] {
            assert!(position_mode(port).is_none());
            assert!(motor_data(port, 0, 0, 0).is_none());
        }
        assert!(motor_data(1, 0, -128, 0).is_none());
        assert!(motor_data(4, 0, 0, -128).is_none());
    }

    #[test]
    fn telemetry_decodes_base_and_extended_packets_in_port_order() {
        let mut bytes = [0; 68];
        bytes[..10].copy_from_slice(&[1, 0x18, 60, 0, 1, 10, 50, 100, 255, 27]);
        bytes[54..].fill(0xff);
        for len in [54, 68] {
            let report = Status::decode(&bytes[..len], 3).unwrap();
            assert_eq!(report.flags, 0x18);
            assert_eq!(report.temperature_c, 27);
            for (amps, expected) in report
                .currents_a
                .into_iter()
                .zip([0., 0.015, 0.15, 0.75, 1.5, 3.825])
            {
                assert!((amps - expected).abs() < 1e-6);
            }
        }
    }

    #[test]
    fn status_checks_length_type_voltage_and_hub_faults() {
        let mut data = [0; 68];
        data[..3].copy_from_slice(&[1, 0x18, 60]);
        for port in 1u8..=4 {
            let offset = 22 + 8 * usize::from(port - 1);
            data[offset] = TECHNIC_LARGE;
            data[offset + 4] = port;
            let f = status(&data, port).unwrap();
            assert_eq!(f.volts, 12.);
            assert!(f.healthy);
            assert_eq!(f.steering, i32::from(port));
        }
        for len in 0..54 {
            assert!(status(&data[..len], 3).is_none());
        }
        for flags in [0, 1, 0x19] {
            data[1] = flags;
            assert!(!status(&data, 3).unwrap().healthy);
        }
        data[1] = 0x18;
        data[38] = 255;
        assert!(!status(&data, 3).unwrap().healthy);
        data[0] = 2;
        assert!(status(&data, 3).is_none());
    }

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
