# Rebuild the assembly booklet

The focused booklet generator renders the saved product CAD assembly and uses
its placement inventory, cable route, and seat registration inputs. It does
not rerun the vehicle simulations or rebuild the CAD model.

For the archived V4 Product model, use a worktree at `72037-pre-v5`. The
current generator also accepts a model rebuilt under `build/72037-rc-v4-product/`.
From the repository root, install the pinned Python dependencies and run:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r ldraw/rc72037/requirements-lock.txt
.venv/bin/python ldraw/track72037/product/generate_booklet.py
```

The default LDraw library is `build/ldraw/library/ldraw`. Pass `--library`
when it is installed elsewhere. The PDF and `construction-steps.json` are
written beside the input files by default. Use `--output` to set another destination.
