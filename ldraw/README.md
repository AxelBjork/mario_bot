# LDraw setup and 72037 RC conversion

Run `scripts/setup-ldraw.sh` from the repository root. It downloads the official complete LDraw library from [LDraw.org](https://library.ldraw.org/library/updates/complete.zip) and extracts it to `build/ldraw/library/ldraw/`. That local copy is ignored by Git so the complete upstream library is not vendored into this project. Use `LDRAW_REFRESH=1 scripts/setup-ldraw.sh` to refresh it.

The requested official part files are:

- `parts/t1116c01.dat` — BuWizz 3.0 Pro hub with four Powered Up and two Power Functions ports.
- `parts/t1190c01.dat` — BuWizz Electric Motor.

Both files are from the official 2025-02 LDraw update and are licensed under CC BY 4.0. See the [hub part page](https://library.ldraw.org/parts/26824) and [motor part page](https://library.ldraw.org/parts/26903). The library contains their referenced subparts. The setup script currently fetches the latest complete library, not a pinned snapshot; LDraw parts remain available as ordinary `.dat` files once downloaded.

## Current models

Use the [model index](../models/README.md) for the V3.1 bench chassis,
the active V5 design and the Git references for earlier reviews.

Install the pinned Python dependencies from the repository root. Rendering
requires Mesa EGL. V5 dynamics also runs the Rust simulator.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r ldraw/track72037/requirements.txt
PYTHONPATH=ldraw/rc72037:ldraw/track72037:ldraw/track72037/integration:ldraw/track72037/product .venv/bin/python ldraw/v5/generate_m2.py
.venv/bin/python -m unittest discover -s ldraw/v5 -v
```

### V3.1 bench prototype

The [V3.1 package](../models/72037-rc-v3.1/README.md) includes the chassis,
assembly order and procurement list. Run the generator to rebuild the PDF
and review ZIP locally.

```sh
.venv/bin/python ldraw/rc72037/generate_v31.py --run-tests --require-clean-cad --archive build/72037-rc-v3.1-release.zip
```

Earlier CAD and construction sources are available in the tagged worktrees.
Comparison inputs still used in the active code live under
[`ldraw/baselines`](baselines/README.md).
