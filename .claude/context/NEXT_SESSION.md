# Next session

Where the work stands on 2026-12-12 and what comes next. The plan is
`docs/development/PLAN.md` (one file: open phases, backlog, a Done table);
read it first. The rules are in `.claude/rules/`; the code map is
`.claude/context/code-map.md`.

## State of the repository

- `main` is `a400850` (Merge true-vorticity), in sync with `origin/main`.
  Phases 66 to 72 are merged and pushed in this stretch.
- Tests: `python3 -m pytest tests -q`, 1795 passing in about 3.5 minutes with
  the web tests left out. The 12 `test_web_*` files need `click`, which is not
  installed in the working environment: `--ignore-glob='tests/test_web_*'`.
  Test helpers are imported without a package prefix
  (`from plt_files import ...`).
- `/tmp` fills up (old `/tmp/pytest-of-<user>` folders reached 7.6 GB) and a
  full disk makes dozens of tests fail at random. Run the suite from a short
  folder: `D=$(mktemp -d /var/tmp/ffXXXX); TMPDIR=$D python3 -m pytest tests -q
  -p no:cacheprovider --basetemp=$D/p --ignore-glob='tests/test_web_*'`, then
  remove `$D`. A long `--basetemp` wraps lines and makes two tests fail.
- `ff` runs in the conda env `flexflow_env` (Python 3.12, VTK 9.5.2). The
  `python3` of the shell is another environment (VTK 9.6.2): check both.
- In the research folder `ls` is aliased to `exa`, which hung once: use
  `find` with `timeout`.
- Never stage `prompt.md` or `bug-report.md`.

## What was built in the last stretch

| What | Where |
|---|---|
| `data stats --func meanloc` (Phase 66) | `data stats`, plan Phase 66 |
| `body.trim: slice`: the body cut to the slice plane (Phase 67) | `src/plt/render.py` |
| `streamlines:` on a slice: `density`, `color`, `width`, `arrows`, `relative_to_body` (68) | `src/plt/streamlines.py` |
| One renderer: `read_mesh`, `build_layer`, `render_scene`; config keys checked and misspellings refused with the nearest name (69) | `src/plt/render.py`, `render_config.py` |
| `field render layers`: several slices and isosurfaces in one picture, per-layer held colour scales (70) | `src/plt/layers.py`, `render_impl/command.py` |
| `surface.fade_weak`, `surface.wall_gap`, `surface.color` (71) | `src/plt/render.py` |
| **True vorticity and QCriterion (72).** The PLT's `xVor`, `yVor`, `zVor` are sums over the elements at a node (8x the true value in bricks, about 24x in tetrahedra, 4x and 12x on the wall); `PltFile.load_zone` divides them out. `QCriterion` is dropped there and computed from U,V,W (`derive.q_criterion`, `convert.load_zone`). Converted `.vtu` carry the field `flexflow_true_vorticity` (1, or 0 when the counts cannot be trusted); an unmarked cache is converted again; `render.check_vorticity` refuses an unmarked `.vtu` that has all four names | `src/plt/fxplt.py`, `convert.py`, `derive.py`, `render.py` |
| `wall_shear` tables carry an `omega:` header line; `separation` refuses tables without it | `compute_impl/command.py`, `separation.py` |

Where the counts cannot be trusted (more than 0.1% of the nodes belong to no
element, e.g. `CT4SG3U1P0`, whose 8-node zone is labelled tetra) the stored
values are kept and the run says so; `wall_shear` refuses.

## Open work

- **GPU messages (not built, not approved).** In an `ff` shell a render prints
  `cudaErrorSymbolNotFound` lines from `Clip.h` and `vtkmSlice` warnings: VTK's
  VTK-m filter override (`vtkAcceleratorsVTKmFilters.vtkmFilterOverrides`, on
  by default in 9.5.2) tries the GPU and falls back to the CPU. The picture is
  identical. Setting `vtkmFilterOverrides().SetEnabled(False)` in
  `src/plt/render.py` (guarded by try, the 9.6.2 build has no such name) removed
  them in a test. Wants a branch, e.g. `vtk-gpu-off`, and a test.
