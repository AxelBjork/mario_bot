# V4 Track Edition steering and packaging review

The direct-link front axle is the first V4 bench coupon. Start with the [illustrated assembly PDF](front-axle-assembly.pdf), [editable MPD](front-axle.mpd), [steering curves](steering-curves.png), and [engineering decisions](engineering-decisions.md). The [preliminary BOM](front-axle-bom.csv) covers the coupon. The [validation JSON](validation.json) records digital checks, rack and bellcrank screens, and the vehicle packaging cases.

The [224 mm layout with a lower, rearward seat](renders/layout-224-lower-seat.png) is the lead packaging case. The case previews cover the carried-over 3:1 rear drivetrain, the V4 front axle, controller orientations, partial seated Mario and the short donor nose. Full chassis mounts, the exact Mario lower shell, cable paths and the original exterior are open. Use the preliminary BOM for the standalone axle. The V3.1 build and ordering package remains a separate baseline.

## Run a bench review

Copy [commissioning.template.json](commissioning.template.json) to a record under `runs/`. Fill it with observed values and evidence paths. Support the front axle so the tyres can clear the bench. Leave the servo unpowered at first. Clock both wheels straight and measure toe. Move the arms by hand to both stops and check for binding and movement in the tower and double supports. Check cap and spindle retention. Spin both wheels with the steering at neutral and near both stops.

Mark the actual straight-ahead shaft position before enabling Center Steer. Its default calibration may center between the unequal stops. The manual documents an offsettable Power Curve for servo steering. Recalibrate with the lowest PWM that reaches both stops reliably. Then set the centre curve point by measuring the actual wheel neutral. Set left and right curve endpoints independently from the measured wheel angles. Initially command only about ±15° equivalent steering. Confirm the steering returns to centre from both sides. Record the trim, endpoints, play, peak current and case temperature. Confirm the angles repeat before reducing stop reserve. [BuWizz User Guide, pp. 28–33 and 48–51](https://buwizz.com/USERGUIDE.pdf)

## Repeat the digital checks

From the repository root, install the official LDraw library with `scripts/setup-ldraw.sh`. The review ZIP includes the LDraw subset needed by the generator. Rendering requires headless EGL OpenGL and the DejaVu Sans font.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r ldraw/track72037/requirements.txt
python ldraw/track72037/generate_v4.py --run-tests --require-clean-axle
python ldraw/track72037/generate_v4.py --run-tests --require-clean-axle --archive build/72037-rc-v4-review.zip
```

Add `--no-render` and omit the archive to run the geometry and packaging screens without EGL.
