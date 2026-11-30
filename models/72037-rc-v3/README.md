# LEGO 72037 RC V3

Open the [printable assembly guide](72037-v3-assembly.pdf), [illustrated HTML construction](construction.html), [editable 3:1 model](72037-rc.mpd), [engineering decisions](engineering-decisions.md) and [commissioning](commissioning.md). The [validation JSON](validation.json) is authoritative for numerical results and open findings. The [procurement comparison](procurement-report.md) explains the V2 comparison and records mechanical and electronics counts separately. The [change log](CHANGELOG.md) covers the conversion changes.

The active model supports only 8T/24T on the rear drives. It has a pinned chassis, a direct steering linkage, the stock wheels and cap interfaces, and a removable donor nose. Mario is retained in full physically and in the inventory ledger. Visible lower-body CAD is a partial context reconstruction. **Build ready, CAD acceptance and procurement finalization remain open.**

## Regeneration

Use the bundled official LDraw subset or the full official LDraw library with `--library`. Rendering uses a headless EGL OpenGL context.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r ldraw/rc72037/requirements-lock.txt
python ldraw/rc72037/generate_v3.py --run-tests
python ldraw/rc72037/generate_v3.py --no-render --require-clean-cad
python ldraw/rc72037/generate_v3.py --run-tests --archive build/72037-rc-v3-review.zip
```

The strict flag returns nonzero for any open mandatory digital acceptance condition. The historical diagnostic rack fixture remains available separately with its own BOM. No fixture parts are required by the vehicle procurement export.
