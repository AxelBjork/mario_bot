# LEGO 72037 models

- [Integrated kart](kart/review.md) is the active bodywork and steering design. The rack mesh and shaft supports still block steering acceptance. Physical build status remains open.
- [Bench prototype](prototype/README.md) is the simpler donor-first chassis, with optional bodywork and a reconciled purchase list.

Use Git commits for model revisions. The two directories identify distinct
assemblies and are stable as their designs change. Update the CAD and its
parametric source together. [Rebuild the models and review files](../ldraw/README.md)

## Historical files

Inspect an old package in a separate worktree. The older assembly PDF can be
regenerated from the original source and inputs at `c4c2d64`. The earlier
integrated concept is at `780e54d`. Both commits document the original working
names for their model folders and tools.

```sh
git worktree add --detach ../mario-bot-archive c4c2d64
```
