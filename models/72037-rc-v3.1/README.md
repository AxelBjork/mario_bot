# LEGO 72037 RC V3.1 prototype release

Start with the [illustrated assembly PDF](72037-v3.1-assembly.pdf) or [assembly HTML](construction.html). The [editable 3:1 MPD](72037-rc.mpd), [subassemblies](subassemblies/), [orthographic and exploded views](renders/) and [bench fixtures](fixtures/) cover the accepted V3 hardware. The only model change replaces the four upper seat-column bricks with donor Technic bricks. Direct-crank 88013 steering, its mechanical stops, both 3:1 gearboxes, the original wheels and the hubcaps carry forward.

## What to buy

- One regular LEGO 72037 donor set. The [allocation ledger](inventory-ledger.json) reserves all 795 Mario pieces and spells out each vehicle allocation. The [full BOM](model-bom.csv), [donor use](donor-reuse.csv) and [unused stock](unused-donor.csv) use the same ledger.
- Upload the [mechanical BrickLink wanted list](bricklink-wanted.xml). See the [mandatory BOM and catalogue identities](additional-parts.csv), [procurement summary](procurement-report.md) and [optional spares](optional-spares.csv).
- Buy the [electronics](electronics.csv) separately. One BuWizz 3.0 Pro, two BuWizz motors and one complete position-sensing LEGO 88013 with its Powered Up lead. The bundle is an alternative way to buy the three BuWizz items. Have a compatible USB-C charging lead on hand. [BuWizz controller and motor bundle](https://buwizz.com/shop/buwizz-3-0-2-x-buwizz-motor-2/) · [LEGO 88013](https://www.lego.com/en-us/product/technic-large-motor-88013)

## Release status

Suitable for physical prototype construction within the scope in [validation.json](validation.json). Procurement is reconciled. The partial figure CAD, estimated lead routes and chassis geometry support the dry-fit, with physical fit, load, calibration, retention, disconnect response and driving still awaiting evidence. The two independent output sockets match the orientation identified in the published measurements. Verify both motors on the bench before closing their cages.

Read the [commissioning sequence](commissioning.md) and copy the [blank physical evidence record](commissioning-record.template.json) before starting on supports. [Donor bodywork trials](bodywork.md) follow successful bare-chassis and Mario testing. See the [engineering decisions](engineering-decisions.md) and [change log](CHANGELOG.md) for what changed.

## Regenerate

Run from the repository root or the top-level directory of the extracted release archive. The archive includes the LDraw subset needed by the generator and automated tests. In a repository clone run `scripts/setup-ldraw.sh` first. Rendering uses a headless EGL OpenGL context. The assembly PDF uses DejaVu Sans.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r ldraw/rc72037/requirements-lock.txt
python ldraw/rc72037/generate_v31.py --run-tests --require-clean-cad
python ldraw/rc72037/generate_v31.py --run-tests --require-clean-cad --archive build/72037-rc-v3.1-release.zip
```

For validation and procurement without rendering, add `--no-render` and omit `--archive`. The generator always records `build_ready=false`. Collect physical measurements in an independent record under `runs/`.
