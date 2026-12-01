# LDraw setup and 72037 RC conversion

Run `scripts/setup-ldraw.sh` from the repository root. It downloads the official complete LDraw library from [LDraw.org](https://library.ldraw.org/library/updates/complete.zip) and extracts it to `build/ldraw/library/ldraw/`. That local copy is ignored by Git so the complete upstream library is not vendored into this project. Use `LDRAW_REFRESH=1 scripts/setup-ldraw.sh` to refresh it.

The requested official part files are:

- `parts/t1116c01.dat` — BuWizz 3.0 Pro hub with four Powered Up and two Power Functions ports.
- `parts/t1190c01.dat` — BuWizz Electric Motor.

Both files are from the official 2025-02 LDraw update and are licensed under CC BY 4.0. See the [hub part page](https://library.ldraw.org/parts/26824) and [motor part page](https://library.ldraw.org/parts/26903). The library contains their referenced subparts. The setup script currently fetches the latest complete library, not a pinned snapshot; LDraw parts remain available as ordinary `.dat` files once downloaded.

## Active V3.1 prototype release

Use the [V3.1 construction and procurement package](../models/72037-rc-v3.1/README.md) for a physical prototype. Generate it with the same Python environment and LDraw library as V3.

```sh
PYTHONPATH=build/rc72037-deps python3 ldraw/rc72037/generate_v31.py --run-tests --require-clean-cad
PYTHONPATH=build/rc72037-deps python3 ldraw/rc72037/generate_v31.py --run-tests --require-clean-cad --archive build/72037-rc-v3.1-release.zip
```

## V3 fixed reduction review

The [V3 package](../models/72037-rc-v3/README.md) contains one 8T/24T configuration, its donor allocation and the requirements for closing CAD and physical validation. From the repository root, use the existing Python environment and official LDraw library.

```sh
PYTHONPATH=build/rc72037-deps python3 ldraw/rc72037/generate_v3.py --run-tests
PYTHONPATH=build/rc72037-deps python3 ldraw/rc72037/generate_v3.py --run-tests --archive build/72037-rc-v3-review.zip
```

## RC conversion

Open the [editable MPD](../models/72037-rc/72037-rc.mpd) with the library path above. The [construction sequence](../models/72037-rc/construction.html) links the standalone subassemblies, orthographic and isometric renders, model BOM, additional-parts BOM, and BrickLink list. The [machine-readable report](../models/72037-rc/validation.json) records the drawing units, part hashes, measured connection features and validation limits. The full figure remains a stock subassembly and its bottom plate is the modeled mounting datum.

The Python assemblies in [rc72037/design.py](rc72037/design.py) define all chassis placements. To rebuild the deliverables, run these commands from the repository root. Renders require an EGL/OpenGL context. The CAD checks and file exports also run with `--no-render`.

```sh
scripts/setup-ldraw.sh
python3 -m pip install --target build/rc72037-deps -r ldraw/rc72037/requirements.txt
PYTHONPATH=build/rc72037-deps python3 -m unittest discover -s ldraw/rc72037 -v
PYTHONPATH=build/rc72037-deps python3 ldraw/rc72037/generate.py
```

[Stock inventory](rc72037/stock-inventory.csv) records the 1,972 regular pieces and LEGO element IDs from pages 324–327 of the English manual. [Stock Mario inventory](rc72037/stock-mario.csv) accounts for the 795 pieces called out on pages 218–320. The figure parts were matched from the instruction thumbnails against the quantity and element lists. Aliases for the rims, pins, hubcaps and other chassis parts follow the catalog IDs. Stock Mario parts are reserved before subtracting reusable chassis items. The wanted-list XML covers BrickLink items and the additional-parts CSV includes the BuWizz items. [LEGO manual](https://www.lego.com/cdn/product-assets/product.bi.core.pdf/6580463.pdf) · [BrickLink 72037 inventory](https://www.bricklink.com/catalogItemInv.asp?S=72037-1) · [Brickset element metadata](https://brickset.com/inventories/72037-1)

The 88013 motor has absolute position sensing and BuWizz describes its Center Steer support and mechanical calibration stops. The official LDraw chassis uses `22169.dat` for its casing and axle interface. The hardware itself includes a cable. [LEGO 88013](https://www.lego.com/en-us/product/technic-large-motor-88013) · [BuWizz user guide](https://buwizz.com/USERGUIDE.pdf)

## Pinned Technic revision

The revised assembly, validation data, construction preview and model-specific BOMs are under [models/72037-rc-v2](../models/72037-rc-v2/REVIEW.md). Use the same Python environment and library as for the accepted prototype.

```sh
PYTHONPATH=build/rc72037-deps python3 ldraw/rc72037/generate_revision.py
PYTHONPATH=build/rc72037-deps python3 ldraw/rc72037/package_revision.py
```

The revision ships with `build_ready=false`. `--require-clean-cad` returns a failing exit status when any reported CAD issue remains.

## Original packaging sketch

Open [`../models/72037-buwizz-layout.mpd`](../models/72037-buwizz-layout.mpd) in an LDraw-compatible editor configured to use `build/ldraw/library/ldraw/`. The file sketches the 72037 wheelbase with its two small front wheel assemblies, two large rear wheel assemblies, a replacement Technic chassis, two BuWizz motors on the rear drive, and a hub above the motors. It does not contain the full 1,972-piece set, Mario figure, display stand, or body shell. The [LEGO instructions page](https://www.lego.com/en-us/service/building-instructions/72037) and [72037 inventory](https://www.bricklink.com/catalogItemInv.asp?S=72037-1) identify the source set and its parts.

This is a packaging sketch, not a verified build. The motor placements and axle extensions are approximate LDraw placements; confirm physical clearance, axle engagement, chassis attachment, steering linkage range, and balance on the actual model. The display stand must be removed for driving. The motor sketch assumes two independently driven rear wheels on the hub's two Power Functions outputs and retains the set's mechanical front steering.

The BuWizz PF motors have no encoders. This layout therefore does not satisfy the current `kart-core` assumptions for encoder odometry or powered encoder steering. It is a manual driving and vision-observation prototype until the control design adds suitable feedback and steering actuation.

### Concept parts and dimensions

| Qty. | Part | Use in the sketch |
| ---: | --- | --- |
| 1 | BuWizz 3.0 Pro hub (`t1116c01.dat`) | Mounted above the rear drive modules; uses the two PF outputs. |
| 2 | BuWizz Motor (`t1190c01.dat`) | One per rear wheel for differential drive. |
| 2 | Technic axle 8 (`3707.dat`) | Approximate motor-to-wheel axle extensions. Confirm actual engagement before building. |
| 6 | Technic beam 15 (`32278.dat`) | Replacement chassis rails and axle crossmembers. Connectors are not modeled. |
| Existing | 2 small and 2 large 72037 wheel assemblies | Retained as the front and rear wheels. |

The sketch uses a 180 mm wheelbase and a 150 mm center-to-center track. These are concept dimensions, not measurements from a built 72037. The body shell, seat attachments, and steering linkage still need to be checked against the assembled set.

### Original sketch validation

The parts were confirmed present in the downloaded official complete library on 2026-11-30. No LDraw renderer, physical fit check, or hardware test was run as part of this setup. There is no hardware validation yet.
