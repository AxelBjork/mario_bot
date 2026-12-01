# LEGO 72037 RC V4 product integration

[Engineering review](engineering-review.md) · [Construction booklet](72037-v4-product-assembly.pdf) · [Step-to-CAD placement map](construction-steps.json) · [Actual CAD comparisons](renders/comparison.png)

The booklet breaks the vehicle build into 65 numbered, illustrated steps, one
assembly action per page. Its step map records the exact CAD placements added
at each step. The Mario figure remains in the official LEGO instructions.

## Models

- [Editable V4 vehicle candidate](72037-v4-product.mpd) and [mechanical, figure and exterior subassemblies](subassemblies/).
- [Original 72037 reference assembly](stock/72037-stock.mpd) and [795-piece original Mario](stock/mario/mario-795.mpd).
- [Stock hood alternative](alternative-donor-hood/72037-donor-hood.mpd) and [steering alternatives](steering/).

## Engineering

- [Mechanical and clearance results](validation.json), [steering trial](steering-study.json), [transfer](steering-transfer.json) and [exterior comparison](exterior-decisions.json).
- [Mass estimates](mass-properties.json), [CAD footprint](footprint.json), [tight-track model](physics-config.json) and [driving comparison](driving-comparison.json).
- [Commissioning](commissioning.md) and [physical measurement template](commissioning-record.template.json).

The stock and V4 figure models contain all 795 required donor components.
Imported internal placements, closed cap registration and several stock
prints require further reference audit. This is a preliminary design review.
CAD and procurement remain provisional. Physical acceptance leaves
`build_ready=false` pending actual assembly and driving.

## Procurement

[Exact stock-model inventory](stock/stock-inventory.csv) · [Vehicle placements](vehicle-inventory.csv) ·
[Donor ledger](allocation-ledger.json) · [Additional parts](additional-parts.csv) ·
[V3.1 delta](upgrade-from-v31.csv) · [Milestone C delta](upgrade-from-v4-c.csv) ·
[BrickLink list](bricklink-wanted.xml) · [Electronics](electronics.csv) · [Optional spares](optional-spares.csv)

## Reproduction

Run from the root of the repo or the extracted archive. Use the existing
LDraw library or the archive subset. The renderer uses Mesa EGL.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r ldraw/track72037/requirements.txt
.venv/bin/python ldraw/track72037/product/generate_product.py --zip build/72037-v4-product-review.zip
.venv/bin/python -m unittest discover -s ldraw/track72037/product
cargo test --locked -p kart-sim
```

With a full LDraw installation, append `--with-tests` to run the legacy
mechanical suites alongside the product and Rust regression tests.