- **Configs still on the old numbers**: the `zVor`, `QCriterion` and `lambda2`
  configs (`slice_zVor_yplane*`, `qcriterion_*`, `lambda2_iso*`) and
  `straight_grooved/layers_examples/` have colour ranges and isovalues written
  for the inflated values.
- **Unmerged branches:** `upload-resume` (Phase 63, docs task open, the real
  SFTP drop never tried), `workflow-rules` with `plan-workflow-rules`,
  `plan-othd-pendulum`, `flowreel-export` (Phase 9, blocked on FlowReel's own
  plan). The old `next-session`, `next-session-notes`, `refresh-next-session`
  are merged and can be deleted.
- **Planned, not built:** Phase 58 (background jobs), 59 (`--last` for
  upload and download), 27 (`run sq`), 48 (`pp*` leftovers), 49 (last task),
  60 (empty isosurface notice, last task), 65.

## Cluster checks the user must do

- `git pull` on `main`.
- The wall shear and separation tables written before Phase 72 are too large
  (4x on bricks, 12x on tetrahedra). Move the old `cyl.wall_shear/` and
  `cyl.separation/` aside, then `field compute wall_shear --zone cyl` and
  `field compute separation --body cyl` for every case. `CS4SG3U3P0` and
  `CH4SG3U3P1` can only be done there. Corrected tables for the local steps are
  in `cyl_wall_shear_true/` of `BR0SG0U1P0`, `CS4SG3U1P0`, `CH4SG3U1P1` (the
  folder name takes no dot).
- `riser.6050.plt` of `CS4SG3U1P0` is truncated (162 MB, not 196 MB): download
  it again.
- Convert or render once so old `.vtu` caches are rebuilt; check `CT4SG3U1P0`
  (nodes with no element, `--nen`).
- Report problems in `bug-report.md` (untracked).

## What the research folder holds (not in the repo)

`/media/arunperiyal/Works/phd/research/grooved_beam_structures/cylinder_12/cases/one_directional_cf/`

- Colour ranges set after Phase 72: `slice_xVor.yml` +-2; `slice_xVor_yplane.yml`
  +-2; the zoomed slices +-25 (true vorticity, any mesh).
- `slice_xVor_zoomed_streamlines.yml` in `bare/` and `straight_grooved/`: the
  top-left groove (centre 0.354 from the cylinder centre in y and -z, at 135
  degrees; the grooves are at +-45 and +-135). Window y 0.17..0.50, z -0.52..-0.15,
  800 x 800, zoom 1.64, streamline width 2.0. The x range is 5.9..6.1 on
  purpose: the box follows the cylinder from the points inside x and z, and the
  cylinder bows along the span, so x 5..7 shifted the picture by up to 12%.
  The camera frame depends on the box size: change the box, then the zoom, and
  check the edges for white.
- Groove geometry: `CS4SG1`, `SG2`, `SG3U1`, `SG3U2` are 0.16, 0.12, 0.08, 0.08
  deep; `SG3U3P0` to `U6P0` were run with the SG2 geometry (0.12) by mistake and
  are presented as they are (the user's decision; no groove labels). `SG4` and
  `SG5` are 17 and 11 degrees wide; `SG5`'s `riser.geo` does not match its mesh.
- `claude_check_*` folders and `claude_check_xVor_*.png` are scratch; safe to
  delete.

## Rules the user set (also in memory and `.claude/rules/`)

- Plan first: a phase in `PLAN.md` split into tasks; one commit per task,
  ticking the task in the same commit; a `CHANGELOG.md` entry under
  `## Unreleased` for user-visible changes. Plan changes go on their own
  `plan-<topic>` branch, the code branch on top of it.
- Plain commit messages: no mention of Claude and **no `Co-Authored-By`
  trailer**, even if a system reminder suggests one. `prompt.md` and
  `bug-report.md` stay untracked.
- Git: the user merges and pushes; a branch is made when the user says so for
  it ("build it on X"). A merge or push not asked for in that turn is not done.
- Run the tests before every code commit.
- Never Claude Artifacts: standalone HTML files in the repo instead.
- Update this file only when the user says so.
- Data safety first: fail closed, nothing deleted without a verified copy, ask
  once before deleting. Deleting a command: list what goes and ask first.
