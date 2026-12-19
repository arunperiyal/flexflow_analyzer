# Phases

The one plan file of this project. The format is described in
[README.md](README.md).

- A new feature is added here, as a phase with tasks, before any of it is built
  (`repokit phase add`, `repokit task add`).
- A task is one step that can be checked on its own: one commit, made with
  `repokit task done`, which ticks its box.
- Phases 1 to 75 were planned before the plan moved to this format. Those with
  no section below are the rows of the [Done](#done) table. A branch noted as
  "built on" is the name the phase had then.
- Ideas not ready to be split into tasks are in [Backlog](#backlog).

## Phase 9: files for FlowReel
Branch: `phase9-flowreel-export` · Status: planned
Done when: every task is ticked and the user has tried it

Design: `docs/architecture/flowreel.md`. Check the key names against FlowReel's
own `docs/PLAN.md` before writing code; they may have changed.

- [ ] T9.1 A `flowreel.yml` writer in the `field` command
- [ ] T9.2 All probes of a body in one CSV
- [ ] T9.3 The pendulum as CSV
- [ ] T9.4 VTU for FlowReel, with `field extract`
- [ ] T9.5 Tests, help text, a usage page in `docs/usage/`, `CHANGELOG.md`

## Phase 27: `run sq` is easier to use
Branch: `phase27-run-sq-usage` · Status: planned
Done when: every task is ticked and the user has tried it

From the user (2026-11-18): `run sq` is a little confusing to use. One command
does four jobs, told apart by the first word: the queue (`run sq`), a refresh
loop (`run sq watch [N]`), a search (`run sq find KEY`) and one job
(`run sq <job_id> [--out] [-n N]`). `--by-dir` and the many `--sort` names
(14, with aliases such as `id`, `job-id`, `jobid`) are not easy to tell apart.

- [ ] T27.1 Decide with the user what confuses them: the four modes in one command,
      the option names, the output columns, or the help. Ask for the commands
      they typed and expected
- [ ] T27.2 Rework the usage and help text: a short "what do you want to do" list
      first (see my jobs, watch, find a case's jobs, see one job and its log),
      then the options
- [ ] T27.3 Rename or fold the confusing parts the user picks (for example `find`
      beside `--by-dir`, or the `--sort` aliases), keeping the old words
      working with a note
- [ ] T27.4 Mistyped input is explained: `run sq watch abc`, `run sq find` with no
      key, a job id that is not in the queue
- [ ] T27.5 Tests, help text, completion, `CHANGELOG.md`

## Phase 48: `pp*` leftovers of a cancelled post job
Branch: `phase48-post-leftovers` · Status: planned
Done when: every task is ticked and the user has tried it

`simPlt2Bin` writes each binary PLT to a `pp*` temporary file in the case
directory and moves it into `binary/` when the file is done (seen 2026-11-27).
A post job that is cancelled or fails may leave them, about 130 MB each, up to
36 at a time, on a disk that is over quota. Not yet seen on the cluster: look
at what really stays before designing.

- [ ] T48.1 Write the design note (what a leftover looks like, how it is told from
      a running job's file)
- [ ] T48.2 `case check plt` lists them; removing them asks first and never touches
      a file while a post job of the case is in the queue
- [ ] T48.3 Tests, help text, `CHANGELOG.md`

## Phase 49: the steps a post job was given are read from its slurm output
Branch: `phase49-auto-post-window-log` · Status: planned
Done when: every task is ticked and the user has tried it

Built on branch `auto-post-window-log`.

Found on the cluster on 2026-11-28 (`BR0SG0U1P0`): post job 1241409 was given
steps 6130..6460 (`End Time: 6460` in `slurm-1241409.out`), but its
`.casestatus.md` had only the "submitted" line, no "started: steps" line, and
`auto` took every `.out` written before the job ended as given to it. It
raised *needs you* for steps 6465-6485, which also held back the rest of the
plan.

- [x] T49.1 `observe.post_window_from_log`: the window from the header of
      `slurm-<id>.out`, used when `.casestatus.md` has none
- [x] T49.2 Test, `auto.md` §13.26, `CHANGELOG.md`
- [ ] T49.3 Left open: with a real miss, only the missed steps are flagged and the
      steps after them still get a post job (today the first one holds the
      whole plan back). Needs a decision on the holes rule first.

## Phase 50: outer-shell completion reads the real command tree
Branch: `phase50-shell-completion` · Status: done
Done when: every task is ticked and merged into main

Built on branch `shell-completion`.

`src/cli/completion.py` (1095 lines, used by the installer) holds three
hand-written scripts for bash, zsh and fish that still offer commands that no
longer exist (`info`, `new`, `preview`, `statistics`, `config`). shellkit
already completes from the argparse tree. The scripts become thin: they ask
`main.py --complete "<line>"`, so they cannot go stale.

- [x] T50.1 `main.py --complete LINE` prints the candidates shellkit gives, one per
      line; a test that it matches `shellkit.completion.complete`
- [x] T50.2 `completion.py` writes the three thin scripts (the old tables go);
      installer keeps its calls; test that the scripts name no removed command
- [x] T50.3 Docs (`INSTALL.md`, `docs/README.md` line 53), `CHANGELOG.md`

## Phase 53: `field compute separation` follows the step range
Branch: `phase53-separation-range` · Status: done
Done when: every task is ticked and merged into main

Built on branch `separation-range`.

Found 2026-12-01 (`CH4SG3U1P1`): with `use t1:5000 t2:5500` it reduced all 461
`elements_*.csv` tables from step 2600 on. It should have reduced the 101 steps
at `--freq 5`. `separation` reads tables, not PLTs, so it never calls
`resolve_steps`, and the `Using t1/t2` lines it prints are not applied.

- [x] T53.1 `separation` keeps only the tables chosen by `--timestep`, or `--t1`/`--t2`
      with `--freq`, by the same rules as `resolve_steps`; with none of them
      it reduces all. It says the count and range it used, and that the range
      holds no tables when it does not
- [x] T53.2 Files of an earlier run in the output directory that this run does not
      write are named in a warning, not deleted
- [x] T53.3 Test with a dummy case: range, `--freq`, `--timestep`, empty range;
      `CHANGELOG.md`

## Phase 54: `field render` frames a sweep on the domain box
Branch: `phase54-render-fixed-frame` · Status: done
Done when: every task is ticked and merged into main

Built on branch `render-fixed-frame`.

Found 2026-12-01 (`BR0SG0U1P0`, `field render iso`, view `top`): the images of one
sweep are framed differently, zoomed in on the cylinder at step 250 and
pulled back at step 4450, though `domain:` is the same for every step. The
camera fits what is in the scene (`render.py:1000`, `_setup_camera` ->
`reset_camera()`), the isosurface after the crop plus the body. `domain:`
crops the mesh but is never part of the frame, and in this case only `zmin`
is set.

- [x] T54.1 Design note in `docs/architecture/render_frame.md`: the frame is the domain box where
      its bounds are set, and the data only for an axis left `null`; how it
      works with `follow`, `camera_file`, `fit: false` and `zoom`
- [x] T54.2 `render.py`: `center` and `span` from the box, held for every step of a
      sweep; a test with two dummy surfaces of different extent in the same
      box giving the same camera
- [x] T54.3 The run says what the frame came from (box, data, or mixed per axis)
- [x] T54.4 Yml comments (`domain:`), help text, `CHANGELOG.md` (no render usage
      page exists; the design note is the page)

## Phase 55: the upload bar names the file being sent
Branch: `phase55-upload-current-file` · Status: done
Done when: every task is ticked and merged into main

Built on branch `upload-current-file`.

From the user (2026-12-04), on `case upload plt`: the bar should show which
file is being uploaded. It names a file only after it is sent ("Transferred
<file>"), moves only when a whole file is done, and the upload of a whole
directory names none.

- [x] T55.1 Every upload bar of `case upload` names the file being sent and its
      place (`3/41`) before sending it, and moves with the bytes sent (history
      files, which are small, still move per file); test; `CHANGELOG.md`

## Phase 56: the download bar names the file being fetched
Branch: `phase56-download-current-file` · Status: done
Done when: every task is ticked and merged into main

Built on branch `download-current-file`.

From the user (2026-12-04): the same as Phase 55 for `case download`. Its bars
name only the set ("Transferring binary..."), and `--files` has no bar.

- [x] T56.1 Every bar of `case download` names the file being fetched (with its
      place, `3/41`, where the count is known beforehand); `--files` gets a
      bar; test; `CHANGELOG.md`

## Phase 57: files of an earlier run are told apart
Branch: `phase57-stale-run-files` · Status: done
Done when: every task is ticked and merged into main

Built on branch `stale-run-files`.

From the user (2026-12-06, `CS4SG3U4P0`): the case ran to step 10950, was
restarted from step 1 because the geometry was wrong, and nothing on the
cluster or on cloud was deleted. `auto show` now takes the old run's 10950
as the newest restart set and warns about history it cannot find. Nothing
records that the run was reset, so old and current files look alike. A restart
from a step other than the newest set has no failsafe either.

Idea: after a restart from step S at time T, a file for a step above S that
was written before T belongs to an earlier run.

- [x] T57.1 Find where `auto` gets the run's start time and how it decides "above
      the solver's step"; write down what it uses today
      (`docs/architecture/stale_run.md`)
- [x] T57.2 A stale classifier (steps above the restart step, written before the
      run started) for local `rst`, `plt`, `out` and for the cloud listing;
      test
      (`src/core/auto/stale.py`; `auto show` does not use it yet)
- [x] T57.3 `auto show` uses it: stale files are not newest and not present, and
      are listed (the delete action is the next task: `auto` has no command
      that deletes a restart set by step)
- [x] T57.4 `run main` checks `restartTsId` against the newest set of the current
      run; lists what lies above it; asks before deleting (`--dry-run`;
      `--delete-above` instead of `--yes`, which only skips the restart
      question and must not delete data)
- [x] T57.5 `auto show` names the step to restart from ("set restartTsId 6350"),
      also while a post job runs
- [x] T57.6 A one-time declaration (`case status update --since`) for a reset nobody recorded
- [x] T57.7 Tests with a dummy case run to 10950 and restarted from 1; docs;
      `CHANGELOG.md` (`tests/test_auto_stale_scenario.py`,
      `docs/architecture/stale_run.md`)

## Phase 58: a long command runs in the background
Branch: `phase58-background-jobs` · Status: planned
Done when: every task is ticked and the user has tried it

From the user (2026-12-06): while a transfer runs, the shell is held, so a
second terminal is needed for the next task. Decided: the general part lives
in shellkit (`command &`, a `jobs` builtin, a status record per job, a check
at each prompt that prints the jobs that finished); this program makes its
commands fit it. shellkit's own plan holds its tasks. The child is a separate
process: `python3 main.py <line>` with the `use` context and the directory
passed on, its output in a log file, its exit code written when it ends.

- [ ] T58.1 Write the contract with shellkit (`docs/architecture/background_jobs.md`):
      the status record, the log, what the child receives, how a finished job
      is reported (a line at the next prompt, also after the shell was closed)
- [ ] T58.2 Output that is not a terminal is plain lines: the upload and download
      bars (and other progress bars) print one line per step instead of
      redrawing; test
- [ ] T58.3 A command that asks a question (the deleting ones) is refused when run
      detached unless `--yes` is given; test that the walk of all commands
      names which are allowed
- [ ] T58.4 shellkit side (its own plan): `&`, `jobs` (`--log`, `--kill`), the
      status record and the prompt check; the version this program needs
- [ ] T58.5 Docs, help text, `CHANGELOG.md`
- [ ] T58.6 Last, optional: a Unix socket per job (`~/.ff/jobs/<id>.sock`, only the
      user can open it) so the shell shows progress and "done" as it
      happens; the child falls back to the status file when no one listens.
      Decide first whether a line is printed above the prompt or waits for
      the next one

## Phase 59: `--last N` for `case upload` and `case download`
Branch: `phase59-transfer-last` · Status: planned
Done when: every task is ticked and the user has tried it

From the user (2026-12-06): `data` and `plot` take `--last N` and `use last:N`;
the transfers should too, for the files that are per step: `plt` and `rst`
(the modes that already take `--t1`, `--t2`, `--time` and `--freq`). There is
no `out` mode in either command and none is wanted. `--last N` is the newest
N steps, as in `data`, read from the side being sent (upload) or fetched
(download, the remote listing).

- [ ] T59.1 `--last N` for `plt` and `rst`: a typed `--last` displaces `--t1`,
      `--t2` and `--time` (typing it with one of them is refused, naming
      both); a `use last:` value is ignored when `--t1` or `--t2` is typed;
      tests
- [ ] T59.2 The list before the transfer shows the window used, each value tagged
      typed or from `use`; tests
- [ ] T59.3 Help text, completion tests, `CHANGELOG.md`

## Phase 60: a sweep says why an isosurface came out empty
Branch: `phase60-empty-iso` · Status: planned
Done when: every task is ticked and the user has tried it

Built on branch `empty-iso`.

From the user (2026-12-07, `BR0SG0U1P0`): `field render iso` over 6500-7000
every 5 ends every step with `cached · empty iso · 2 images`, with
`lambda2 = -1`. The line says only that the surface has no points; the reason
is in the step's own messages (the data range of the contour variable, the
isosurface at the value) which a sweep keeps out of sight. Likely reasons, to
be told apart on the user's data: the value lies outside the variable's range
(lambda2 is quadratic in the velocity gradient, so -1 can be beyond it, or
the other side of it); the domain box or the zone holds none of the field;
the cached `lambda2` was made from other data.

- [x] T60.1 Find the reason on the user's case: the user had typed `zone: cyl`, a
      surface zone, not `FIELD`; a surface has no volume cells, so lambda2 has
      nothing to work on and an isosurface of it has no points (the data and
      the iso settings were fine)
- [x] T60.2 The step line says why an iso or slice is empty, from `empty_reason`:
      a surface zone (no volume cells, name `FIELD`), nothing left after the
      crop, a value outside the variable's range
      (`empty iso (lambda2 -1 is outside [-0.4, 7.2])`), a value inside it
      that no cell crosses, a slice plane that misses the mesh; an empty
      mesh no longer fails the step; test with dummy meshes
      (`tests/test_field_render_empty.py`)
- [x] T60.3 The first empty step warns once with the whole sentence and what to do:
      for a surface zone the zone to use (`FIELD`; the converted file does not
      carry the other zone names), for a value
      outside the range one to try (a few percent of the minimum, as the help
      says); `CHANGELOG.md`; test
- [ ] T60.4 Before the sweep: when the zone chosen has no volume cells and the mode
      is iso, say so once and stop instead of rendering every step empty
      (the zone is known from the first conversion); test

## Phase 61: two jobs of one case are refused, noticed and cleaned
Branch: `phase61-double-submit` · Status: done
Done when: every task is ticked and merged into main

Built on branch `double-submit`.

From the user (2026-12-08, `CS4SG3U5P0`): a case got more than one main job.
Both write `riser*.othd` and `riser*.oisd` at once, so the archive holds
blocks of two jobs mixed (`tsId 5651 5651 5652 5652 ...`, then
`5662 5663 5662 5664`), and `case organise history clean` cannot make sense
of it. Three asks: `run main` must not submit when a job is already there;
`run sq` must notice it for jobs submitted outside the program; `history
clean` must deal with such a file.

Open point for task 4: both jobs run the same steps, so the two blocks of a
step are near-identical. Which one `clean` keeps (the first, the last) is
decided with the user from the file, and the rst/plt of the same steps may
be written by two jobs too: the clean only reports that, it does not touch
them.

- [x] T61.1 `run main` refuses when a main job of the case is queued or running
      (names its id and state); only `--dependency` (a chained job waits)
      gets past it, `--dry-run` warns and still shows the script; test with a
      stubbed queue (`main_impl/guard.py`)
- [x] T61.2 `run sq` marks a case that has more than one main job ("2 main jobs in
      one case: ids ..."), also when the jobs were submitted outside the
      program; test (`double_main_jobs`, also in `run sq watch`; a job with a
      dependency is not counted)
- [x] T61.3 `auto show` warns about two main jobs of a case (two running: needs
      you; a queued one beside a running one: a note); `auto` never submits a
      main job, so there is nothing to stop; test (`decide._double_main`)
- [x] T61.4 Look at `CS4SG3U5P0/othd_files/archive/riser6.othd` and the oisd file:
      how the blocks interleave (pairs, out-of-order tsIds), written down in
      `docs/architecture/double_job_history.md`; decided with the user's
      `sacct` output: keep the stream that runs furthest (the surviving job)
- [x] T61.5 `case organise history clean` separates interleaved blocks (a tsId seen
      twice, a tsId going back by one or two inside a run is not a restart),
      writes one clean sequence, and says how many blocks it dropped and
      which steps; `check_file` reports it instead of failing; test with a
      dummy file built like the user's (`history.unmix`)
- [x] T61.6 Docs, help text, `CHANGELOG.md`
- [x] T61.7 Found on the cluster (`CS4SG3U5P0`, 2026-12-08): the othd file cleans,
      but `clean` stops on oisd with "runs have different headers" and does
      not say which. The message names the runs, shows the first line where
      their headers differ, and says how to clean only the runs that belong
      together (`clean 5-6`); test; `CHANGELOG.md`
- [x] T61.8 Found with it: `riser6.oisd` begins `nOsfs 1` `nOsfs 1` (both jobs wrote
      the header before either wrote a step), so its header differed from
      runs 1-5; a header that is its own pattern repeated counts as one
      header (`_collapse_header`); test; `CHANGELOG.md`

## Phase 62: the `.restarts` flag of `auto show` can be acted on
Branch: `phase62-restarts-flag` · Status: done
Done when: every task is ticked and merged into main

Built on branch `restarts-flag`.

From the user (2026-12-09, `CH4SG3U4P1`): `auto show` lists four lines
"`.restarts` records a restart after step N ... but no history part starts
there" and says `case organise history clean` rewrites `.restarts`. It does
not: rows are only ever added (a restart is not forgotten after `prune`), so
rows recorded when the runs were numbered otherwise stay for good and the
flag can never go away. A row whose run was redone by a later run in full
(no cleaned file of that number) is expected, not odd; so is a restart that
lies inside a part (`riser1` of 1-5000 holds older runs merged into one file,
as on `CH4SG3U4P1`: all four rows are fine).

- [x] T62.1 One flag for all the rows instead of one per row; a row whose run has
      no cleaned file (redone by a later run) is not listed; the text says
      why the rest are odd (renumbered or redone since) and the one way out
      (delete those lines from `.restarts`, which `clean` never does);
      tests, `CHANGELOG.md`

## Phase 66: `data stats --func meanloc`
Branch: `phase66-meanloc` · Status: done
Done when: on a signal with an offset `meanloc` names the PLTs nearest its mean in both directions, and `zeroloc` gives what it gave before.

Built on branch `meanloc`.

From the user (2026-12-10, `CS4SG3U6P0`, `dy` at node 25, last 1000 steps):
`zeroloc` is the wrong question for a signal that oscillates about a mean away
from zero. `meanloc` finds where the signal crosses its own mean, ascending
and descending, and the PLT that comes closest, as `zeroloc` does for zero.

Design: the same window (`--t1`, `--t2`, `--last`), the same table with the
mean printed, the same `| case download plt` row. How far a PLT is from the
crossing is told as a share of half the swing, `(max - min) / 2`. A coarse
output frequency still limits how near a file can be.

Decided by the user (2026-12-10): the mean is that of the window given by
`--last`, `--t1` and `--t2` (all the samples in it, not trimmed to whole
cycles).

- [x] T66.1 `meanloc` in `data stats`: the mean, the crossings of it and the PLTs
      closest; `zeroloc` unchanged; test
- [x] T66.2 `--func` completion and help text, `docs/usage/`, `CHANGELOG.md`

## Phase 67: the body cut to the slice plane in `field render slice`
Branch: `phase67-body-trim` · Status: done
Done when: a slice normal to the cylinder's axis shows the body as a flat grey section on a white background, grooves included, at any zoom.

Built on branch `body-trim`.

From the user (2026-12-11, `BR0SG0U1P0`, a slice normal to x of the
boundary layer): fill the cylinder with grey. `body.zone: cyl` draws the
whole surface cropped to the `domain` box, a tube that, seen along its axis,
shows its inner wall as a shaded ring with a white middle. The user got the
grey from `image.background`, which works only while the flow fills the frame.

Design: `body.trim: slice` (default: unset, the body as now). The body is cut
by the plane of the slice, the outline is filled flat in `body.color` and
then cropped to the `domain` box. The outline is cut from the body before the
box is applied, so a box that takes half the cylinder still gives a filled
shape, and grooves are followed, not bridged. With `slice.count` above 1,
each plane has its own section. In `iso` the key is refused: there is no
plane.

- [x] T67.1 The filled section of the body at a plane, cropped to the box; open or
      missing outline said, not drawn wrong; test with a grooved test body
- [x] T67.2 `body.trim: slice` in `field render slice`, refused in `iso`; test
- [x] T67.3 Help text, the config template, `docs/usage/`, `CHANGELOG.md`

## Phase 68: streamlines on a slice
Branch: `phase68-slice-streamlines` · Status: done
Done when: `CS4SG3U1P0` at tsId 6960 renders with a vortex visible in both grooves, from the config alone.

Built on branch `slice-streamlines`.

From the user (2026-12-11, `CS4SG3U1P0`, a slice normal to x): show what
happens inside the grooves. A preview with in-plane streamlines over `xVor`
showed a vortex in each groove; the narrow colour range that also shows them
clips the shear layer. Streaklines were set aside: they need velocity closely
spaced in time, and the case keeps a few PLTs hundreds of steps apart.

Design: a `streamlines:` section of the slice config, off when absent:
`density`, `color`, `width`, `arrows`, `relative_to_body`. The lines follow
the velocity (`U`, `V`, `W`) projected onto the cut plane, so any normal
works; they stay inside the `domain` box and out of the body. With
`relative_to_body: true` the body's own velocity (that of the nodes of
`body.zone`, which move with it) is subtracted first. In `iso` the section is
refused.

- [x] T68.1 Lines on a cut surface from the projected velocity, seeded evenly over
      the box; a test flow with a known vortex
- [x] T68.2 `streamlines:` in `field render slice`, refused in `iso`; works over a
      sweep and `*`; test
- [x] T68.3 `relative_to_body`; said when there is no body zone to take it from;
      test
- [x] T68.4 Help text, the config template, `docs/usage/`, `CHANGELOG.md`

## Phase 69: one renderer for `field render`, and the config checked
Branch: `phase69-render-core` · Status: done
Done when: the `slice_xVor_zoomed.yml` configs render the same pixels before and after, and a mistyped key stops the run with its name.

Built on branch `render-core`.

From the user (2026-12-11): revisit `field render` before adding layers.
`iso` and `slice` already share their flags and 12 of 13 config sections, so
the commands stay; what changes is underneath. A flag of the other mode is
already refused and a `contour:`/`slice:` section of the other mode warned
about, but a mistyped or unknown key is taken without a word: `body.trim` on
a version without it just drew the whole body.

Design: a picture is a list of layers (surface, colour scale, shading,
streamlines) and a scene (camera, lights, body, annotations). `iso` and
`slice` build a list of one. Their config files, flags and output do not
change.

A `--config` for `iso`, `slice` or `layers` is checked against the keys the
code reads, at every depth. An unknown key, and a section the mode does not
read, are refused with the file, the key and the nearest known name. This
replaces today's warning, so one file can no longer serve both `iso` and
`slice` with a section for each. `colorbar` takes any known section, as it is
given the config of the picture it labels.

- [x] T69.1 The list of known keys, from what the renderer reads; the templates and
      their commented-out keys all pass; test
- [x] T69.2 Refusal of unknown keys and unread sections; test
- [x] T69.3 `render.py` split into building a layer and drawing a scene of layers;
      `iso` and `slice` pass one; existing tests unchanged
- [x] T69.4 Help text, `docs/usage/`, `CHANGELOG.md` (what is now refused)

Needs Phases 67 and 68.

## Phase 70: `field render layers`, several surfaces in one picture
Branch: `phase70-render-layers` · Status: done
Done when: one config of each of the three mixes renders on a real case with every layer visible, and a sweep keeps one colour scale per layer.

Built on branch `render-layers`.

From the user (2026-12-11): layered PNGs, generalised: slice + slice,
slice + isosurface, isosurface + isosurface. Decided the same day: one
combined picture, no PNG per layer.

Command: `field render layers --config FILE`, a third mode beside `slice` and
`iso`, which stay as they are.

```yaml
domain: {xmin: 4, xmax: 10, relative_to: cyl, follow: [y]}   # the picture
layers:
  - name: plane
    type: slice
    slice: {normal: x, origin: [6, 0, 0]}
    color: {variable: xVor, range: [-200, 200]}
    domain: {ymin: 0, ymax: 0.7, zmin: -0.5, zmax: 0.5}
    streamlines: {density: 2.0}
  - name: cores
    type: iso
    contour: {variable: QCriterion, isosurfaces: [1.0]}
    color: {variable: U, range: [0, 1.2]}
    surface: {opacity: 0.5}
```

**A layer** has `type` (`slice` or `iso`), an optional `name` (default
`slice1`, `iso1`, ...; no two alike) and its own `slice` or `contour`,
`color`, `domain`, `threshold`, `surface` and, for a slice, `streamlines`.
Each is merged key by key over the same block at the top level. Unlit slices
and lit isosurfaces are the defaults, as in the two modes.

**The picture** has `input`, `output`, `image`, `body`, `views`, `lights`,
`axes`, `annotations` and the top-level `domain`; a layer naming one of these
is refused.

- All layers are in one 3D scene: what is in front hides what is behind.
- The top-level `domain` frames the camera and crops the body. A layer's
  `domain` crops that layer only. With no top-level box the frame is the box
  of everything drawn.
- With no `views:`, slices that share a normal are looked at along it, in
  parallel projection; anything else gets the `iso` views.
- Slices in one plane draw in list order, the later on top (lifted towards the
  camera, per view). `threshold` or `opacity` lets the lower one show.
- `body.trim: slice` needs every layer to be a slice in one plane; otherwise
  refused.
- Scalar bars are titled so that two layers of one variable stay apart, and
  sit side by side. `show_scalar_bar: false` per layer.
- `.vtp` and `--output x.vtp` write one file per layer, named with `name`.
- Flags that would apply to one layer (`--contour`, `--values`, `--normal`,
  `--origin`, `--slices`, `--color`, `--color-range`) are refused here.
  `--camera`, `--pick-camera`, `--body`, `--zone`, `--no-vtp`, `--output` and
  the time flags work as in the other modes.

Not in this phase: a PNG per layer, layers from different time steps or
cases, a web UI page.

- [x] T70.1 Reading `layers:` into one full config per layer; every refusal above
      says the layer and the key; test
- [x] T70.2 Building the layers from one read of the `.vtu` (derived variables once,
      each layer its own crop and `follow`); an empty layer said and skipped;
      test
- [x] T70.3 One scene: framing, default views, coplanar order, depth peeling for
      semi-transparent layers, scalar bars, `body.trim`; tests for slice +
      slice, slice + iso, iso + iso
- [x] T70.4 `field render layers` for one step: flags, `--write-template`; the
      completion test
- [x] T70.5 Sweeps, `*` and `-j`: each layer's automatic colour range taken from the
      first step and held; test
- [x] T70.6 `field render colorbar --config` on a layers file writes one strip per
      layer; test
- [x] T70.7 Help text, `docs/usage/`, `CHANGELOG.md`

Needs Phase 69.

## Phase 71: cleaner layered pictures: fading weak flow, wall gap, plain colour
Branch: `phase71-layers-looks` · Status: done
Done when: on `CS4SG3U1P0` at tsId 6960 one slice layer with `fade_weak` shows the cores behind it with no ragged edge, and `wall_gap` shows the cylinder's grooves inside the isosurfaces.

Built on branch `layers-looks`.

From the user (2026-12-11, `CS4SG3U1P0`, example layered pictures): a plane
without `threshold` is a white sheet that hides what is behind it; with one it
has ragged edges and needs a layer per sign. In the isosurfaces, the sheath of
high rotation round the cylinder hides the body and its grooves. FlowReel
(`flowreel/scene/flow_layers.py`) has `fade_weak` and `wall_gap` for these;
the same names and meanings are used here.

Design: three keys of `surface:`, so they work in `slice`, `iso` and each
layer of `layers`; all null by default, which draws as today.

- `fade_weak: [low, high]` (a slice): opacity rises smoothly from 0 where
  `|colour variable| <= low` to the surface's `opacity` where it is `>= high`.
  The legend keeps its full colours. Streamlines are not faded.
- `wall_gap: D` (an isosurface): surface nearer than `D` to the body of
  `body.zone` is not drawn. Measured from the body at that time step, before
  `body.trim`. Without `body.zone` it is refused.
- `color: NAME or [r, g, b]`: the surface in one colour; `color.variable` is
  not read for it and it has no legend.

A key on the wrong kind of surface is refused, as `streamlines` is in `iso`.

Not in this phase: legend position and size in the picture, named camera
angles, smoothing of faceted surfaces.

- [x] T71.1 `surface.fade_weak`, with depth peeling where it is used; test
- [x] T71.2 `surface.wall_gap`; an isosurface left empty by it is said; test
- [x] T71.3 `surface.color`; test
- [x] T71.4 Config templates, help text, `docs/usage/`, `CHANGELOG.md`

## Phase 72: true vorticity and QCriterion
Branch: `phase72-true-vorticity` · Status: done
Done when: on `BR0SG0U1P0`, `CS4SG3U1P0` and `CH4SG3U1P1` the median ratio of `xVor` to the curl of U,V,W is 1.0 in the field and on the wall; one `slice_xVor` config with `color.range: [-2, 2]` gives comparable pictures for all three; and their wall shear is smaller by 4, 4 and 12.

Built on branch `true-vorticity`.

Found 2026-12-11 while choosing a colour range for `slice_xVor`: the `xVor`,
`yVor` and `zVor` in a FlexFlow PLT are nodal sums, so each value is the true
one times the number of elements at the node. Measured against the curl of
U,V,W:

| Mesh | Cases | In the field | On the wall |
|---|---|---|---|
| bricks | bare, straight grooved | 8 x | 4 x |
| tetrahedra | helical grooved | 24 x | 12 x |

Stored `QCriterion` is inflated too (about 16 x on bricks, widely scattered on
tetrahedra). So colour ranges and `Q` levels cannot be compared between mesh
types, nodes with unusual element counts show as speckle, and
`field compute wall_shear` (which reads the stored vorticity) writes values too
large by the wall factor. Pressure forces, `force_coeff` and `lambda2` are not
affected. FlowReel ignores these stored fields for the same reason.

Design: the names stay (`xVor`, `yVor`, `zVor`, `QCriterion`), their values
become the true ones wherever FlexFlow reads a PLT (render, extract, convert,
compute).

- Vorticity: the stored value divided by the number of elements at the node,
  counted on the whole volume mesh before any crop. numpy only, so
  `wall_shear` stays free of pyvista.
- `QCriterion`: computed from the velocity gradient, as `lambda2` is, with
  Q = 0.5 (|Omega|^2 - |S|^2). The stored one is not used.
- A converted file says it has been corrected; one made before this phase is
  not trusted and is converted again, or refused by name where it cannot be.
- Existing configs need smaller numbers (a `xVor` range of 200 on bricks
  becomes 25), and existing `wall_shear` tables need computing again. The
  CHANGELOG says both.

Not in this phase: changing the solver's output; changing anyone's config files
automatically.

- [x] T72.1 Which other stored variables are nodal sums (check each in a brick and a
      tetrahedron PLT); the correction for vorticity in one place, with a test
      on a mesh whose curl is known. Found: only `xVor`, `yVor`, `zVor` and
      `QCriterion`. The correction is in `PltFile.load_zone`; where a third of
      the nodes have no element (`CT4SG3U1P0`) the stored values are kept
- [x] T72.2 `field compute wall_shear` uses it; the tables' header says the values
      are corrected, and `separation` refuses tables from before
- [x] T72.3 Render, extract and convert use it, `QCriterion` included; old converted
      files
- [x] T72.4 Templates, help text, `docs/usage/`, `CHANGELOG.md`

## Phase 76: repokit manages the plan
Branch: `phase76-repokit` · Status: done
Done when: `repokit plan check`

From the user (2026-12-13): use repokit for the plan. The git rules keep their
permissions: the user makes merges, pushes and pull requests.

- [x] T76.1 The plan moves from `docs/development/PLAN.md` to `plan/phases.md`,
  in repokit's format
- [x] T76.2 repokit's rules, skills and commit hook (`repokit adopt`, profile
  `python-package`); the git rule merged with ours
- [x] T76.3 `CLAUDE.md` and everything that names the old plan file point to
  `plan/`
- [x] T76.4 The SessionStart hook in `.claude/settings.json` shows the plan's status

## Phase 77: a main job that watches itself and hands over to the next
Branch: `phase77-watch-chain` · Status: in progress
Done when: `python3 -m pytest tests -q` passes and a trial chain on the cluster posts, uploads and hands over to a second main job that resumes from a complete .rst set

For runs left unattended: a watcher function in mainFlex.sh runs beside the solver and calls `auto apply`;
the main job submits its successor with --dependency=afterany. Nothing is deleted unless
WATCH_DELETE=1 is set for the case. To be built after the cluster probe shows a job can
submit its successor.

- [x] T77.1 A watcher function in mainFlex.sh, run in the background: every few hours `auto apply all` for the case without
  --delete; a failed round is logged and tried again; a STOP file ends it
- [x] T77.2 Resume point: pick the newest complete .rst set (all nsg parts, none empty
  or short) and set restartTsId to it; refuse when there is none
- [x] T77.3 mainFlex.sh: start and stop the watcher around the solver, and submit the
  successor with --dependency=afterany
- [x] T77.4 Successor guard: do not run when the case is done, the last job failed, no
  step was gained, the STOP file exists, the job limit is reached or the quota is nearly
  full
- [ ] T77.5 Status report: step, speed, time left, quota and what needs you, written to
  the case and copied to the remote
- [x] T77.6 Deleting, off by default: WATCH_DELETE=1 adds --delete, and .out go only
  when their PLT is verified on the remote
- [x] T77.7 run main --watch: add the block to a case's existing mainFlex.sh and turn it
  on
- [x] T77.8 Test a two-job chain on a dummy case with fake SLURM
- [ ] T77.9 Docs and CHANGELOG: how to start, watch and stop a chain
- [x] T77.10 auto compares the inputs and case files by md5, not size alone, so a file
  edited without changing its size is sent again
- [x] T77.11 run main --watch refuses a --dependency that is not the case's main job
  while it has one
- [x] T77.12 A follow-on that does not run first does one last auto apply, so the end of
  a chain is archived and uploaded
- [x] T77.13 run main --watch behind a main job gives no fresh-start warning about
  restart sets
- [x] T77.14 tools/watch_check.sh reports the state of watched cases into a log
- [x] T77.15 run main --watch asks only about lines no mainFlex.sh template had, and
  says where history now goes
- [x] T77.16 --delete-run-files also removes the ASCII and binary PLTs of steps whose
  binary PLT is verified on the remote
- [x] T77.17 An upload refuses a binary PLT that is not whole
- [x] T77.18 postFlex rsync leaves no half file under the real name
- [ ] T77.19 A lock whose owner is gone is taken over, and SIGHUP releases it
- [ ] T77.20 A download goes to a temporary name and is renamed when complete
- [ ] T77.21 simflow.config is written through a temporary file

## Phase 78: a bin folder of the repo on PATH
Branch: `phase78-repo-bin` · Status: planned
Done when: `python3 -m pytest tests -q` passes, and after install.sh a new shell runs watch_check.sh from a case folder; the uninstaller takes the PATH line out again

bin/ holds the user's own small commands (scripts and wrappers, not compiled binaries:
git keeps every version and a laptop build may not run on the cluster). The installer
adds <repo>/bin to PATH in the shell's startup file, so a git pull brings new commands.

- [ ] T78.1 Make bin/ with watch_check.sh moved from tools/, executable, and document
  what belongs there
- [ ] T78.2 The installer adds <repo>/bin to PATH once, with a marked line in the
  shell's startup file
- [ ] T78.3 The uninstaller removes that line, and INSTALL.md says how to add it to an
  existing install

## Backlog

Not split into tasks yet. Each needs a decision before it becomes a phase.

- **Chained `auto` job** (`auto.md` §12): a one-core job submitted with
  `run main --auto` that runs `auto apply` when the main job ends. Only if the
  HPC team allows it; cron, scrontab and `at` are disabled there.
- **`.rst` size check**: a restart part cut short inside a complete set is
  not detected. Also md5 of files already on the remote on the first run.
- **Job names on `fixed/bare`**: jobs are `mainBR0fixed` / `postBR0fixed`, not
  `main<case>`. Per-case setting in `.cases.yml`, or rename the jobs.
- **Web UI open questions** (`webapp.md` §13): OISD beside OTHD in the plot
  dialog; a `stride` for long histories; a `plate` body type; saved workspaces
  as `workspace.json`.
- The user merges both open branches; Claude resolves conflicts when asked.
- 115 merged local branches are still there (Phase 4's open item); the user
  deletes them when they like.

## Waiting on the user

As noted on 2026-11-26.

- First real run of the additive steps on the cluster:
  `auto apply all --case BR0SG0U1P0 --remote cloud --only upload --dry-run`, then without
  `--dry-run`; bring back `auto_logs/auto_<time>.log` and `auto show`.
- `BR0SG0U6P0`: `archive/` is empty locally; restore with
  `case download history --case BR0SG0U6P0 --archive --remote cloud`.
- The new command forms (Phases 33 to 44) on real data: `case organise out --no-verify --t1 N`,
  `data check steady --case * --var dy | data stats --func rms`,
  `auto status --case * --only needs | case show`, and Tab after `history`, `auto apply`, `run post`.

---

## Done

| Phase | Branch | What |
|---|---|---|
| 1 | `docs-reorganise` | Docs sorted into `installation/`, `usage/`, `architecture/`; case-create notes merged; dead links fixed; index added; `docs` command fixed |
| 2 | `claude-context` | `.claude/rules/`, `.claude/context/code-map.md`, short `CLAUDE.md` |
| 3 | `plan-file` | This file; `problems.md` removed (its problem was fixed in `389ef30`); the `prompt.md` note (`run post --remote`, `--t1` / `--t2`) found already built |
| 4 | `repo-cleanup` | Removed `module_backup/`, `main_old.py`, the shadowed command files, root `mainFlex.sh` and `sample.yaml`; `.gitignore` tidied. The `config` command was left (backlog). Still open, on the user's word: delete the local branches already merged |
| 5 | `web-render-tests` | The two failing render tests: the route they fetched was removed on purpose in `70d5224`; the tests now go through `save` and `render-file/<token>` |
| 6 | `auto-delete` | `auto apply --delete` runs the `case organise ...` commands of the plan (`core/auto/organise_run.py`) after one question whose totals come from a dry run of each; `do_delete` and the candidate lists are gone; the chain commands note their deletions in the ledger and `.casestatus.md` and keep a step whose remote copy has another md5 (§13.27) |
| 7 | `auto-steady` | `auto` judges a finished case with the steady check; not steady goes to Needs you with the commands to run longer (§13.24) |
| 10 | `docs-install` | The installer copies the docs' HTML and SVG files and turns `.md` links into `.html`; `docs/development/testing.md` and `tools.md`; the multi-case template fixed |
| 11 | `webapp-checklist` | `webapp.md` §11 checked against the code and retired; §12 rewritten; what was left is Phase 45 |
| 45 | `webapp-leftovers` | The web UI's command window (`/api/log`, `logbuf.py`) and the working spinner; the y-axis lock was already built |
| 46 | `check-plt-converting` | `case check plt` shows a 0-byte binary PLT as "being converted" while a post job of the case is queued, and does not fail the check on it |
| 47 | `auto-unrecorded` | `auto` plans no `.out` deletion on a remote PLT with no record of a check, and names the `--adopt` command under *needs you* (§13.25) |
| 12 | `checked-transfer` | `case upload` and `auto` send through one checked path (`src/core/transfer/`: temporary name, size and md5, rename) and one ledger, whose entries now hold the local `mtime` and the remote `path`; `--to` / `--from` became `--remote`; the crash of `case upload --help` fixed |
| 13 | `plt-verify` | `case upload plt` / `case download plt` (the old word `binary` still works); `case check plt --verify --remote NAME` compares each binary PLT with its remote copy by size and md5, writes the ledger and exits 0 only when all are verified (`verify_plts()` in `src/core/transfer/verify.py`) |
| 18 | `plt-verify-chain` | `case check plt --verify` after the user's review: md5 by reading the copy back when the remote has no `md5sum`; PLTs only on the remote compared with the ledger's record (an emptied `binary/` is fine); steps in neither place listed; a broken PLT says how to make it again (`run post convert`, else `run post full`); a remote that is not set says so |
| 14 | `organise-verified` | Deleting along the chain (`core/chain.py`): `.out` on a verified ASCII PLT (`core/plt_ascii.py`), an ASCII PLT on a verified binary PLT, a binary PLT on a remote copy with the same md5 read at that moment (`--remote`); a missing link is passed over; a step with nothing to stand in is kept and reported, the others go. `--freq` for `--delete-ascii`. Left open: the queued-restart rule is left to `auto` (Phase 6) |
| 19 | `organise-review` | After the user's review of Phase 14: the ASCII check reads the real simPlt header and counts in blocks; `--all-out` checks each `.out` (it now does what the plain command does); `--freq` is accepted with `--delete-ascii` (the flag check had still refused it) |
| 15 | `auto-steps` | Refactor, no change in what `auto` prints or does: the plan carries `plan.steps` (`PlanStep`: target, kind, key, command, files); `decide()` and `report.build()` are split into one function per part; the report's command lines and `auto apply` both read the steps; `test_auto_steps.py` holds them together on every dummy case. `apply` still runs history, upload, post in that order with the uploads as one transfer; per-target order is Phase 17 |
| 16 | `auto-show-commands` | Every Action of `auto show` is a command, in the order `apply` takes them (`auto.md` §13.14): check, post, upload, deletes for PLT; the same for History, OUT, RST and Inputs. Waits and reasons are rows (`Waiting`, `Why`, `Delete`, `Thin`, `By hand`). New: `case upload history --live`. The check and delete steps are in `plan.steps` (kinds `check`, `delete`) but `apply` does not run them yet. Not done: `auto_flow.html` was left as it is (it draws the decisions, not the Action lines) |
| 35 | `out-no-verify` | `case organise out --no-verify`: deletes every `.out` in `--t1`/`--t2` without a PLT standing in; needs a range, lists the steps with no PLT (their field data is lost), asks first (`--yes`, `--dry-run`); `rst` refuses it and `auto` never passes it |
| 33 | `steady-rows` | `data check steady` offers `{case, t1}` (and `var` when several are checked) to the command after a `\|`: `data check steady \| data stats --func rms`; a variable with no steady start offers nothing and says so |
| 34 | `status-rows` | `auto status --only needs\|todo\|running\|all` offers `{case}` per case to the command after a `\|` (`auto.md` §13.19) |
| 36 | `plt-completion` | `case organise plt\|history` Tab offered only directories with the case from `use case:`; superseded by Phase 37 (the case is a flag, the first word is an action) |
| 37 | `command-levels` | `.claude/rules/command-design.md`; `case organise` takes `--case NAME`, never a word; flags typed in full; the values used are printed, typed or `use`; `auto` writes the new lines (§13.20) |
| 38 | `flag-rules` | Every parser `allow_abbrev=False`; a typed `--t1`/`--t2` displaces `use last:`/`time:` and says so; `--last` typed with `--t1`/`--t2` is refused |
| 39 | `case-flag-case` | `--case` for `case show`, `run`, `out`, `check *`, `status`, `upload`, `download`, `domain` |
| 40 | `other-flag-case` | `--case` for `data`, `plot`, `field`; `BaseCommand.run` refuses a stray word and names the flag |
| 41 | `names-as-flags` | `case create --name`, `remote ... --name`, `check`/`field check --file`, `template --output`, `def var --name --value`, `def time\|freq KIND --value` |
| 42 | `walk-test` | `test_scripts/test_command_rules.py` walks the whole parser tree and checks the command rules; `docs TOPIC` completes its topics |
| 43 | `run-flag-case` | `run`: `--case`, `--job`, `--script`, `--interval`, `--key`, `--name`, `--sbatch-args`; the modes stay words |
| 44 | `auto-flag-case` | `auto`: `--case NAME`, the target of `apply` stays a word (§13.21) |
| 8 | `auto-log` | `auto log` reads back the logs of `auto apply`; `auto status` is one line per case |
| 12 to 17 | | `auto` as a sequence of visible commands: `auto show` lists the exact commands `auto apply` runs, in order (Phases 13 to 16, 18, 19 and 17 in this table; Phase 12 is still open) |
| 17 | `auto-apply-targets` | `auto apply <target>`: history, plt, output, input, rst or all (§13.15) |
| 20 | `organise-out-rst` | `case organise out` and `rst` as subcommands of their own (§13.16) |
| 21 | `plot-archive` | `plot --archive N` |
| 22 | `organise-clean-select` | `case organise history clean 1,2,3`: clean a selection of archive runs |
| 23 | `plot-run` | `plot --run` |
| 24 | `help-and-carry` | Help examples; the carried `.casestatus.md` |
| 25 | | shellkit port: `version comment clear`, `\` continuation |
| 26 | `auto-post-window` | `auto show` no longer posts steps a finished post job was never given |
| 28 | `no-verify` | `case organise plt binary --no-verify`: delete whole binary PLTs without asking the remote |
| 29 | `auto-vtu` | `auto` cleans up the `.vtu` caches (§13.17) |
| 31 | `flag-vocabulary` | One flag vocabulary for `case`, `run` and `auto`: actions are words, `--yes`, one remote is the default (§13.18) |
| 30 | `unrecorded-remote-plt` | A remote PLT with no record is named as such; `case check plt --remote --adopt` records it from its header read over SFTP, no download (§13.23) |
| 32 | `pipe-rows` | Pipe rows between commands (shellkit 0.1.8): `data stats --func maxloc \| case download plt` |
| 12 | `check-remote` | `case check history --remote` and `case check out --remote` (a PLT column: ASCII here, binary here, or the verified copy on the remote; the rest "convert first"); `case check plt --remote` came with Phases 13 and 18 (`auto.md` §13.22) |
| 50 | `shell-completion` | Outer-shell completion scripts ask `main.py --complete` instead of holding command lists |
| 51 | `remove-config` | The unregistered `config template` command removed; `template` does the job |
| 52 | `tests-folder` | `test_scripts/` is `tests/`; `pyproject.toml` names it; test helpers are imported without a package prefix because another `tests` package sits in site-packages |
| 73 | `json-output` | `--json` for `case show`, `data show` and `field render`: one document on stdout, `{command, ok, cases}`, messages on stderr |
| 75 | `rename-caspian` | The tool is called Caspian: banner, version, help, web UI, installer and docs; `flexflow` stays as an alias; "FlexFlow" still names the solver |
| 74 | `remote-plt-list` | `case download plt --dry-run` (with `--json`) lists the PLTs a remote holds; `--time` fetches separate steps |
