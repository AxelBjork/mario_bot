//! A packet fixture and a recording writer. No D-Bus or physical motion.
use crate::session::{self, Mode, Writer};
use anyhow::Result;
use futures_util::{stream, Stream};
use kart_core::buwizz;
use std::{future::Future, time::Duration};

#[derive(Default)]
pub struct Mock(pub Vec<Vec<u8>>);

impl Writer for Mock {
    async fn write(&mut self, data: &[u8]) -> Result<()> {
        self.0.push(data.to_vec());
        Ok(())
    }
}

pub fn fixture() -> Vec<u8> {
    let mut data = vec![0; 54];
    data[..3].copy_from_slice(&[1, 0x18, 60]);
    data[9] = 24;
    data[38] = buwizz::TECHNIC_LARGE;
    data
}

pub async fn run(mode: Mode, cancel: impl Future<Output = ()>) -> Result<()> {
    println!("Mock BuWizz, synthetic 20 Hz reports, no hardware");
    let reports = mock_reports();
    let mut mock = Mock::default();
    let result = session::run(&mut mock, reports, mode, cancel).await;
    for packet in mock.0 {
        println!("TX {packet:02x?}");
    }
    result
}

pub fn mock_reports() -> impl Stream<Item = Vec<u8>> {
    stream::unfold((), |_| async {
        tokio::time::sleep(Duration::from_millis(50)).await;
        Some((fixture(), ()))
    })
}
