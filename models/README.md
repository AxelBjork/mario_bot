# LEGO 72037 models

- [V3.1 prototype](72037-rc-v3.1/README.md) is the simpler chassis for bench assembly. Its bodywork is optional.
- [V5 Milestone 2](72037-rc-v5-m2/milestone-2-review.md) is the active integrated design. Its steering still has CAD blockers and `build_ready=false`.

Update the active V5 model and its parametric source in the same commit.
Use Git commits or tags for review snapshots. Renders, PDFs and raw simulation
traces are local build outputs. [Generator setup](../ldraw/README.md)

## Historical reviews

| Git tag | Files at that revision |
| --- | --- |
| `72037-pre-v5` (`c4c2d64`) | Initial layout, V2, V3, V4 axle, V4 Milestone C and V4 Product, including construction PDF source |
| `72037-v5-m1` (`780e54d`) | V5 Milestone 1 CAD, review and its recorded source snapshot |

Use a separate worktree to inspect an earlier model or regenerate its artifacts.
The commit IDs also work when the corresponding tags are unavailable locally.

```sh
git worktree add --detach ../mario_bot-v4-review 72037-pre-v5
git worktree add --detach ../mario_bot-v5-m1-review 72037-v5-m1
```
