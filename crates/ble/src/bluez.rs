use crate::session::{self, Mode, Writer};
use anyhow::{bail, ensure, Context, Result};
use bluer::{
    gatt::{
        remote::{Characteristic, CharacteristicWriteRequest},
        WriteOp,
    },
    Adapter, AdapterEvent, Address, Device, DiscoveryFilter, DiscoveryTransport, Session, Uuid,
};
use futures_util::{pin_mut, StreamExt};
use kart_core::buwizz::{APPLICATION, SERVICE};
use std::{collections::HashSet, future::Future, time::Duration};
use tokio::time::timeout;

struct Gatt {
    characteristic: Characteristic,
    request: CharacteristicWriteRequest,
}

impl Writer for Gatt {
    async fn write(&mut self, data: &[u8]) -> Result<()> {
        self.characteristic.write_ext(data, &self.request).await?;
        Ok(())
    }
}

async fn discover(adapter: &Adapter, target: Option<Address>) -> Result<Option<Device>> {
    let service = SERVICE.parse::<Uuid>()?;
    adapter
        .set_discovery_filter(DiscoveryFilter {
            transport: DiscoveryTransport::Le,
            uuids: HashSet::from([service]),
            ..Default::default()
        })
        .await?;
    let events = adapter.discover_devices_with_changes().await?;
    pin_mut!(events);
    let mut seen = HashSet::new();
    let scan = async {
        while let Some(event) = events.next().await {
            let AdapterEvent::DeviceAdded(addr) = event else {
                continue;
            };
            if target.is_some_and(|t| t != addr) || seen.contains(&addr) {
                continue;
            }
            // BlueZ also returns cached devices and merges filters across clients.
            let device = adapter.device(addr)?;
            let Ok(Some(rssi)) = device.rssi().await else {
                continue;
            };
            if !device
                .uuids()
                .await
                .ok()
                .flatten()
                .is_some_and(|ids| ids.contains(&service))
            {
                continue;
            }
            if target.is_some() {
                return Ok(Some(device));
            }
            seen.insert(addr);
            println!("{addr}  {rssi} dBm");
        }
        bail!("Bluetooth discovery ended unexpectedly")
    };
    match timeout(Duration::from_secs(8), scan).await {
        Ok(result) => result,
        Err(_) if target.is_some() => bail!("Selected BuWizz was not found on {}", adapter.name()),
        Err(_) => {
            if seen.is_empty() {
                eprintln!("No advertising BuWizz 3 found on {}", adapter.name());
            }
            Ok(None)
        }
    }
}

async fn application(device: &Device, mode: &Mode) -> Result<Gatt> {
    let service_id = SERVICE.parse::<Uuid>()?;
    let application_id = APPLICATION.parse::<Uuid>()?;
    device.connect().await.context("Connecting to BuWizz")?;
    for service in device.services().await? {
        if service.uuid().await? != service_id {
            continue;
        }
        for characteristic in service.characteristics().await? {
            if characteristic.uuid().await? != application_id {
                continue;
            }
            let flags = characteristic.flags().await?;
            ensure!(flags.notify, "BuWizz application notifications unavailable");
            let op_type = if flags.write {
                WriteOp::Request
            } else {
                ensure!(
                    matches!(mode, Mode::Monitor) || flags.write_without_response,
                    "BuWizz writes unavailable"
                );
                WriteOp::Command
            };
            return Ok(Gatt {
                characteristic,
                request: CharacteristicWriteRequest {
                    op_type,
                    ..Default::default()
                },
            });
        }
    }
    bail!("BuWizz application characteristic missing")
}

pub async fn run(target: Option<(Address, Mode)>, cancel: impl Future<Output = ()>) -> Result<()> {
    let bus = Session::new().await.context(
        "Cannot reach BlueZ on the system D-Bus. Run on the Linux host or use monitor mock",
    )?;
    let adapter = bus
        .default_adapter()
        .await
        .context("No default BlueZ adapter")?;
    ensure!(
        adapter.is_powered().await?,
        "Turn on Bluetooth in KDE for {}",
        adapter.name()
    );
    tokio::pin!(cancel);
    let device = tokio::select! {
        biased;
        _ = &mut cancel => return Ok(()),
        result = discover(&adapter, target.as_ref().map(|(addr,_)| *addr)) => result?,
    };
    let (Some(device), Some((_, mode))) = (device, target) else {
        return Ok(());
    };
    ensure!(
        !device.is_connected().await?,
        "Device already connected. Close other controllers first"
    );
    let result = connected_session(&device, mode, cancel).await;
    let disconnect = timeout(Duration::from_secs(2), device.disconnect())
        .await
        .context("Disconnect timed out")
        .and_then(|r| r.context("Could not disconnect from BuWizz"));
    crate::after_cleanup(result, disconnect)
}

async fn connected_session(
    device: &Device,
    mode: Mode,
    cancel: impl Future<Output = ()>,
) -> Result<()> {
    let setup = async {
        let writer = application(device, &mode).await?;
        let reports = writer.characteristic.notify().await?;
        Ok::<_, anyhow::Error>((writer, reports))
    };
    tokio::pin!(cancel);
    let (mut writer, reports) = tokio::select! {
        biased;
        _ = &mut cancel => return Ok(()),
        result = timeout(Duration::from_secs(15), setup) => result.context("GATT setup timed out")??,
    };
    session::run(&mut writer, reports, mode, cancel).await
}
