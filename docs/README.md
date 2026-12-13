# Documentation

This directory contains project-wide development and planning guides. The root
README remains the project overview, and the design draft remains the reference
for architecture, open decisions, and experiment plans.

## Project guides

- [Moving camera, live video and recording analysis](VIDEO.md)
- [Phone setup, mock control and hardware commissioning](PHONE.md)
- [Linux BuWizz bench tool](BUWIZZ.md)
- [Project overview and quick start](../README.md)
- [Design and experiments](../DESIGN.md)
- [Technology stack and development environment](TECH_STACK.md)
- [Project review and work packages](WORK_PACKAGES.md)

## Ordered parts inventory

- [Machine-readable inventory](ordered-parts.xml) records 570 parts across 76 lots. Each item lists a BrickLink part ID, color ID, condition (`N` for new or `U` for used), and ordered quantity (`QTY`).
- [Illustrated inventory](ordered-parts.pdf) shows the same lots with part images and receipt checkboxes.

These are the project references for ordered LEGO parts. The quantities come
from the 5 December 2026 order and can be checked against the delivery. Keep
both references in sync when the project adds parts to this stock. The
[design inventory rules](../DESIGN.md#parts-inventory) cover the donor and
electronics.

## Guides near their code or artifacts

These documents stay beside the code or model packages they describe:

- [CAD tools and build workflow](../ldraw/README.md)
- [Model index](../models/README.md)
- [Bench prototype](../models/prototype/README.md)
- [Prototype commissioning](../models/prototype/commissioning.md)
- [Prototype engineering decisions](../models/prototype/engineering-decisions.md)

The model package READMEs link to their detailed reviews, audits, construction
guides, and commissioning materials.
