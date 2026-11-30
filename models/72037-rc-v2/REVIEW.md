# LEGO 72037 RC Technic revision

This is an engineering review package. Both variants have `build_ready=false`. The hardware and driving tests remain open.

Open [construction.html](construction.html) for assembly order. Choose [8:24](8-24/72037-rc.mpd) for a 3.00:1 reduction or [12:20](12-20/72037-rc.mpd) for 1.67:1. Each ratio folder has its own MPD, individual LDraw subassemblies, four orthographic and three-quarter views, motion and exploded views, validation JSON and procurement lists. The two wanted lists describe complete alternative builds. Compare the BOMs if you already have one ratio. See [CHANGELOG.md](CHANGELOG.md) for the revision rationale.

The rigid chassis measures 10.4 mm of nominal static clearance. Both gearboxes have 24 mm bearing spans and 16 mm tyre-centre overhang. The front and rear cap adapters engage 18 LDU of the axle. Both matched rear gear pairs cleared the tooth and complete assembly rotation sweeps.

The linkage reaches ±25.15° equivalent steering and a predicted 511 mm turn radius. The rack and steering pinion intersect at the nominal mount. A 0.25 LDU (0.10 mm) upward clearance sensitivity eliminates the sampled intersection, with the official mount left in the model. Figure-foot envelopes also overlap the electronics. USB-C and the power button have clear modeled approaches after removing the seat top and Mario. Verify the steering teeth, figure fit, cable routing and loaded performance before closing these findings.

The validation JSON includes the actual connection paths, angle samples, interference pairs, cable envelopes and insertion tests. It also records estimated mass and static load distribution. A part found to fit in CAD still needs physical testing before driving. Static results use rigid parts, an unloaded tyre profile and a level surface.

The LEGO donor keeps both front and rear tyres, rims, printed hubcaps and Mario. The stock Mario base plate is in the editable assembly. The rest of the assembled figure is represented by padded geometry in the validation data. Keep the factory figure intact and use the stock seating pose. Printed caps are represented by plain mold geometry.

## Reproduce

Run these commands from the ZIP root. On Linux, rendering uses headless EGL and needs a working OpenGL 3.3 driver. Set `LIBGL_ALWAYS_SOFTWARE=1` if the machine uses Mesa software rendering. Geometry processing and tests work without EGL.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r ldraw/rc72037/requirements-lock.txt
python -m unittest discover -s ldraw/rc72037
python ldraw/rc72037/generate_revision.py
python ldraw/rc72037/generate_revision.py --no-render
python ldraw/rc72037/package_revision.py
```

Add `--require-clean-cad --no-render` to make unresolved CAD findings return a nonzero status. Use `--ratio 8-24` or `--ratio 12-20` to regenerate only one choice. The bundled LDraw subset includes dependencies for both source designs and tests. Point LDraw editors at `build/ldraw/library/ldraw` or enable their official library. See the [official LDraw library](https://library.ldraw.org/updates?latest) for licenses, authors and downloadable releases.

## References

- [Official LEGO 72037 instructions](https://www.lego.com/en-us/service/building-instructions/72037) cover stock steering, wheel assembly and hubcap attachment at steps 387–389, and the Mario figure at steps 419–700.
- [BuWizz guide](https://buwizz.com/USERGUIDE.pdf) and [BuWizz 3.0 Pro](https://buwizz.com/shop/buwizz-3-0-pro/) cover the port types, charging and position calibration.
- [BrickLink 69778](https://www.bricklink.com/v2/catalog/catalogitem.page?P=69778), [69779](https://www.bricklink.com/v2/catalog/catalogitem.page?P=69779) and [87761](https://www.bricklink.com/v2/catalog/catalogitem.page?P=87761) identify the alternate gears and the short steering rack.
