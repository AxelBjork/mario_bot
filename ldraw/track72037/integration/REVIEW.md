# LEGO 72037 V4 Track Edition

This is the integrated 224 mm preliminary design review. The V3.1 economical
prototype remains separate and unchanged. Start with the
[illustrated assembly guide](72037-v4-assembly.pdf) and
[engineering review](engineering-review.md).

- [Editable integrated model](72037-v4-track.mpd), [mechanical and body subassemblies](subassemblies/) and [steering bench assembly](steering-module/front-axle.mpd).
- [Front three-quarter render](renders/exterior-front.png), [rear three-quarter render](renders/exterior-rear.png), [front](renders/front.png), [side](renders/side.png), [top](renders/top.png) and [exploded modules](renders/exploded.png).
- [Validation](validation.json), [steering maps](steering-transfer.json), [steering plots](steering-transfer.png), [mass estimates](mass-properties.json), [simulation inputs](physics-config.json) and [comparative driving results](driving-comparison.json).
- [Full BOM](model-bom.csv), [additional parts](additional-parts.csv), [V3.1 upgrade](v31-upgrade-parts.csv), [BrickLink wanted list](bricklink-wanted.xml), [electronics](electronics.csv) and [allocation ledger](inventory-ledger.json).
- [Commissioning checklist](commissioning.md) and [physical measurement template](commissioning-record.template.json).

The digital gate remains open for exact original Mario geometry. The model
contains instruction-derived lower-body parts and conservative clearance
zones for missing shell and hands. All 795 original parts remain allocated.
Lift the figure, seat plates and exhaust platforms for USB-C and power-button
access. Test service clearance around the actual plug with the dry-fit chassis.

The mechanical procurement exports reconcile against the current CAD. Mould
and colour availability review, exact figure integration, lead strain relief,
assembly and driving observations remain open. The CAD reports contain no
physical measurements and leave `build_ready` false. Order mechanical parts as
provisional prototype stock if these open points are acceptable.

## Reproduce

From the repository or review archive root, use Python 3.11 or later, the
locked dependencies, Mesa EGL and the Rust toolchain pinned by the repository.
The archive includes the LDraw subset used by this model. A full local LDraw
library can be supplied with `--library`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r ldraw/track72037/requirements.txt
.venv/bin/python ldraw/track72037/integration/generate_integrated.py --zip build/72037-v4-track-review.zip
.venv/bin/python -m unittest discover -s ldraw/track72037/integration
cargo test --locked -p kart-sim
cargo run --locked -q -p kart-sim -- track-study ldraw/baselines/v4-c/physics-config.json build/v4-driving.json
```

With a full library, also run the existing baseline and axle suites with
`python -m unittest discover -s ldraw/rc72037` and
`python -m unittest discover -s ldraw/track72037`.

## Sources

The [official LEGO build instructions](https://www.lego.com/en-us/service/building-instructions/72037)
provide the complete figure and donor assemblies. The [BuWizz user guide](https://buwizz.com/USERGUIDE.pdf)
documents Center Steer, its commissioning sequence and the position-input
Power Curve controls. Confirm the actual app and firmware behavior on the
prototype before powering the steering to the extended range.
