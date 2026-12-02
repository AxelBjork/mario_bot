# LEGO 72037 CAD tools

`cad/model.py` builds the [integrated kart](../models/kart/review.md).
`cad/prototype.py` builds the [bench prototype](../models/prototype/README.md).
The two assemblies share LDraw parsing, mounting geometry, part reference data
and rendering. Use Git history for earlier CAD implementations.

## Setup

From the repository root, install the upstream LDraw parts and Python dependencies.
Renders use Mesa EGL. The bench PDF uses DejaVu Sans. Dynamics uses the Rust
simulator and repository toolchain.

```sh
scripts/setup-ldraw.sh
python3 -m venv .venv
.venv/bin/python -m pip install -r ldraw/requirements.txt
```

The local LDraw library is `build/ldraw/library/ldraw`. This includes the
BuWizz hub and motors from the official library. The committed model-specific
meshes and donor inventory are under `cad/parts` and `cad/data`.

## Regenerate outputs

```sh
.venv/bin/python -m ldraw.cad.generate --models-3d --archive build/kart-review.zip
.venv/bin/python -m ldraw.cad.generate_prototype --run-tests --require-clean-cad --archive build/prototype-review.zip
.venv/bin/python -m unittest discover -s ldraw/cad -v
```

The integrated command writes the editable MPDs, mesh validation, donor ledger,
steering fixture, orthographic renders, simulated runs and optional GLBs to
`build/kart/`. The bench command writes the model, parts list, assembly PDF and
commissioning reference to `build/prototype/`. The ZIPs include the generated
CAD and the LDraw subset needed to open it. Review files are separate from
physical commissioning records. Use `--output` to set another destination.

`build/` is disposable. `scripts/build-web.sh` rebuilds the browser assets and
OpenCV WASM dependencies there. The previously published CAD review and its
companion 3D download may be kept locally without committing the archives.

## Historic assembly PDF

The detailed guide for the earlier styled design remains available in Git.
Check out `c4c2d64` in a separate worktree and follow [the guide at that commit](https://github.com/AxelBjork/mario_bot/blob/c4c2d646a66107c7f5ffa4d00b524b3cd13ca3b5/ldraw/track72037/product/INSTRUCTIONS.md).
