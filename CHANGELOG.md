# FlexFlow Changelog

## Unreleased

- A watched case (`run main --watch`) gets `status_report.txt` after each `auto apply`: step,
  speed, time left, the follow-on job, disk quota and what needs you. It is copied to the remote.

- `simflow.config` is written through a temporary file, so a full disk cannot leave it empty.

- Downloads are written to a temporary name and renamed when complete, so a dropped connection
  leaves no half file under the real name.

- `auto apply`: a lock left by a run that is gone (its process, or its SLURM job) is taken over
  at once instead of after 12 hours, and closing the terminal releases it.

- postFlex.sh: an `rsync` that is stopped no longer leaves a half PLT under its real name on the
  remote (`--partial` removed). Cases made earlier keep their own postFlex.sh.

- `case upload` and `auto` no longer send a binary PLT that is cut short, so it cannot replace
  the good copy on the remote.

- `run main --watch` no longer lists the lines of older `mainFlex.sh` templates as lost: it says
  they are replaced and that history goes to `othd_files/archive/`. It lists, and asks about,
  only lines no template had.
- `tools/watch_check.sh`: a read-only report on watched cases, also written to a log.
- Needs `shellkit` 0.1.9: a session timeout that lands while the prompt is redrawing ends the
  shell cleanly instead of printing "Unhandled exception in event loop".
- With `--watch`, a follow-on job that does not run (the run is done, the last job failed, no
  progress, the quota) first does one last `auto apply all`, so the history of the last job is
  archived and uploaded. It deletes nothing after a failed or cancelled job. A `STOP` file
  still stops everything. The case state stays `done` for a finished run.
- `run main --watch --dependency` on a running or queued main job no longer warns that it
  starts from step 0, or lists restart sets above it.
- `run main --watch --watch-delete`: each watcher round also deletes the ASCII PLT, binary PLT
  and `.out` of the steps whose binary PLT has a verified copy on the remote, and thins the
  `.rst` (`keep_rst`, `keep_newest_rst`). Off unless asked, and off again after a submit without
  it.
- `auto apply --delete-run-files`: that delete stage by hand (try it with `--dry-run`).
- `case organise out --on-remote --remote NAME` (and `plt ascii --on-remote`): a PLT that is
  only on this machine does not let the `.out` or ASCII PLT of its step go.
- `auto show` and `auto apply` compare the inputs and case files with the remote's copies by
  md5, not only by size: a file edited without changing its size (`restartTsId`, `outFreq`) is
  now sent again. `auto show` lists it under `differs`.
- `mainFlex.sh` has a watcher, off unless `WATCH=1`: beside the solver it runs `auto apply all`
  for the case every few hours, deletes nothing, and ends when a `STOP` file is in the case.
- With `WATCH=1` the main job also submits a follow-on job (`--dependency=afterany`), which
  resumes from the newest whole `.rst` set. It does not run when the run is done, the last job
  failed or was cancelled, no step was gained, a `STOP` file is in the case, 10 follow-on jobs
  have run or the disk quota is at 95%.
- `run main --watch` turns both on for a case: its `mainFlex.sh` is rebuilt from the template
  with its own `#SBATCH` lines (the old one is kept as `mainFlex.sh.bak`). With
  `--dependency JOB_ID` it attaches a follow-on to a run already going, with `afterany`.
- `run main --watch --dependency JOB_ID` refuses an id that is not a main job of the case while
  the case has one, so a mistyped id cannot start a second run beside it.
- `auto apply` stopped by SIGTERM (a job out of walltime) removes its folder lock.
- `auto show`: PLTs whose copy on the remote has the same size and another md5 are one line,
  not one per step. It says which copy is the older one (from the times of the `.out`, the local
  PLT and the remote file) and, when the remote's is older, the `case upload plt` that replaces
  it. `case check plt --remote` shows the two times on its `differs` line.
- `auto show` no longer says restart uploads are up to date while a post job is running.
- `run check`: a `.vols` file is wanted only when `simflow.config` names one; InfiniBand
  warnings are not errors and a repeated message is listed once; `--verbose` is not
  suggested when it was used; a missing `binary/` is a warning, not an error.
- `auto show` suggests `auto apply all ...`; without a target `auto apply` does nothing.
- `auto`: steps of an earlier run that have `.out` here and no PLT anywhere are now
  reported and posted, before the newest run's. A restart used to hide them.

### 📋 `case download plt`: list the remote's PLTs, and fetch separate steps

- `--dry-run` lists what would be fetched (step, size, already here or not) and writes
  nothing; `--json` gives the list to another program.
- `--time 100,250,900` fetches those steps.

### 🌊 The tool is now called Caspian

The command is `caspian`; `flexflow` stays as an alias. Banners, help, the web UI and the
installer say Caspian. "FlexFlow" still means the solver. `~/.flexflow/` and the
`flexflow_env` conda environment keep their names. Run `./install.sh` again to get the
`caspian` command.

### 🧾 `--json` for `case show`, `data show` and `field render`

One JSON document on stdout, for other programs to read; messages go to stderr.

### ⚠️ Vorticity and `QCriterion` are now the true values

A FlexFlow PLT's `xVor`, `yVor`, `zVor` are sums over the elements at each node, and its
`QCriterion` is inflated the same way. They are corrected in `field render`, `extract`,
`convert` and `compute`.

- **Smaller numbers in your configs:** divide vorticity ranges by 8 on brick meshes and by
  24 on tetrahedral ones (a zoomed `xVor` range of ±200 on bricks becomes ±25), and pick
  `Q` levels again.
- **`wall_shear` tables written before are too large** (4 times on bricks, 12 on
  tetrahedra). Run `field compute wall_shear` again; `separation` refuses the old ones.
- Cached `.vtu` files are converted again. An older `.vtu` named with `--vtu` is refused
  where its vorticity or `QCriterion` would be drawn.

### 🪟 `field render`: see through weak flow, and round the wall

- `surface.fade_weak: [low, high]` fades a slice out where the colour variable is
  weak, so what is behind it shows, with soft edges.
- `surface.wall_gap: D` hides an isosurface nearer than `D` to the body, which
  uncovers a grooved wall.
- `surface.color` draws a surface in one plain colour, with no legend.

### 🥞 `field render layers`: several surfaces in one picture

- Slice + slice, slice + isosurface and isosurface + isosurface, any number, from the
  `layers:` list of a `--config` (`--write-template` writes one). Each layer has its own
  variable, colour range, crop and opacity; all are in one 3D scene.
- Works over a sweep, `-j` and `*`, holding one colour scale per layer.
  `field render colorbar` writes one legend per layer.

### 🧱 `field render`: a config key that is not read is refused

- A mistyped or unknown key in `--config` used to be passed over in silence; it
  now stops the run and names the nearest key.
- A `contour:` section given to `slice`, or `slice:` given to `iso`, was warned
  about and ignored; it is now refused. One file can no longer serve both modes
  with a section for each.
- Pictures are unchanged. Inside, `iso` and `slice` draw a list of one layer,
  ready for `field render layers`.

### 🌀 `field render slice`: streamlines in the cut plane

- A `streamlines:` section of the config draws the in-plane flow over the
  slice (`density`, `color`, `width`, `arrows`), for any plane normal, over a
  sweep and `*`. `relative_to_body: true` subtracts the velocity of
  `body.zone` first. Not for `iso`.

### 🟢 `field render slice`: the body as its cross-section (`body.trim: slice`)

- The body drawn beside a slice can be trimmed to the cut plane: its outline
  there is filled flat in `body.color` and cropped to `domain:`, grooves
  followed. Without it the body is its surface, which seen along its axis is a
  ring with a white middle. Not for `iso`.

### 📍 `data stats --func meanloc`: where a signal crosses its own mean

- For a signal that oscillates about an offset: `meanloc` finds the crossings of
  the window's mean (`--last`, `--t1`, `--t2`), ascending and descending, and
  the PLT closest to each, as `zeroloc` does for zero. The mean is printed, and
  `| case download plt` works with it.

### 🧭 `auto show`: one `.restarts` flag, and only for rows that are really odd

- The flag about restarts no history part starts at is one line for all rows
  (it was one per row), skips a row whose run a later run redid in full and a
  restart that lies inside a part (older runs merged into one file), and
  says why the others are odd and what to do: `.restarts` only ever gains
  lines, so a wrong one is deleted by hand (`case organise history clean`
  never rewrote it, as the old text said).

### 🔎 `field render` says why an iso or slice is empty

- A sweep line that said only `empty iso` now names the reason in brackets:
  `empty iso (the zone has no volume cells (a surface zone); an isosurface
  needs the volume zone, e.g. zone: FIELD)`, `(lambda2 -1 is outside [-0.4,
  7.2])`, `(no cells left after the domain and threshold crop)`, or for a
  slice `(the plane misses the mesh ...)`. A crop that takes every cell no
  longer fails the step.
- The first empty step also warns once, in full: `the isosurface of 'lambda2'
  at -1 is empty: lambda2 -1 is outside [-0.4, 7.2]. A value inside the
  range, such as --values -0.09 (its 1% percentile), draws something.`; for
  a surface zone it names `FIELD` instead.

### 🧹 `history clean`: a header written twice at the top is one header

- When two jobs opened the same `.oisd` before either wrote a step, the file
  begins with the header twice (`nOsfs 1`, `nOsfs 1`). It no longer counts as
  a different header from the other runs, so the oisd history joins again.

### 🧹 `history clean` says which runs have different headers

- "runs have different headers" now lists the runs of each header, the first
  line where an older group differs from the newest, and the command that
  cleans only the runs that belong together (`case organise history clean
  5-6 --case X`).

### 🧹 `history clean` reads a file two jobs wrote at once

- When two jobs of one case wrote the same `.othd`/`.oisd` (a step twice, a
  step going back by a few), `case organise history clean` no longer reads it
  as a restart, which dropped a step and kept the shorter-lived job's blocks.
  It keeps one block per step, from the job that ran furthest, and names the
  left-out blocks and their steps; `verify` says the archive has a second
  writer. The header the second job writes again when it opens the file is
  not read as part of the first job's last block (it made `clean` refuse the
  file: "unusual layout"). A restart far back is still a restart. The restart and PLT files of
  the shared steps may be mixed: the clean only reports that.

### ⚠️ `auto show` warns about two main jobs in one case

- Two main jobs running in one case is a "needs you" item with the job ids,
  `scancel` and the history check to run afterwards. A queued job beside a
  running one is a note (it may be chained with `--dependency`). `auto` itself
  never submits a main job.

### ⚠️ `run sq` warns about two main jobs in one case

- When a case has more than one main job queued or running (also ones
  submitted outside the program), `run sq` and `run sq watch` end the table
  with `2 main jobs in one case CS1: 11 (RUNNING), 12 (PENDING)`. A job
  chained with a dependency waits and is not counted.

### 🚫 `run main` does not submit a second main job

- When a main job of the case is queued or running, `run main` says which
  (id and state) and submits nothing, before it changes `simflow.config` or
  the script. Two jobs write the same history and restart files and mix them.
  `--dependency` still chains a job after the running one; `--dry-run` only
  warns. If the queue cannot be read it says so and goes on.

### 📅 `case status update --since` declares a reset nobody recorded

- `case status update --since '2026-12-02 09:30'` says when the case was
  computed again from step 0. It is kept in `.casestatus.md` (`run_since:`,
  logged too). `auto show` then treats restart sets and PLTs, here and on the
  remote, written before that time as the earlier run's, also for steps below
  the restart step, and lists them as an old run instead of present. A restart
  later is judged on its own, as before.

### 🔁 `auto show` names the step to restart from, also while a post job runs

- A stopped run is offered `run main restart --case C --time N`, N being the
  newest complete restart set of the run itself. This also appears while a
  post job is running, with a note to submit the restart after that job ends
  (the main job archives the run directory's output first). When
  `restartTsId` in `simflow.config` is a different step, the line says what it
  is now.

### 🛑 `run main` lists the restart sets above its start step

- Before it submits, `run main` finds the restart sets above the step the run
  starts from (`reset` is step 0, `restart --time N` is N, a plain submit
  follows `simflow.config`). The run computes those steps again, and until it
  does they look like the newest sets. It lists them with their size and asks
  whether to delete them (`y`, `N` keeps, `a` aborts). `--delete-above` answers
  yes; `--dry-run` only lists. Nothing is deleted while a main job of the case
  is queued or running.
- A restart from a step below the newest complete set says so and names the
  command to continue from that set.

### 🧹 `auto show` tells the files of an earlier run from the current one

- A restart set or a PLT (here or on the remote) above the step the run
  started from, written before the run began, is the earlier run's. It is not
  counted as the newest set, not trusted as a PLT, and `auto` lists it as an
  old run. This holds after the job ends, when the live history is gone, and
  after a restart from step 0, which had no restart step to compare with.

### 📥 The download bar names the file being fetched

- `case download` says which file is coming (`Fetching <file> (3/41)`; a whole
  directory names the file without a count), and `--files` has a bar now.
- The byte count of a whole-directory download no longer drops a finished file
  when the next one is as large or larger.

### 📤 The upload bar names the file being sent

- `case upload` (`plt`, `rst`, `input`, whole directories, `--files`) now says
  `Sending <file> (3/41)` while the file goes, where it named it only once it
  was sent, and the bar moves with the bytes of each file. History uploads
  name the file and place too.

### 🐛 `field render` frames a sweep on the domain box

- The camera was fitted to whatever was in the scene, so the frames of one
  sweep changed with the isosurface (zoomed in at step 250, pulled back at
  step 4450) though `domain:` was the same. It now frames the box wherever
  an end (`xmin` .. `zmax`) is set and the data only for an end left null, so
  a sweep with all six set has one frame throughout. With none set it is as
  before. The run prints `frame: ...` once. See
  `docs/architecture/render_frame.md`.

### 🐛 `field compute separation` follows the step range

- It reduced every `wall_shear` table in the case, whatever `t1`, `t2` or
  `freq` said (461 tables for a 5000-5500 window). It now keeps what
  `--timestep`, `--t1`/`--t2` and `--freq` pick, as the other `field compute`
  quantities do, says how many of how many it reduces, and refuses an empty
  range. Tables of an earlier run left in the output directory are named in a
  warning, not deleted.

### 🧹 The tests are in `tests/`

- `test_scripts/` is now `tests/`; run `python3 -m pytest -q` (a
  `pyproject.toml` names the folder) or `python3 -m pytest tests -q`.

### 🧹 The unused `config` command is removed

- `src/commands/config/` (`config template`) was never registered, so it could
  not be run; `template` does the same job.

### 🧹 Tab completion in bash, zsh and fish no longer goes stale

- The completion scripts `install` writes held a hand-kept list of commands,
  including ones removed long ago (`info`, `new`, `preview`, `statistics`,
  `config`). They now ask the program (`main.py --complete LINE`), so
  `ff case organise <TAB>` offers what the interactive shell offers. Run the
  installer's completion step again to get the new script.

### 🧹 `auto apply --delete` runs the commands `auto show` lists

- The delete stage no longer has code of its own: it runs the `case organise
  plt ascii|binary`, `out`, `rst` and `vtu` commands of the plan, in order, as
  you would, after its one question. What it says it will delete is what a dry
  run of each command lists. So a copy accepted by hand is accepted by `auto`,
  and the other way round. A case with a remote copy of another md5 is now
  held as a whole (the dry run finds it), not only its own steps.
- `case organise vtu --age-hours N` leaves a `.vtu` modified in the last N
  hours (`auto` passes 24).

### 🛡️ `case organise` keeps a step whose remote copy has another md5

- With `--remote`, when a local binary PLT and its copy on the remote have
  the same size and another md5, one of them is damaged and nothing says
  which. `case organise plt ascii` now keeps that step's ASCII PLT (it used
  to go on the strength of the whole local binary PLT), and says why.

### 🧹 `case organise` writes down what it deleted

- After `case organise out`, `rst`, `plt` or `vtu` deletes files, the case's
  `.casestatus.md` gets a line (`case organise out deleted: 5 .out; 2.1GB
  freed`), and a binary PLT deleted with `--remote` is marked deleted in the
  ledger, so its copy on the remote stands in for it later. A copy on the
  remote that has the same size and another md5 is marked in the ledger, and
  `auto show` then puts the case under *needs you*. First of five steps to
  have `auto apply --delete` use these commands instead of its own code.

### 🔎 `auto` reads a post job's steps from its slurm output

- When `.casestatus.md` has no "post job N started: steps a..b" line, `auto`
  now reads the window from the `Start Time` and `End Time` lines at the top
  of `slurm-N.out`. A post job given steps up to 6460 is no longer blamed for
  the PLTs of `.out` that were written after 6460, while it ran.

### 🔎 `auto` no longer plans a deletion that `case organise out` would refuse

- A PLT that is only on the remote, with no record that it was checked (put
  there by hand), does not stand in for its `.out`. `auto show` used to plan
  `case organise out` for those steps anyway; now it leaves them out and says,
  under *needs you*, to run `case check plt --remote ... --adopt` for that
  range. `auto` still adopts nothing itself.

### 🔎 `case check plt` knows a conversion is running

- While a `run post` job of the case is pending or running, a 0-byte PLT in
  `binary/` is shown as "being converted", not "empty", and does not fail the
  check. `simPlt2Bin` makes each file empty first and fills it when that file
  is done. Without SLURM, or when the queue cannot be read, nothing changes.

### 📚 Installed documentation

- The installer now copies non-markdown documentation assets, including HTML
  flowcharts and SVG diagrams.
- Links to markdown pages in converted documentation now point to their
  installed HTML equivalents.
- The multi-case template no longer points at an ignored example file.
- Added development notes for running tests and using the dummy-case, fake
  SLURM and HPC probe tools.
- Updated the next-session notes to reference the current architecture
  documentation paths.

### 🖥️ Web UI: the command window

- A read-only log under the plot area (click "Log" to open it) shows what the
  server is doing: a case being read, maps being written, a request that
  failed. A "working" spinner shows when a request takes more than 300 ms.
  `GET /api/log?since=N` serves it; nothing can be sent in.

### 🔎 PLTs only on the remote, not recorded

- `case organise out`, `plt` and `auto show` now say "on the remote, not
  recorded" for a step whose PLT is on the remote with no ledger record,
  instead of "no PLT yet", and tell how to make it count: bring it back with
  `case download plt`, then `case check plt --remote` records what it verifies.
- `case check plt --remote --adopt [--t1 A --t2 B]` records the PLTs that are
  only on the remote with no record, without downloading them: the header is
  read over SFTP (whole), the remote write time must be after the newest
  `.out` of that step here, the md5 is taken on the remote. Adopted copies
  then stand in for their `.out` in `case organise out`. It does not prove the
  data equals the file it was made from. `auto` never adopts.
- The "not newer than its .out" message gives both times and the likely cause
  (a restart wrote the `.out` again).

### 🔎 `case check history|out --remote`

- `case check history --remote [NAME]` compares each history file with its copy
  on the remote, by size and md5 read now: identical, differs, not on the remote,
  or only on the remote (`archive/` pruned here?). `--archive`, `--cleaned` and
  `--compiled` pick the groups as before. Read-only.
- `case check out --remote [NAME]` adds a PLT column: what stands in for each
  `.out` (its ASCII PLT here, its binary PLT here, or its verified copy on the
  remote), as `case organise out` judges it. The steps with none are listed as
  "convert first" with the `run post full` that makes them; the remote is asked
  only for a step with no good PLT here. Without `--remote` nothing changes.

### 🧪 One test walks every command

`test_scripts/test_command_rules.py` checks `.claude/rules/command-design.md` over
the whole parser tree (levels, words and values, `--case`, stray words, completion at
every position), so a command added later that breaks a rule fails. `docs TOPIC` now
completes its topics.

### ⚠️ `auto`: the case is `--case NAME`, never a word

Phase 44, the last command to follow the rule. Breaking, no aliases; the old
form is refused and the message says `--case`:

| Before | Now |
|---|---|
| `auto show C`, `auto commands C`, `auto status C`, `auto log C` | `auto show --case C` (also `commands`, `status`, `log`) |
| `auto show '*'` | `auto show --case '*'` |
| `auto apply plt C --remote R` | `auto apply plt --case C --remote R` |

The target of `auto apply` stays a word. With the case from `use case:` nothing
changes.

### ⚠️ `run`: the case, the job and the script are flags

Phase 43. The modes stay words. Breaking, no aliases; the old form is refused
and the message names the flag:

| Before | Now |
|---|---|
| `run check mesh CS1`, `run pre CS1`, `run main CS1` | `run check mesh --case CS1`, `run pre --case CS1`, `run main --case CS1` |
| `run main restart CS1 --time 5000` | `run main restart --case CS1 --time 5000` |
| `run post full CS1 --t1 0` | `run post full --case CS1 --t1 0` |
| `run list log CS1` | `run list log --case CS1` |
| `run sq 1258586`, `run sq watch 5`, `run sq find KEY` | `run sq --job 1258586`, `run sq watch --interval 5`, `run sq find --key KEY` |
| `run sc 1258586`, `run sc postCS1` | `run sc --job 1258586`, `run sc --name postCS1` |
| `run sb post.sh --dependency=afterok:1` | `run sb --script post.sh --sbatch-args='--dependency=afterok:1'` |

`auto show` and `auto commands` write `run post MODE --case C ...` and
`run main restart --case C --time T`.

### ⚠️ Names, values and files are flags

Phase 41. Breaking, no aliases; a value typed as a word is refused and the
message names the flag:

| Before | Now |
|---|---|
| `case create CS9 --ref-case R` | `case create --name CS9 --ref-case R` |
| `remote add hpc1 --user U` (also `modify`, `delete`, `set-path`) | `remote add --name hpc1 --user U` |
| `check riser.othd` | `check --file riser.othd` |
| `field check snap.vtu` | `field check --file snap.vtu` |
| `template plot single my.yaml` (also `case`) | `template plot single --output my.yaml` |
| `template script main CASE` | `template script main --case CASE` |
| `def var DIA 2.0` | `def var --name DIA --value 2.0` |
| `def time maxTime 7000`, `def freq out 50` | `def time maxTime --value 7000`, `def freq out --value 50` |

`def var|time|freq` take `--case` (also `-c`) from `use case:` like the other
commands. `docs TOPIC` and the type words (`single`, `main`, `maxTime`, `out`)
stay words.

### ⚠️ `data`, `plot` and `field`: the case is `--case NAME`, never a word

Phase 40, the same rule as `case`. Breaking, no aliases; a case typed as a word
is refused and the message says `--case NAME`:

| Before | Now |
|---|---|
| `data stats CS1 --var dy`, `data show/table/check steady` | `data stats --case CS1 --var dy` |
| `plot CS1 --var dy` | `plot --case CS1 --var dy` |
| `field render iso CS1`, `compute force CS1`, `info`, `extract`, `convert` | `field render iso --case CS1` |
| `data stats * --func maxloc \| case download plt` | `data stats --case * --func maxloc \| case download plt` |

With the case from `use case:` nothing changes. `field convert` now takes the
`use case:` case like the others.

### ⚠️ The other `case` commands: the case is `--case NAME`, never a word

Phase 39, the same rule as `case organise`. Breaking, no aliases; the old form
is refused and the message says what to type:

| Before | Now |
|---|---|
| `case show CS1`, `run`, `out` | `case show --case CS1` (also `run`, `out`) |
| `case check plt CS1 --remote R` | `case check plt --case CS1 --remote R` (also `run`, `history`, `config`, `def`, `out`, `data`, `all`) |
| `case upload plt CS1 --t1 5`, `download rst CS1` | `case upload plt --case CS1 --t1 5` |
| `case upload CS1 --files ...` | `case upload --case CS1 --files ...` |
| `case status CS1`, `case status update CS1` | `case status --case CS1`, `case status update --case CS1` |
| `case domain body CS1 --init` | `case domain body --init --case CS1` |

With the case from `use case:` nothing changes. `auto show`, `auto commands`
and the hints `field compute` prints write the new form. Completion: the words
(`plt`, `rst`, `update`, `body`, ...) now complete straight after the command.

### 🛡️ Flags are typed in full, and a typed flag displaces `use` values

Rules 4 and 6 of `.claude/rules/command-design.md`, for every command (Phase 38).

- **No abbreviations, anywhere.** `--no-ver` for `--no-verify`, `--dry` for
  `--dry-run` and the like are refused (`unrecognized arguments`). Tab fills in
  the full flag.
- **A typed `--t1` or `--t2` makes a `use last:N` ignored**, and a typed `--t1`
  or `--t2` makes a `use time:S` fill neither end; each says so
  (`last: 1000 (use) ignored: --t1 typed`).
- **Breaking:** typing `--last` together with `--t1` or `--t2` is refused
  (`data table|stats|check steady`, `plot`). One of them can still come from
  `use`: `use t1:5000` and a typed `--last 1000` cuts that window.

### ⚠️ `case organise`: the case is `--case NAME`, never a word

The rules for every command are in `.claude/rules/command-design.md`;
`case organise` is the first to follow them (Phase 37). Breaking, no aliases:

| Before | Now |
|---|---|
| `case organise history CS1 update clean` | `case organise history update clean --case CS1` |
| `case organise plt CS1 binary --t1 0` | `case organise plt binary --case CS1 --t1 0` |
| `case organise out CS1`, `rst`, `vtu` | `case organise out --case CS1` (also `rst`, `vtu`) |
| a shortened flag (`--no-ver`) | refused: flags are typed in full |

- With the case from `use case:` nothing changes except that `update` and
  `ascii` now complete straight after `history` and `plt`.
- Before it asks, each run prints the values it uses, each tagged `(typed)` or
  `(use)`: `Values used: case CS1 (use) · t1 9850 (typed)`. Over `--case *`
  each case has its own line and its own question.
- No case given says what to type, instead of showing the help.
- `auto show` and `auto commands` write the new form.
- The messages of `history verify` say `run clean` / `run compile`, not the old
  flags.

### 🐛 Tab completion of `case organise plt` and `history`

- With the case set by `use case:`, `case organise plt <Tab>` offered only
  directories and `plt a<Tab>` nothing, because the first word is read as an
  action. It now offers `ascii` / `binary` (and `update`, `clean`, ... for
  `history`) beside the case directories. After a typed case it worked already.

### 🗑️ `case organise out --no-verify`

- Deletes every `.out` in `--t1`/`--t2` without a PLT standing in for it, for
  steps you do not want to convert. It needs a range, lists the steps that
  have no PLT (their field data is lost), asks for confirmation (`--yes`
  skips it, `--dry-run` lists) and is never passed by `auto`.

### 🔗 Pipe rows between commands

- `data stats --func maxloc` (also `minloc`, `zeroloc`) now offers the PLT it
  chose, per case, to the command after a `|`, which runs once per case with
  `case` and `time` set from it:
  `use case:* last:1000 node:25 var:dy; data stats --func maxloc | case
  download plt`. Needs shellkit 0.1.8; a `|` into `grep` and the like is
  unchanged.
- `data check steady` offers the tsId from which the rest of the window is
  steady, per case, as `t1` (with `var` when several variables are checked), so
  the next command works on the settled part:
  `use case:* node:25 var:dy; data check steady | data stats --func rms,std`.
  A variable with no steady start offers nothing, and it is said.
- `auto status --only needs|todo|running|all` (default `all`) offers the cases
  it picks to the command after a `|`, which runs once per case:
  `auto status * --only needs | case show`,
  `auto status * --only todo | auto apply plt`. The table and the exit code are
  as before; `auto apply` still asks per case unless `--yes`.

### ⚠️ `case organise`: `--yes`, and `vtu` asks and deletes

Breaking (the old forms are gone, no aliases):

| Before | Now |
|---|---|
| `--no-confirm` (organise) | `--yes` (also `-y`) |
| `case organise vtu` (listed only) and `vtu --clean` (deleted) | `case organise vtu` lists, asks and deletes; `--dry-run` only lists |
| `vtu --keep-orphans` | the default: a `.vtu` with no `.plt` is kept; `--orphans` deletes it too |
| `organise plt CASE --delete-ascii --delete-binary` | `organise plt CASE ascii binary` |
| `organise history CASE --update --clean 1,3 --compile --verify --prune` | `organise history CASE update clean 1,3 compile verify prune` |
| `case check plt CASE --verify --remote NAME` | `case check plt CASE --remote [NAME]` |

`--examples` is gone from every `case` command (show, create, run, organise and
its subcommands, upload, download): `-h` prints the help and then its examples.
The `organise` subcommands share one definition of `--log`, `-y/--yes`,
`--dry-run`, `-v` and `-h`.

Giving `case check plt --remote` is what asks for the comparison with the remote (a leftover
`use remote:` does not turn it on); with no NAME it is the `use remote:`
context, else the only remote `.cases.yml` lists.

The actions run in the order the command has always run them (`update`,
`clean`, `compile`, `verify`, `prune`), whatever order they are typed in. With
`use case:` set, the case may be left out (`organise plt binary`). The old
flags are refused.

`vtu --leftovers` stays. `auto`'s commands follow (`case organise vtu CASE
--leftovers`).

### 🌐 The only remote is the default

- When a folder's `.cases.yml` lists exactly one remote, `case check plt`,
  `case organise out/plt` and `auto` use it without `--remote` or `use
  remote:`; `case check plt --remote` says "Using remote: NAME (the only one in
  .cases.yml)". With two or more, none is chosen for you (the error says so).
- Fixed: `auto init --vtu-cache delete` wrote an `auto:` key `.cases.yml`
  refused to read back.

### 🗑️ `case organise plt binary --no-verify`

- `--no-verify` does not ask the remote: the binary PLT files that are whole
  here are deleted whether or not a copy is there. For a machine that is not
  the server. It says so, a file cut short is still kept, and the usual
  confirmation is asked (`--yes` skips it). Without it nothing changes:
  no remote, nothing deleted; the error now names the flag. `auto` never
  passes it, and `--delete-ascii` and `out` do not take it (nothing else would
  stand in for what they delete).


### 🧹 `auto` and the `.vtu` caches

- `auto show` counts the `.vtu` files `field render` leaves in `binary/` (the
  PLT section's `VTU` row), and `auto apply --delete` clears a killed render's
  leftovers (`.partial`, `.deriving`) once a day old. The caches whose PLT is
  here go too with `auto.vtu_cache: delete` (`auto init --vtu-cache delete`;
  the default is `keep`); a cache whose PLT is gone is never deleted.
- `case organise vtu --clean` takes `--leftovers` (only the killed render's
  files) and `--keep-orphans` (leave the ones with no PLT).

### 📋 `auto status`

- The `job` column names the job (`main 1234695 pending`, not `main pending`),
  and a footer counts the cases, those with something to do and those that
  need you, as `auto show` does.

### 🐛 `auto show`: a queued restart and the restart sets above it

- With a restart queued from step T, the sets above T belong to the earlier run
  (the queued job computes those steps again). `Complete` no longer names one of
  them as the newest, they are listed on an `Old run` row, and `keep_newest_rst`
  no longer counts them: the newest sets kept are the newest at or below T. So
  one more set at or below T stays, where an earlier run's set used to take its
  place; nothing is deleted that was not before.

### 📜 `auto log`

- `auto log` reads back what `auto apply` did: the newest run's log in
  `auto_logs/`, one line per action, failures in red, exit status 1 when a step
  failed. `auto log C1` keeps one case's lines (and the run's own start and
  end); `auto log --list` shows every run on one line (when, cases, steps,
  failed, the command, and a note when a run has no end line); `auto log --log
  2` reads the second newest. From inside a case it reads the folder above.

### 🐚 Shell: `version comment clear` and `\` continuation (shellkit v0.1.7)

- `version comment clear` clears every comment, after asking (`--yes` does
  not ask); `version comment clear 2 4` clears those numbers and says so for a
  number that is not there. `version comment --remove N` is as before. The
  comment text `clear` alone can no longer be saved.
- In the shell, a line ending in `\` goes on at the next line (a `…` marks it),
  as in bash: the lines join into one command, which is one history entry.
  Two backslashes at the end are an escaped backslash and run as usual.
- `requirements.txt` pins shellkit v0.1.7.

### 🐛 `auto show` and a post job that ended while the run went on

- When a post job ended COMPLETED while the main job was still writing `.out`,
  and its log has no `started: steps a..b` line, `auto` read what the job was
  given only from `binary/`, which is empty once the PLTs are uploaded. It then
  said the `.out` written meanwhile should have been converted and suggested no
  `run post`. It now also counts the PLTs on the remote written while the job
  ran, so those steps get their `run post` command.

### 🐛 Upload to a case the remote does not have

- `case upload` of a case whose folder is not on the remote (its own upload
  failed, or carried nothing) no longer prints `.casestatus.md not carried: …
  [Errno 2] No such file`. One line says the case is not on the remote yet and
  that the notes and `.restarts` were left; upload the case first.

### 📖 Help examples start with the command

- The usage lines and examples in every `--help` / `--examples` text, and in
  `docs/`, no longer start with `flexflow `: in the shell you type `case show
  C1`, not `flexflow case show C1`. The old `flexflow new ...` examples of
  `case create` now read `case create ...`. `flexflow --completion` and
  `flexflow --help`, run from bash, keep the name.

### 📈 `plot --run`

- `plot --var dy --run` reads the `.othd` / `.oisd` in the case's run directory
  (`dir:` of `simflow.config`) instead of the history: what a job is writing
  now, before `case organise history --update` archives it. A last step that is
  still being written is left out with a warning; the job's file is not
  touched. `--run` and `--archive` cannot be given together.

### 🧹 `case organise history --clean RUNS`

- `--clean 1,2,6` (also `1-3`, `1,3-5`; ascending only) cleans only those runs
  of `archive/` and makes `cleaned/` hold exactly them, renamed `riser1..N` in
  the order given (`cleaned/riser3` is made from `archive/riser6`). Files
  `cleaned/` held before are removed after a question that lists them;
  `archive/` is never changed. For abandoned runs that must not count.
- `cleaned/.runs.json` records which archive run each cleaned file came from
  and which runs were left out. `--compile`, `--verify` and the readers
  (`plot`, `data`, `case check`) follow it; a job archived afterwards is read
  as a new run.
- `--prune` refuses while that record stands. A plain `--clean` asks, cleans
  every run and removes the record.

### 📈 `plot --archive`

- `plot --var tty --archive 6` reads only `archive/riser6` of the othd and
  oisd files; `--archive 1,3` or `--archive 2-4` joins those runs in order
  (ascending only; the later run wins a step both wrote); a bare `--archive`
  is every archived run. Without it `plot` reads the whole history as before.
  To tell a spike in the solver's files from one made by the compile.

### 🗑 `auto apply --delete`: the delete stage

- `auto apply --delete` (or `--only delete`) deletes local files whose copy on
  the remote passes an md5 check made at that moment: the ASCII PLT, the binary
  PLT and the `.out` of a step, in the order `history → upload → delete → post`.
  A plain `auto apply` still deletes nothing.
- Restart sets off the `auto.keep_rst` grid are deleted without a copy; the
  question says so, with the number of sets and their size.
- Each file is checked again right before it goes; one that fails is left and
  reported. A case that needs you, has a post job in the queue, or whose queue
  or remote could not be read gets no deletion. A copy whose md5 differs puts
  the case under *needs you*. Every file is a line in the run log, and the case
  gets one line in `.casestatus.md`.
- `auto show` and `auto commands` still list the delete commands for you to
  run by hand; the `By hand` row now says `auto apply --delete` does it with
  the md5 check made right before each file goes. A case that needs you shows
  "Deleting: none".
- With a target (`auto apply plt --delete`) only that target's files go: `plt`
  the ASCII and binary PLTs, `output` the `.out`, `rst` the restart sets.

### 🧹 `case organise out` and `case organise rst`

- `case organise output` is split in two: `out` deletes the `.out` files a
  whole, newer PLT stands in for; `rst` thins the `.rst` (`--keep-freq`,
  `--keep-newest`). The `output` word and its `--all-out` / `--keep-out`
  flags are gone.
- `auto show`, `auto commands` and the web flowchart print the new commands.
  The `.out` delete command no longer depends on `auto.keep_rst`.

### ▶ `auto apply <target>`

- `auto apply` now takes a target: `history`, `plt`, `output`, `input`, `rst`
  or `all` (`auto apply plt BR0SG0U1P0 --remote cloud --dry-run`). Each runs
  only the steps `auto show` lists for that part of the case. With no target
  it does nothing and lists the targets.
- `--only` still works and means `all` limited to those steps; it is
  deprecated.
- `--dry-run` also lists the check and delete commands as `not run by apply`
  (the delete ones run with `--delete`, see below).

### 📋 `auto show`: every Action is a command

- The Action list of each section is now only commands, in the order `auto
  apply` takes them, so you can read what it will do and run any of them
  yourself. For PLT files: `case check plt --verify`, `run post`, `case
  upload plt`, `case organise plt --delete-ascii`, `case organise plt
  --delete-binary`. The same for History, OUT files, RST files and Inputs.
- The sentences are gone from Action (`auto apply: delete ... [not built
  yet; by hand: ...]`, `wait: ...`). What is not a command is a row:
  `Waiting`, `Why`, `Delete`, `Thin`, `Live copy`, `By hand`.
- `auto commands` prints the same list; the waits and notes are comments.
- **`case upload history --live`** sends the run directory's `.othd`/`.oisd`
  while a job is still writing them, as a snapshot. It is the command behind
  the "copy of the live history" that `auto apply` already made.
- `auto apply` runs no delete command unless `--delete` is given; the `By
  hand` row says so.

### 🔗 `case organise plt` and `output`: deleting along the chain

A file is now deleted only when the next form of the same data stands in for
it: `.out` → ASCII PLT → binary PLT → the copy on the remote.

- **`case organise plt --delete-binary` is no longer unconditional.** It
  deletes a PLT of `binary/` only when its copy on the remote has the same
  size and md5, both read at that moment. It needs `--remote NAME` (or `use
  remote:NAME`). A file with a missing or different copy, or cut short
  locally, is kept and listed; when the remote cannot be asked, nothing is
  deleted.
- **`--delete-ascii`** deletes an ASCII PLT when its binary PLT is whole and
  written after it (before: only "newer", not checked for being whole), or,
  when `binary/` no longer holds it, when the remote holds its verified
  copy. `--freq N` now applies to it too.
- **`case organise output`** lets a `.out` go on a whole, newer ASCII PLT
  (before: only on a binary PLT), else on the binary PLT, else on its
  verified remote copy (`--remote`).
- An ASCII PLT is checked by counting each zone's data lines against the
  node and element counts in its header. A file that cannot be counted is
  not called whole.
- When one step of a range has nothing to stand in for it, that step is kept
  and reported and the others are deleted.
- `auto show` prints the `--delete-binary` command with `--remote`.
- **`case organise output --all-out` checks too.** It no longer deletes a
  `.out` with nothing to stand in for it; it now does what the plain command
  does.
- The ASCII check reads the header simPlt writes (`NODES = N, ELEMENTS=E,
  DATAPACKING=POINT`) and counts in blocks: a 371 MB file in about a second.

### 🔍 `case check plt --verify` and `case upload plt`

- **`case check plt <case> --verify --remote NAME`** compares each binary
  PLT in `binary/` with its copy on the remote, by size and md5 read now on
  both sides. It lists what is verified, what differs, what is not on the
  remote, what is broken locally and what is only on the remote; `--t1`,
  `--t2` and `--freq` pick the steps, `-v` prints a line per file. Verified
  files go in `auto_logs/ledger.json`; a file that is not verified is taken
  out of it.
  - A remote without `md5sum` has each copy read back and hashed here, so a
    binary PLT is always verified by md5.
  - A local PLT that is empty or cut short is never verified (its copy is
    the same broken file); the command says how to make it again: `run post
    convert` from its ASCII PLT, else `run post full` from its `.out`.
  - A PLT only on the remote (deleted here to save space) is compared with
    the ledger's record of it. An emptied `binary/` is not a failure.
  - With `--t1`, `--t2` and `--freq` together, the steps of the series in
    neither place are listed.
  - The exit code is 0 when nothing is wrong. A folder whose `.cases.yml`
    has no entry for the remote is told the remote and its path are not set.
- **`case upload plt` and `case download plt`** are the new names of
  `case upload binary` and `case download binary`. `binary` still works;
  help, completion and the commands `auto show` prints use `plt`.

### ✅ `case upload`: every file checked, as `auto apply` does

- `case upload` (`binary`, `rst`, `history`, `input`, `--files`, a whole
  folder) now sends each file to a temporary name (`.<name>.part`), compares
  it with the local file by size and md5, and only then renames it. A copy
  that differs or was cut short is removed and the upload stops with an
  error; an older copy under the real name is left as it was. Before, a file
  was written straight to its real name and not compared.
- A remote without `md5sum` is compared by size only; the upload ends with
  `Checked on the remote: N by md5, M by size only`.
- Each checked file is written to `<folder of cases>/auto_logs/ledger.json`,
  the record `auto` keeps. An entry now also holds when the local file was
  written (`mtime`) and where the copy is on the remote (`path`).
- **`case upload --to` and `case download --from` are now `--remote`**, the
  name `run post` and `auto` already use. The old names are gone.
- Fixed: `case upload --help` and `case download --help` stopped with
  `name 'NAME' is not defined` instead of printing the help.
- For developers: the remote access and the ledger moved from
  `src/core/auto/` to `src/core/transfer/` (`cloud.py`, `ledger.py`);
  `send_checked()` is the one way a file is sent.

### ❓ `case organise history`: --clean and --compile ask first

- `--clean` shows which cleaned files it will write or remove and asks once
  per type (OTHD, OISD); `--compile` asks before it replaces the compiled
  file. A "no" (or no answer) changes nothing, `.restarts` included.
  `--no-confirm` skips the questions. Nothing is asked when everything is
  already up to date. The stronger warning for a cleaned file that is the
  only copy of its run stays.
- `auto apply` passes `--no-confirm` (it asks once itself), as before.

### 🔎 `auto show`: runs that a later run rewrites

- An archive run that a later run rewrites from its first step on (BR0SG0U6P0:
  run 2, steps 1401–2413, wiped out by run 3 from 1401) gets no cleaned file
  from `case organise history --clean`, which also removes an old one. `auto`
  no longer asks for `--clean` again and again for it ("not yet: 2"); the
  Cleaned row says "none for 2 (rewritten by a later run)".
- Flag when the OTHD and OISD archives hold different run numbers (othd runs
  1–8 against oisd runs 1–7 there), because run N of one is then not run N of
  the other. `auto` only reports it; renaming archive parts is yours to do.

### 🔁 `run main restart [case] --time TSID`

- The step is now given with `--time`: `run main restart BR0SG0U5P0 --time 8150`
  sets `restartTsId = 8150`, `restartFlag = 1` and submits.
- Without `--time`, `run main restart BR0SG0U5P0` resumes from the last
  written (unnumbered) .rst file: `restartTsId` is commented out and
  `restartFlag = 1`.
- Both forms say what they will change and ask once (`-y`/`--yes` skips the
  question; no answer counts as no). `--dry-run` shows the plan only.
- The old `run main restart 5000 [case]` is refused with a message naming the
  new form. `--time` outside `restart` is refused.
- `run main --help`, `RUN_COMMANDS.md`, the web flowchart and the `auto show`
  prompt/State action (`run main restart BR0SG0U5P0 --time 8150`) use the new
  form.

### 🔎 `auto apply --dry-run`: says what it overwrites

- The upload line for binary PLTs now says when some replace files on the
  remote from before a restart ("replaces 3 on the remote (5745–5755, from
  before the restart)"), as the restart-set line already did.
- A case that stopped short with nothing queued (TIMEOUT or cancelled) now
  names the command: "Queue a restart with `run main restart 5000`?", using
  the newest complete restart set not above the stop and not from an earlier
  run. A set cut short by the stop is not used; with no complete set the
  prompt keeps `<tsId>`. `auto` still never queues the job. The command also
  appears as the State action (`run main restart 8150 BR0SG0U5P0`). It is
  offered too when sacct no longer lists the main job, as long as a complete
  restart set exists (BR0SG0U5P0: stopped at 8183, set 8150). A FAILED main
  job still gets only the "find the cause first" note.
- `auto show`: the local old-run row is labelled "Old here" (it was a second
  "Old run"), and "predate" agrees with one step ("predates").

### 🔎 `auto show`: fourth round of real cases

- A restart recorded in `.restarts` that no `othd_files` part starts at
  (e.g. after 900, first step 901, while the parts start at 1 and 4951) is
  flagged under "Worth a look".
- Deletions that `auto apply` cannot do yet now name the command that does
  the same by hand: `case organise output --keep-out --keep-freq N
  --keep-newest M --t1 .. --t2 ..` for the `.rst` thinning (no `.out`
  touched), `--all-out` for `.out` whose PLT is on the remote (one command
  per run of steps, so no other `.out` falls inside the range), `case
  organise plt --delete-ascii / --delete-binary`.
- `case upload` no longer stops with `'Runtime' object has no attribute
  'time_left'` on a shellkit without the session timeout.

### 🔎 `auto show`: third round of real cases

- After a restart, a PLT on the remote also counts as the new run's when the
  remote says it was written after the restart job started (step reached by
  the new run, no older local copy): a post job that ran while the main job
  was running no longer makes its PLTs look like the earlier run's. The
  listing of a remote now carries each file's modification time.
- A PLT from before the restart whose `.out` is gone cannot be posted again:
  it is listed under "Needs you" (keep the old PLT, or run the steps again)
  instead of as "Holes on the remote".
- The "Job log" section is shown for failed jobs (FAILED, OUT_OF_MEMORY,
  NODE_FAIL ...), not for TIMEOUT or CANCELLED, which are routine.
- A skipped run number in `othd_files` / `oisd_files` (runs 1 and 3, no 2) is
  flagged, with a hint when the remote has it.

### 🔎 `auto show`: fixes from the second round of real cases

- A post job with no "started: steps a..b" line in `.casestatus.md` is no
  longer blamed for a step beyond the ones it made (taken from the binary
  PLTs written while it ran): `BR0SG0U1P0` step 5780 is simply posted next.
- After a restart, the suggested `case upload binary` drops `--missing`
  (it skips a PLT the remote holds at the same size, which would leave the
  earlier run's file there).
- Row label "Old run" (the long one was cut off).

### 📜 `auto show`: the end of a failed job's log

- When the last main or post job ended FAILED, TIMEOUT, CANCELLED and so on
  (and no newer job of that kind is queued or running), `auto show` has a
  "Job log" section with the last 15 lines of its `slurm-<id>.out`, or says
  the file is not in the case folder. `--only log` shows just that.

### 🛡️ `auto`: never shrink the remote's history

- A history file that is larger on the remote than here (a folder whose
  `archive/` is empty, say) is no longer offered for upload: sending it would
  replace the fuller copy. It is listed under "Needs you" instead.
- After a restart, `auto show` names the earlier run's PLTs on the remote and
  the leftover local binary PLTs (row "Earlier run" in the PLT section).

### 🔁 `auto`: files of an earlier run above a restart

- After a restart from T, the PLTs on the remote for steps above T are the
  earlier run's unless `auto` sent them after the restart job started
  (ledger). They no longer count as covering the step: the step is posted
  again from the new `.out` and the new PLT replaces the old one, even when
  the sizes match. A PLT left over locally from before the restart is not
  trusted or uploaded; restart sets on the remote above T are sent again.
- Restart sets above the solver's step belong to the earlier run: they are
  not counted among the newest N, not uploaded and not thinned; `auto show`
  says so (row "Earlier run" and a note under "Worth a look").
- `run main` now also notes in `.casestatus.md` what simflow.config says
  (`restartTsId N` or `restartFlag off`).

### 🔎 `auto show`: fixes from real cases

- A running case shows the step its job is at (its `.othd`), not where an
  earlier run ended.
- `.out` / PLT files of an earlier run's steps that are on the cloud are now
  listed for deletion too, not only the newest run's.
- `Remote: ... missing N files` names the first few files.

### 🛟 `keep_newest_rst`: thinning keeps the two newest complete sets

- A job killed while writing a restart set can leave the newest one cut
  short with all its parts present; the set before it is the way back (50
  steps lost instead of up to 500). Thinning now always keeps the N newest
  complete sets (default 2) besides the `keep_rst` grid and the restart
  point: `auto.keep_newest_rst` in `.cases.yml`, `auto init --keep-newest-rst
  N`, and `case organise output --keep-newest N` (default 2; 1 keeps only
  the newest). A set still being written does not count among the newest
  complete ones. With a stop at 5020 and output every 50, sets 5000 and 4950
  stay.
- Restarting from the newest set causes no jump in the history (checked on
  BR0SG0U4P0: after 6000 the recomputed steps match the earlier run exactly,
  after 6950 to 4e-8); the second set is insurance against a cut-short one.

### 🔎 `auto show`: what the remote holds that this case does not

- **History parts and restart sets only on the remote** are listed ("Only
  there") and, for archive runs, flagged with the command to bring them back
  (`case download history CASE --archive --from REMOTE`), which is also an
  Action. Found on a real case: the remote held archive runs 1–8 while here
  `archive/` was empty and `cleaned/` had run 1.
- **The archive restore message checks the remote**: it says whether the
  remote has the missing archive (and the command), has only part of it, or
  has none, instead of always suggesting a download that may fail.
- **A restart set due for upload says why**: not there, partly there, or
  "replaces N of M files that differ in size" (an earlier run's copy, from
  before a restart computed the step again), with a flag, so replacing
  data on the remote is never silent.
- **One command for the grid**: `case upload rst CASE --t1 A --t2 B --freq N
  --missing --to REMOTE` (a final set gets its own `--t1 N --t2 N`), from the
  new `--freq`/`--missing` for rst.
- `auto apply --dry-run` says what the files are (restart sets with their
  steps, history files, PLTs, inputs, live copy) and which sets replace
  files on the remote.

### 📤 `case upload|download rst`: `--freq` and `--missing`

- `case upload rst CASE --freq 1000 --missing --to cloud` sends the restart
  sets of every 1000th step that the remote lacks (or holds at another size),
  where it took one command per step. `--freq N` (binary and rst, both
  directions) keeps the steps that are multiples of N; `--missing` (binary
  and rst) the files the other side lacks, so a set only partly there sends
  just its missing parts. Both go with `--t1/--t2`.

### 🗄️ `auto`: restart sets uploaded on their own grid (`upload_rst`)

- Restart sets do two jobs. Those kept here (`auto.keep_rst`, e.g. 500) are
  insurance against a failed run; those on the remote are to resume the run
  in the future, where a coarser grid is enough. New `auto.upload_rst` (e.g.
  1000): the sets of steps divisible by it are uploaded, only the ones the
  remote lacks. The newest set is no longer uploaded; a **finished** run's
  final set is, when it is off the grid (it is where a run is extended
  from). Unset: no restart sets are uploaded.
- `upload_rst` must be a multiple of `keep_rst`, or `auto` refuses the
  settings: thinning deletes the sets off the keep grid, and one due for
  upload would go before it was sent. `auto init --upload-rst N`.
- The RST section lists the sets the remote holds (complete or not) and the
  ones due, with one `case upload rst … --t1 N --t2 N` per set, ahead of the
  deletion. A set on the upload grid that exists neither here nor on the
  remote is flagged. A set a queued restart will compute again waits.

### 🗂️ `.cases.yml` replaces `.cases` (and `.auto.conf`)

- **Run `case add` once in each folder of cases**: commands now read only
  `.cases.yml`, and an old `.cases` (JSON) is not read any more.
- One YAML file per folder: `cases` (what `case add` finds), `remotes` (the
  folder these cases have on each remote; logins stay in `remotes.json`) and
  `auto` (`keep_rst`, `disk_alert`, ...). `case add` rewrites only `cases`,
  keeping the rest. Every command that went over `.cases` (`*` / `use case:*`,
  `case report`, the web UI) reads it.
- `case upload`/`download` and `run post --remote` put a case at
  `<folder>/<case>`, the folder being `--remote-path`, else the remote's entry
  in that case folder's `.cases.yml`, else `remote set-path`. Cases from
  several folders each go to their own place, with no switching set-path.

### 🤖 `auto show`: what each case of a folder needs next

- New top-level `auto`. `auto show [case]` works like `case check`: the
  case is the argument or `use case:`, and `use case:*` (or `'*'`) is every
  case in this folder's `.cases.yml`; with neither it is an error. The
  remote is `--remote NAME` or `use remote:NAME`. It prints,
  case by case (a summary table for several), what `auto apply` will do
  (not built yet), and changes nothing: organise the history, submit a
  post job for the newest run's steps whose PLT is neither on the remote nor
  whole here, upload what the remote lacks, and delete what is safely
  copied. Anything it will not guess is listed as **needs you**: a failed
  main job, a post job that ended badly or left steps unconverted, holes on
  the remote, a pruned `archive/`, a run stopped with nothing queued.
- Settings live in the folder's `.cases.yml`, read from each case's parent
  folder, so cases from several folders can be shown together: `remotes:`
  maps each remote to these cases' folder there (several remotes, one at a
  time), `auto:` holds `keep_rst`, `disk_alert`, `qos/account/partition`;
  `auto --help`. `auto init --remote NAME` sets that remote's folder
  (`--path`, default: its `remote set-path`, with a warning when the last
  folder is not this folder's name; an existing one is kept unless
  `--force`) and `--keep-rst N`, `--disk-alert SIZE`. A folder it cannot
  know is left as `EDIT_ME`, and `auto show` will not run until it is set.
- Help -> Flowchart and docs/auto_flow.html: the auto lane starts with
  "Set up .cases.yml" (`auto init`); `auto init` and `auto show` are drawn as
  built, `auto apply` and `auto log` still dashed as planned.
- Each case is a set of labelled sections: State (steps, job, last jobs,
  run directory size), Needs you / Worth a look when there are any,
  History, PLT files, OUT files, RST files, Inputs and case files -- each
  with Present/Missing on the remote and here, sizes, the newest file's age,
  and numbered Action lines: commands to run as they stand (the case and
  remote named), or `auto apply:` for deletions that wait for an md5 check.
  `auto show '*'` prints the summary table (with steps); `--detail` adds
  every case, `--only plt,rst` limits the sections.
- `auto apply [case] --remote NAME [--only history,upload,post] [--dry-run]
  [--yes]` carries out the additive steps, for each case in this order, with
  the plan made again from the files and the queue right before each step:
  organise the history (only when no main job is active), upload what the
  remote lacks, submit a post job for the first stretch with no PLT yet.
  Uploads go to a temporary name on the remote, are compared (md5 of both
  sides, size only when the remote has no md5sum) and only then renamed, so
  the real name never holds half a file; each verified file is recorded in
  `auto_logs/ledger.json`. It shows what it will do and asks once; it deletes
  nothing; a failed step stops that case and the others go on; the record
  of the run is `auto_logs/auto_<time>.log`. A lock file keeps two runs off
  one folder (a stale one, older than 12 h, is taken over). It never reaches
  an interactive question: a post script whose job name is wrong is reported
  instead. `run post`'s submit now returns the job id.
- A run need not write output at one frequency (every 50 steps up to 500,
  then every 5). `auto` no longer assumes `outFreq`: it reads the steps
  actually present -- PLTs on the remote and here, `.out`, ASCII -- as
  stretches of equal spacing ("50–500 every 50 (10 steps), 505–5000 every 5
  (900 steps)"; fewer than three steps are listed one by one). A change of
  frequency is not a hole; a step missing inside a stretch, before the first
  step found or after the last, is **lost** and listed under Needs you (the
  rest is still posted). A run with two schedules gets one `run post` per
  stretch, each with its own `--freq`, to be submitted one after another;
  steps off the grid of their spacing cannot be posted by `run post` and are
  flagged. The Remote line lists everything the remote holds.
- `auto commands [case]`: just those commands, numbered, as plain text to
  read or save. `auto status [case]`: one line per case.
- The queue is read once; if it cannot be read, no case is looked at. Jobs
  belong to cases by working directory; how a case's last jobs ended comes
  from sacct. The remote is listed over SFTP with the password from
  `remotes.json` (or a local folder, `remote = local`).
- Rules in docs/AUTO_PLAN.md §13 and Help -> Flowchart; tried on the dummy
  cases (`tools/make_dummy.py`), each case getting what its README says.

### 🛡️ A PLT must stand in for the `.out` before they go

- `case organise output` deletes a step's `.out` only once
  `binary/<problem>.<step>.plt` is whole and was written after every `.out`
  part of the step. Before, any file of that name was enough: an empty or
  cut-short PLT (a post job killed at the walltime), or one made before a
  restart computed the step again, let it delete the only data that could
  remake it. An ASCII `.plt` alone no longer counts either: convert it
  first. Each step kept is listed with the reason.
- "Whole" is read from the header: a binary PLT states every zone's size,
  so a complete file ends at a known byte (true to the byte on every real
  file checked). Only the header and the zone preambles are read, not the
  data.
- `case check plt` reports such files as **broken** ("cut short: 300 of
  424 bytes", "not a binary PLT"), next to missing and empty.
- New `src/core/settled.py`: which steps' `.out` a post job may read (all
  `nsg` parts, none empty, and on a running case past the solver's step
  and unchanged for 10 minutes). Used by `auto` next.

### 🗺️ Help -> Flowchart: by hand or with auto

- After "Watch the queue" the chart now splits. Down the middle, by hand,
  following how a case is actually handled. A running or queued case can be
  post-processed from its live `.othd`, up to the last settled step. An ended
  run is asked how it ended, since a walltime stop is not a failure. Then the
  history is organised and uploaded before the post job, whose window comes
  from the newest archived `.othd` and needs its `.out` (`case check out`).
  The PLTs are checked and uploaded before anything is deleted, the newest
  restart set is uploaded, and "Does the run go on?" loops back to a restart.
- Deleting is now its own step, after the upload check, in the order that
  works: `organise output --keep-freq 500` while the PLTs are still there,
  then `plt --delete-ascii`, then `plt --delete-binary`. The old "Thin the
  output" step came before the transfer, and its `case organise plt` with no
  flag did nothing.
- On the right, the planned `auto` command (`auto show`, `auto apply`,
  `auto log`), drawn dashed and tagged "Planned: not built yet".

### 🗺️ Help -> Flowchart branches

- The linear list of steps is now a top-down diagram with connectors: four
  decisions (one case or a sweep, new run or restart, did the job finish, is
  the output complete), dashed loops back after a failed job or gaps in the
  output, and a legend. Clicking a step shows its detail, and a Copy button
  copies its command.
- It now covers restarts, `missing`, output thinning, transfers and case
  tracking, and uses contexts (`use case:myCase` once, no case name after).
- Stale commands corrected: `case check all`, `plot` with `use var:`, and
  `compare --config`.

### 🎯 `missing` takes `use t1:`, `t2:`, `freq:`

- `--t1`, `--t2` and `--freq` fall back to their contexts, each on its own,
  before the files found: `use t1:3000 t2:5000 freq:50; missing post`. A
  typed flag wins. With or without `--dir`, and for `use case:*`.

### 🧹 `case organise output --keep-out`

- Deletes no `.out` at all, converted to `.plt` or not: only the `.rst` are
  thinned to the steps divisible by `--keep-freq` (default 10 * freq).
  Refused together with `--all-out`.

### 🛡️ Transfers held under a CPU limit on login nodes

- A long `case upload` from a Param Shakti login node was killed by the
  node's watchdog (>90% of a core for >30 min), with a warning that repeats
  lock the account: paramiko's SFTP holds a core near 100% while it runs.
- On a login node (a host named `login*`, outside a Slurm job;
  `FLEXFLOW_LOGIN_NODE=1/0` overrides), every SFTP put and get now pauses as
  needed to stay under `set login_cpu_limit` percent of a core (default 70,
  0: off), measured over the whole process, paramiko's transport thread
  included. A capped download bounds paramiko's prefetch (64 requests) so
  the transport stops with the caller. Workstations and Slurm jobs run at
  full speed. paramiko >= 3.3.

### ⏱️ Binary transfers planned against the session timeout

- `set transfer_speed N` (Mbps, default 10) is the link speed transfers are
  planned with. In the shell, `case upload|download binary` sets the
  selection (after `--t1/--t2`, `--freq`, `--missing`) against the time the
  session has left (shellkit v0.1.6 `rt.time_left()`), keeping 10% in hand.
- When it will not finish, it says how long it would take and which `--t2`
  fits -- whole steps, added up in step order from the first -- and asks:
  send all anyway, only up to that `--t2`, or stop. The rest goes later with
  the next `--t1`, or `--missing`. `--fit` takes the cut without asking,
  `--no-time-check` skips the check; without a terminal it warns and sends
  everything. A whole `binary/` (no window) is cut the same way.
- A finished transfer of 50 MB or more prints the rate it reached, and the
  `set transfer_speed` to use when it is more than 25% off the planned one.

### 🪟 A typed `--t1`/`--t2` wins over `use last:N`

- The `last` context no longer applies when `--t1` or `--t2` is typed
  (`plot`, `data table`, `data stats`, `data check steady`): with
  `use last:1000`, `plot --t1 2000` plots from tsId 2000 on, not the last
  1000 steps. A typed `--last N` still cuts the typed window to its last N
  steps, and `use t1:... last:...` together still combine.

### 📉 `plot --var` (and `use var:`)

- `plot` takes the variable the way `data table` does: `--var dy`, or the
  `var` context (`use case:CS1 node:10 var:dy; plot`). `--data-type` and
  `--component` are gone. A vector (`--var d`) is plotted one panel per
  component; oisd output (`--var tty`) and the pendulum (`pd`, `pv`, `pa`)
  work the same way.
- The window is the one `data table` takes: `--t1/--t2` are tsIds, `--last
  N` / `use last:N` the last N steps, `--othid/--osgid` the group.
  `--start-time/--end-time` and `--start-step/--end-step` are gone.
- `--plot-type fft` gives the amplitude spectrum of each column, with its
  peak frequency in the legend ("flat" for a constant one); `traj2d`/`traj3d`
  plot the first 2/3 columns against each other (`--var d`, or `--var dx,dy`).
- The YAML input of `plot --input-file` is unchanged.

### ⏱️ `def freq out` / `def freq rst`

- `def freq` shows the outFreq of outputSimulation{} (`out`) and
  outputRestart{} (`rst`), and how many files each gives over maxTimeSteps.
  `def freq out 50` / `def freq rst 500` set one, leaving the rest of the
  .def as it was; a frequency is a positive whole number of steps, and one
  that does not divide maxTimeSteps is noted. An outFreq written as an
  expression (`2*F`) is shown as written.

### 🏷️ `version`

- `version` (shellkit v0.1.5) shows the FlexFlow, shellkit and Python
  versions, the checkout's branch, commit and local changes, and whether
  updates are available: it fetches GitHub and lists the new commits and
  release tags. `--offline` skips the fetch. Nothing is installed.
- `version comment <text>` notes a bug or a feature wanted, stamped with the
  version, commit, time, directory, context and the last command;
  `version comment` lists them, `--remove N` drops one.

### 🔁 `use restore` and `use reset`

- `use last` is now `use restore` (shellkit v0.1.4): the context the last
  session ended with. Renamed so it is not confused with the `last` context
  (`use last:N`).
- `use reset` undoes this session's last change to the context (`use`,
  `unuse`, `use restore`); repeat it to go further back, up to 50 changes.

### 📈 `data check steady`

- Whether a variable's history has settled, per component, and from which
  tsId. The window (`--t1/--t2`, `--last N`, `use last:N`) is cut at its
  upward zero crossings about the mean (0.1 std hysteresis) into whole
  cycles, the cycles into `--blocks` (4) of equal count, leftovers dropped
  from the start. Steady with `--min-cycles` (10) and the block means within
  `--mean-tol` (0.1) std, the block amplitudes and periods within `--tol`
  (0.05) of their mean. A failure says which way it went (amplitude growing,
  mean drifting down, ...); `-v` prints the blocks.
- A signal with under 2 cycles and a std under `--tol` of its mean is flat:
  equal blocks, steady when their means stay within `--tol` of the mean.
- `from`: the tsId from which the rest of the window is steady -- the cycle
  starts are tried earliest first, each rest judged afresh.

### 🧩 `case upload/download binary --missing`

- Carries only the binary/ files the other side lacks, or holds at another
  size (a copy an interrupted transfer cut short), and says how many were
  already there. Names and sizes are compared, not contents. It goes with
  `--t1/--t2` (and `--freq` on download), and `--resume` keeps it.

### ⏱️ `data table/stats --last N`, `use last:N`, `data table --output` alone

- `--last N` keeps the last N steps (highest tsIds) of what `--t1/--t2`
  select, or of the whole history. Unlike `--tail` it decides what is read,
  so it applies to `--output` and to the stats. `use last:N` sets it for
  both commands.
- `data table --output` with no file writes `<case>/data_tables/<var>.csv`,
  named after the variables as given (`dy.csv`, `dx_dy.csv`); with `*`, each
  case writes into its own. So `use case:CS4SG3U1P0 var:dy last:1000`, then
  `data table --output`, gives `CS4SG3U1P0/data_tables/dy.csv`.
- `data show/table/stats` read the history the way the other readers do
  (`archive/`, `cleaned/`, the compiled file while it is up to date). They
  globbed `othd_files/*.othd`, which in the `history` layout is only the
  compiled file, stale or not.

### 📦 `case upload/download history`

- Carries the OTHD/OISD history of `case organise history`, in othd_files/
  and oisd_files/ alike: `archive/`, `cleaned/` and the compiled file.
  `--archive`, `--cleaned` and `--compiled` pick sets and combine; without
  one all three go. Parts still in the old flat layout go with `--archive`.
- An archived run already on the other side at the same size is not sent
  again (they never change). Nothing is deleted on the other side.
- The compiled file goes after the runs. When it was not up to date where
  it came from, or the other side has runs it lacks, it is made older than
  them there, so the readers take the runs until the next `--compile`.

### ⚠️ `case organise history --clean` warns about swapped run numbers

A run that starts on the step right after a later-numbered run ends, and is
wiped by it, is most likely numbered in the wrong order (seen in a case
whose `riser6`/`riser7` were swapped: 800 steps dropped and the compiled file
stopping short). `--clean` now says so; the run number still decides.

### 🔤 `case check history` replaces `case check archive`

Renamed to match `case organise history`. It lists every OTHD/OISD history
file with its tsId range in one table per group (`archive/`, `cleaned/`, the
compiled file, any parts in the old flat layout) instead of one interleaved
table. `--archive`, `--cleaned` and `--compiled` show only those groups and
combine; `case check all` shows every group.

### 🗂️ `case organise history` replaces `case organise archive`

The OTHD/OISD history now lives in three stages, the same under
`oisd_files/`:

```
othd_files/archive/riserN.othd   as job N wrote it          --update (and mainFlex.sh)
othd_files/cleaned/riserN.othd   run N without the steps     --clean
                                 a later run redid
othd_files/riser.othd            cleaned/ joined             --compile
```

- The steps run in the order `--update → --clean → --compile → --verify →
  --prune`, whichever are given.
- `--clean` no longer deletes duplicate parts. It writes `cleaned/` instead,
  resolving restarts by run number ("the later run wins" = the later job,
  the same order the readers use). Before, `--compile` went by each part's
  first tsId, which could disagree with them. A last step cut off by a killed
  job is left out. `.restarts` is recorded here now.
- `--verify` checks all three stages: `cleaned/` must be what `--clean` would
  write now, and the compiled file must be `cleaned/` joined. A cut-off last
  step in `archive/` is only noted, and tsIds in no run are reported as lost.
- `--prune` deletes `archive/` once `cleaned/` reads through and is up to
  date. The compiled file is no longer renamed to `riser1.othd`. Later jobs
  add to `archive/` again, and `--clean` folds them in against `cleaned/`,
  asking before it cuts a run's only copy.
- Every reader (`plot`, `case show/check/report/status`, the web app) goes
  through `src/core/history.py`. It takes the compiled file while it is newer
  than `archive/` and `cleaned/`, and every run otherwise, so a new job shows
  up before the next `--compile`.
- `mainFlex.sh` archives each job into `archive/` as one past every number
  kept, including the `cleaned/` ones once `archive/` is pruned. The restart
  block (`run main --dependency`) looks there too.
- Existing cases: every `history` call first moves `othd_files/riserN.othd`
  into `archive/`, renumbering a number that is already taken. A
  `mainFlex.sh` copied into a case before this keeps writing there, and those
  files are read (as the newest runs) until moved. The old `compiled/`
  directory is no longer read.
- The NAS `show_archive`/`clean_archive` functions work on `archive/` when it
  is there.

### 🔍 `case organise archive --verify` checks the tsIds

- A compiled file without a tsId that some part has is now a problem
  (`N tsId(s) of the parts missing (a – b) — run --compile`), and stops
  `--clean`/`--compile`/`--prune` like the other problems. Before, only
  the block layout and the values were checked, so a stale or badly
  written compiled file passed.
- tsIds in no file at all, where a run restarted from later than the one
  before reached, are listed under the table as lost and counted in the
  summary. They do not fail the check: no compile can bring them back.

### 📦 `case upload/download input` replaces `sgd`

- Every launch of mpiSimflow runs the preprocessor again (solStart.c): it
  reads `<problem>.def` and the files it names, and rewrites the
  `.sgd`/`.cas` from them. So a backed-up `.sgd` is overwritten and never
  used; what a restart needs, besides the `.rst`, is the inputs unchanged.
  `case upload|download sgd` is gone.
- `case upload input` sends `<problem>.def` and every file it names with
  `File(...)` (the mesh `.crd`/`.cnn`, the `.nbc`/`.srf` lists, ...; lines
  commented out are skipped), at the same paths under the remote case.
  `case download input` reads the remote `.def` and fetches the same.
  If one of them is missing nothing is sent; a path outside the case is
  refused. simflow.config is not included, so the other side's restart
  settings are left alone (`--files` carries it).

### 🧹 `case organise vtu [--clean]`

- Lists the .vtu caches `field render` keeps beside the PLTs in binary/
  (`{problem}.{step}.vtu`, `.z{N}.vtu` per zone, and the `.partial`/
  `.deriving` leftovers of an interrupted run), with their sizes; `--clean`
  deletes them, after confirmation, within `--t1/--t2`. They are a cache:
  the next render converts the PLT again. A .vtu whose .plt is gone is
  marked (it cannot be rebuilt); other .vtu files in binary/ are not touched.
  `--dry-run`, `--log`, `--no-confirm` and `*` work as for `organise plt`.

### 🖼 `field render`: clearer output

- A header first: the case, the steps (`3 steps, 100–300 every 100`), the
  surface (`QCriterion = auto`, or the slice normal), the colour and its
  range, the views and the output directory (relative when it can be).
- One line per step: converted (and how long) or cached, the surface's
  points, the isovalue when it is automatic, the images written, the time.
  On a terminal the line shows `…` while the step runs.
- A warning is said once, not once per step; the number that changes per
  step (the automatic isovalue) is on the step line instead.
- Under `-j` each step's messages are printed with its line, not mixed
  with another step's; `-v` adds them indented under it.
- The tally: `✓ 12 images over 3 steps in 6.1 s  →  render_iso/ {iso,xy,xz,yz}`.
- Ranges print as numbers (`[-323, 907.1]`), not `np.float32(...)`.

### 🧾 `case upload/download` carry `.restarts`

- Whatever is transferred, `.restarts` goes too, after `.casestatus.md`:
  copied when the other side has none; with both, the destination gains the
  restarts it lacks, and a restart it already has keeps its line. A copy
  that has been pruned holds rows no compile can find again, so neither
  side's rows are dropped. Only the destination is written; a failure warns
  and does not fail the transfer.

### ⚡ `field render iso/slice -j N`: timesteps in parallel

- A `--t1/--t2` range renders in N processes: the first step alone, since
  it fixes the automatic colour scale (and starts xvfb when there is no
  display), then the rest on that scale across N spawned processes. The
  frames are the same as in order: identical pixels on the example case.
- Each process converts and renders its own PLT, so the conversion is
  parallel too (5 steps of the example: 36 s → 23 s with `-j 3`). Each holds
  one .vtu in memory, so N is bounded by memory as well as cores.
- A step that fails in a worker is reported and the rest carry on; Ctrl-C
  drops the steps not yet started. Default `-j 1`, as before.

### ┆ `plot --restart` marks the restarts

- With `--restart` (`restarts: true` in a YAML input), time plots draw a
  grey dashed line at each restart recorded in `.restarts`
  (written by `case organise archive --compile/--prune`): at step `after`·dt,
  where the resumed run took over. Only those inside the plotted window;
  the y range is left as it was. The `--gnu` terminal plots show them too.

### 📈 `plot`: t1/t2 are steps; `--start-step`/`--end-step` work

- The t1/t2 context now fills `--start-step`/`--end-step` (steps, as in every
  other command) instead of `--start-time`/`--end-time`: with `t1:3000` a
  250 s run was cut from t=3000 and `--gnu` said "No data found".
- `--start-step`/`--end-step` on the command line were ignored; they now
  become times n·dt (initialTimeIncrement). A typed time wins over a step.
- `--gnu` works with plotext 4.x, 5.x and 6.x (6.x has no `plot()`: the
  matplotlib figure goes through `plotext.matplotlib`).

### 🧾 `.restarts`: where each run took over, kept past compile and prune

- `case organise archive --compile` (and `--prune`, before it deletes the
  parts) records each restart in `.restarts` in the case: the step the run
  resumed after, its first step and simulation time, the step the run
  before had reached, how many steps were computed again, and the parts.
  A part is one run, so every part after the first is a row; a restart
  appended inside one file is too.
- Plain columns (`numpy.loadtxt(..., usecols=(0, 1, 2))` reads after, first,
  time). Lines are only added, never rewritten: after --prune the parts are
  gone, and a later compile cannot find those restarts again.
- `case status` lists them.

### ✨ `missing [case] --dir A,B`

- Checks the series in the case's directories A, B and in each directory one
  level inside them -- where `field render` files its camera views
  (`<case>/slice_xVor/<view>/slice_xVor_<step>.png`). The case is the first
  word, else `use case:`, else the current directory; a pattern may follow
  it to check one series only. Names print relative to here, so a pipe
  gets paths that work.
- With `use case:*` (or `missing '*' --dir ...`) it goes over every case
  in `.cases` here: a block per case, then how many have something missing.

### 📝 `case upload|download` carry `.casestatus.md`

- Whatever is carried, the case's notes go too, once per case. With no copy
  at the destination it is copied; with one, the two are merged: the notes
  of the copy changed last, and the log entries of both in time order, so
  neither the cluster's job lines nor your own are lost. Only the
  destination is written. A failure here warns and does not fail the
  transfer.

### 📝 `case status`: the case's own notes, `.casestatus.md`

- `case status [case]` shows the notes under what the case's files say now:
  setup, the step reached (of maxTimeSteps), the restart, the last binary
  PLT, its jobs in the queue. Those are read each time, never saved. The
  first time, it writes the file from a template (`--no-create` not to).
- The file: a header (`state`, `tags`) and free markdown, ending in a
  `## Log` section, oldest first.
- `case status update [case]` opens it in `$VISUAL`/`$EDITOR`; `-m TEXT`
  adds a timestamped log line; `--state` sets new / meshing / running /
  stopped / done / failed / archived (logged too). `case status '*'` lists
  every registered case's state and last log line.
- Logged on their own: `mainFlex.sh` (started, resumed from R, ended at step
  N, failed, cancelled or out of walltime -- and the state), `postFlex.sh`
  (steps converted, how it ended), and `run main` / `run post` / `case run`
  (the job submitted). Existing cases keep their old job scripts: the
  submit lines come anyway, the job's own lines with new scripts.
- `case report` gains a State column.
- **Moved:** the old `case status` (data file completeness) is
  `case check data`.

### 🔎 NAS `show_plt --since DATE`: stale PLT files from before a restart

- The NAS has no `.out`/`.rst` of the resumed run, and a PLT's date there is
  its arrival, so `case check plt`'s dating does not carry over. Given when
  the resumed job started, `show_plt --since DATE` lists as `stale` each PLT
  past `restartTsId` (or `--restart N`) that arrived before then.

### 🔎 `case check plt`: PLT files from before a restart

- After a restart from `restartTsId` R, the steps past R are computed again
  and drift from the first run, so a PLT made from the earlier run's output
  does not join up with the frames around it (a jump in a rendered sweep).
- Such a file is flagged `stale`: past R, and older than the resumed run's
  `.out`/`.rst` for its step or an earlier one, so it was made before the
  resumed run got there. Steps before the first `.out`/`.rst` left past R
  cannot be dated and are not flagged; the check says so.

### 🎨 `case check plt`: one check over both places, gaps apart from the tail

- binary/ and the run directory were each checked against every expected
  step, so files moved to binary/ were "missing" from the run directory and
  the other way round. Now a step counts as present in either place, with a
  small table of what each holds (files, steps, size).
- Only the steps up to the last one found can be missing; the ones after it
  are shown as `not yet` (the run stopped or is still going).
- Missing steps print as runs (`300 · 650–750 (3) · 1200`); 0-byte files are
  flagged `empty`; off-grid files and steps in both places are listed too.

### ✨ NAS helpers: `missing`

- `tools/nas/simulation_functions.sh` gains `missing [dir] [pattern]`, the
  shell's `missing` in BusyBox ash: the gaps in a numbered series, or in
  every series of a directory when no pattern is given. Same flags
  (`--t1 --t2 --freq --empty --extra -q`), names only in a pipe.

### ✨ `missing [dir] [pattern]`

- A directory can come before the pattern: `missing post 'slice_xVor_{}.png'`
  is the same as `missing 'post/slice_xVor_{}.png'`. The flags are unchanged.
- Leave the pattern out and it finds the series itself: `missing post`
  checks every group of names that differ only in a number, with the same
  flags. In `riser.<step>_<k>.out` the step is the number (it takes the
  most values), so each subgrid is its own series. A single file is no series.
- With no arguments at all it checks the current directory.

### 🧹 `case organise output`: `.out` go once converted, keep-freq steps too

- A restart reads only `.rst` (and the `.sgd` subgrid files); `.out` is read
  only by the conversion that writes `<problem>.<step>.plt`. So `output` now
  deletes a step's `.out` whenever that `.plt` exists (in `binary/` or the
  run directory), including the steps `--keep-freq` divides.
- Steps with no `.plt` yet keep their `.out`, and are listed so you can
  convert them first.
- `--keep-freq` (default `10 * freq`) now applies to `.rst` only.
- `--all-out` deletes every `.out` in range, converted or not, for when the
  fields of those steps are not wanted (still asks first).

### 🐛 `case upload|download sgd`: one file per subgrid, not per step

- The preprocessor writes `<problem>.<k>.sgd`, one per subgrid
  (k = 0..nsg-1), and every run reads them all. `sgd` was treating the
  number as a timestep, so `case upload sgd --t1 4000` found nothing.
- `sgd` now carries all nsg `.sgd` files, and nothing if any is missing
  (it names the missing k). `--t1`/`--t2` with `sgd` is an error, and the
  t1/t2/time contexts no longer apply to it.

### 📊 `du` comes from shellkit, with `-d N`, `-s`, `--dirs`

- `du` moved into shellkit's `files` bundle, so every shellkit app has it.
- `du -d N [path]` (also `-dN`, `--depth N`) lists entries down to N levels,
  indented under their parent and sorted largest first within each level,
  with a total row. The default stays 1 (the entries of the directory).
- `du -s` (or `-d 0`) prints only the total; `--dirs` leaves out files.
- Sizes come from one walk of the tree instead of one per entry, and
  symlinks are not followed. In a pipe, `du` prints `size<TAB>path` lines.
- `du -n N` shows only the largest N entries of each directory, with a
  `... K more` row for the rest.
- `du --sort name` lists each level in name order (RUN_2 before RUN_10);
  `-n` still picks the largest N.
- Needs shellkit v0.1.3 (`requirements.txt` now pins it).

### 🔁 `case upload|download rst` and `sgd` split; every step by default

- `rst` now carries only the `<problem>.T_<k>.rst` files; the new word `sgd`
  carries `<problem>.T.sgd`. A restart from step T needs both:
  `case upload sgd --t1 T` and `case upload rst --t1 T`.
- Without `--t1`/`--t2`, `rst` and `sgd` take every step in the run
  directory instead of stopping with "Say which restart step(s)".
- A step with fewer `.rst` files than `nsg` is still reported and its `.rst`
  files are not sent.

### 📥 `case download rst`

- `case download rst [case] --t1 T [--t2 T2]` fetches the restart files of
  those steps (`<problem>.T.sgd` + the `nsg` `<problem>.T_<k>.rst`) from the
  remote run directory into the local one, creating it if needed. `problem`,
  `dir` and `nsg` come from the remote `simflow.config` (the local one if the
  remote has none). Incomplete steps are reported and skipped, as for upload.

### 📦 `case upload binary|rst`, `case download binary`

- `--binary` is now a word: `case upload binary [case] --t1 1000 --t2 5000`,
  `case download binary [case] --t1 1000 --freq 500`. The old flag stops with
  a pointer to the new spelling. `case upload CS4SG1U1` (no word) works as
  before; the first word is the case when it is neither `binary` nor `rst`.
- `case upload rst [case] --t1 T [--t2 T2]` uploads what a restart from step T
  needs: `<problem>.T.sgd` and the `nsg` (simflow.config) files
  `<problem>.T_<k>.rst`, from the run directory (`dir`) into the same
  directory under the remote case. A step without its .sgd, or short of
  .rst files, cannot restart a run; it is reported and not sent. `--force`
  creates the remote run directory; `--resume` works as for the other modes.

### 🐛 `case organise archive --clean` stopped on a part with no time steps

- A run that stops before writing its first step leaves a part with only the
  header (or nothing). `--clean` aborted on it ("Failed to read riser2.othd:
  No time steps found"). Such a part holds no data, so it is now offered for
  deletion with the reason "holds no time steps". If you keep it, it is
  renumbered after the others rather than overwritten. A part that mentions
  `tsId` but yields no step is still not understood and still aborts.

### ⚡ `case report`: faster, and saved in `.case_report`

- The last timestep of each `.othd` is read from the end of the file instead
  of parsing all of it, so its cost no longer grows with the file (68 MB of
  parts: 1.2 s → 0.03 s). After a restart inside one file it reports where the
  restarted run stopped.
- The report is saved in `.case_report` beside `.cases`. The first
  `case report` in a shell session recomputes it; later ones read it, compute
  only a column not saved yet (e.g. the first `--size`), and say how old the
  values are. `--update` recomputes. A fresh report keeps the saved values of
  the columns it doesn't show, so the slow `--size` totals survive a plain
  `case report`. Outside the shell every run recomputes.

### 🔢 `missing`: gaps in a numbered file series

- `missing 'slice_xVor_{}.png' --t1 3000 --t2 5000 --freq 50` lists the
  files of the series that don't exist; `{}` stands for the number and the
  pattern may include a directory. Without `--t1`/`--t2` it uses the lowest
  and highest number found, without `--freq` the gcd of the gaps (shown as
  "inferred"); zero padding follows the files.
- `--empty` also reports 0-byte files, `--extra` files between the expected
  steps, `-q` just the summary. Exits 1 if anything is missing; in a pipe it
  prints only the names (`missing 'img_{}.png' | wc -l`).

### 🧹 `--keep-freq` for `case organise plt --delete-binary` and `output`

- `plt --delete-binary --freq N --keep-freq M`: within `--t1`/`--t2`, only the
  steps divisible by N are deleted, and those divisible by M are kept.
  `... --t1 4000 --t2 5000 --freq 1 --keep-freq 5` leaves every 5th file.
- `output --keep-freq N` keeps the `.out`/`.rst` files at steps divisible by N
  directly, with no need to know outFreq. It replaces `--keep-every N`
  (N × freq), which is gone; with neither, it still keeps 10 × freq.

### 🐛 `plot --data-type force --component y`

- Failed with "unhashable type: 'list'": `--component` takes a list, and the
  force and moment plots compared that list as one name. They now take the
  first item and accept `x`/`y`/`z` (as the help shows) as well as
  `tx`/`ty`/`tz` (`mx`/`my`/`mz` for moment) and `magnitude`.

### 🔎 `case check out --freq N`

- Expects a step every N timesteps (N, 2N, ... up to `--t2`, or the last
  step found) and lists each one with neither `.out` nor `.rst` as missing,
  with a count. Combines with `--t1`/`--t2`. A plain flag: the `freq`
  context (the PLT frequency) does not fill it, and `case check all --freq`
  still applies to the PLT check only.

### 🗄️ NAS case helpers: `tools/nas/simulation_functions.sh`

- Shell functions for the NAS, where flexflow cannot run (BusyBox `ash`):
  `show_plt` (missing and empty PLT files), `show_archive` (othd/oisd parts
  with tsId ranges; redundant parts, restarts, gaps), `clean_archive`
  (delete parts by number) and `clean_plt` (delete PLT files in a window).
- Defaults come from the case's `simflow.config`; the clean functions ask
  first, take `--dry-run`, and need `DELETE` typed when data would be lost.
- See `tools/nas/README.md`; tested under `busybox ash`.

### 📋 `run list log`: a case's slurm-* files with their job type

- `run list log [case]` lists the `slurm-*` files with job ID, type (`pre`,
  `main`, `post` or `other`, from `SLURM_JOB_NAME` or the job script's
  banner), job name, modification time and size.
- `--sort time|type|jobid` (default `time`), `-r` to reverse, `--type` to
  keep one or more job types. Takes the case from `use case:`; in a pipe it
  prints the rows only.

### 🐚 Shell: basic file and system commands

- New builtins, so the shell need not be left for them: `mkdir [-p]`,
  `mv [-f]` (asks before replacing a file), `touch` and `top` (the system
  top; options pass through, `$VARS` expand; one snapshot inside a pipe).
- `find` finds any file or directory by name, not only cases:
  `find [-f|-d|-c] [pattern] [path]`. A pattern with `* ? [` is a glob,
  anything else a substring, both case-insensitive; `-c` keeps the old
  cases-only search. Output is one path per line, so it pipes.

### 🔎 `case check`: timesteps print as plain digits

- `case check` printed tsIds with thousands separators (`4,000`), so
  `case check out | grep 4000` found nothing. They now print as `4000`, the
  same form `--t1`/`--t2` take and the file names use.

### 📤 `run post --remote`: binary PLT files go to a remote as they are written

- `run post full|convert --remote NAME` (or `use remote:NAME`) makes the
  post job send each binary PLT to the remote as soon as simPlt2Bin has
  finished writing it, then send whatever is left when simPlt2Bin ends — no
  more `case upload --binary` after every post job. Files land where
  `case upload --binary` would put them: `<remote path>/<case>/binary/`.
- Only ssh key authentication is used; `run post` checks the login with
  `ssh -o BatchMode=yes` before submitting and refuses if it would prompt.
  When `~/.ssh/config` has a `Host` named like the remote (`ssh cloud`), that
  alias is used, with its User, IdentityFile and Port; the remote config's
  user@ip is only the fallback.
- rsync is used when both ends have it; otherwise the file is streamed over
  ssh into a temporary name, size-checked and renamed, which needs nothing but
  a shell on the remote (a BusyBox NAS has neither rsync nor an scp server).
  Either way the remote never holds a half-written file under its name.
- Only files the job writes, for steps in `--t1`/`--t2`, are sent. A failed
  transfer does not fail the job: it is listed in the job output and
  `post_sent_<jobid>.log`, with the `case upload` command to send it later.
- `--no-remote` skips sending when a remote context is set.
- Needs the new `postFlex.sh`: `template script post <case> --force`.
  `run post --remote` refuses an older script rather than silently sending
  nothing.
- `run post --start`/`--upto` are now `--t1`/`--t2`, and take the `t1`/`t2`
  (or `time`) context like the other commands.
- The post job's closing message pointed at the run directory for the binary
  PLT files; they are in `binary/`.

### 🧩 `use othid:N` / `use osgid:N` contexts

- Two new contexts for the output group to read: `othid` (the probe set in
  an othd) and `osgid` (the surface group in an oisd). The two numberings are
  unrelated, so they are kept apart rather than shared as one "group".
- `data table` and `data stats` take `--othid` and `--osgid`, filled from
  the contexts; the variables decide which files are read, and so which id
  applies. The other kind's id is ignored when it comes from context and is
  an error when typed (`--osgid` on an othd variable). `--group` still works
  as the id in whichever files are read, but is never filled from context.
- `plot` takes `--othid` (from `use othid:`) to plot displacements of a
  probe set other than the first.
- `data show` names the right flag when a file holds several groups.

### 🗄️ `case organise archive`: `--update`, `--verify`, supervised `--clean`, `--compile`, `--prune`

- `archive` now takes flags that combine and run in the order
  update → verify → clean → compile → prune. Plain `archive` with no flag no longer moves
  anything; it prints "nothing to do".
- `--update` moves the run directory's `.othd`/`.oisd`/`.rcv` into the
  archive under the next free number (what plain `archive` used to do), and
  now honours `--dry-run`.
- `--clean` works on the archive only and is supervised: it shows every
  archived file with its tsId range and the proposed action, asks
  `y/n/a/q` for each proposed deletion, and asks again before renumbering.
  `--no-confirm` keeps the old unattended behaviour.
- New `--compile` writes `othd_files/compiled/{problem}.othd` and
  `oisd_files/compiled/{problem}.oisd` from the archived parts, keeping the
  parts. Restarts are resolved in favour of the later run, gaps are
  reported, and parts with different headers are refused.
- New `--verify` reads every archived part and compiled file to the end
  and reports cut-off last steps (killed jobs), steps with an odd layout,
  non-numeric values and a missing final newline. A failure stops the later
  steps.
- New `--prune` replaces the parts with the compiled file once it holds all
  their data (compiling again would write the same bytes), after asking: the
  parts are deleted and the compiled file becomes `{problem}1.othd` /
  `{problem}1.oisd`, so every command keeps reading the archive as before and
  the next `--update` numbers from 2. A compiled file left with no parts (by
  the first version of `--prune`, which only deleted the parts) is moved into
  place the same way.
- The `[y/N]` in organise's confirmation prompts was swallowed as Rich
  markup; it now shows.

### 🔺 Mesh triangle check before `simGmshCnvt`

- The `preFlex.sh` template now counts the elements of `<problem>.msh` by type
  after gmsh and stops the job before `simGmshCnvt` if any are triangles. The
  counts go to the job output and `result.log`. It reads the ASCII `.msh` (MSH
  2.x and 4.x) with awk, so it needs neither Python nor the gmsh package. The
  check also runs with `run pre --convert`.
- New `run check mesh [case | file.msh]` prints the node count and the
  elements per dimension and type, with triangles in red.
- Cases created before this change keep their old `preFlex.sh`; copy the
  "Step 2" block from the template to get the check.

### ⌨️ `run sq` and `run check` take mode words instead of flags

- `run sq --watch [N]` is now `run sq watch [N]`.
- New `run sq find <key>` lists the jobs whose name or work directory
  contains `<key>` (case-insensitive), e.g. `run sq find CS4SG3U3P0`,
  grouped by submit directory as `run sq --by-dir` shows them. `--all` and
  `--sort` work with it as with the plain queue.
- `run check --headers` is now `run check headers [case]`.
- `run main --restart TSID` is now `run main restart TSID [case]`, and
  `run main --reset` is now `run main reset [case]`.
- `run post` now takes a mode: `run post full [case]` runs simPlt then
  simPlt2Bin (what plain `run post` did), and `run post convert [case]`
  replaces `run post --convert`. `--cleanup-only` and `--show` still work
  without a mode.

### ♻️ The interactive shell now runs on shellkit

- The shell (prompt, history, aliases, `;` chaining, `|` pipes, `use`/`unuse`,
  `set`, tab completion, the file builtins) moved out into **shellkit**, a
  separate package FlexFlow and other tools share. `src/cli/interactive.py`,
  `registry.py`, `parser.py` and `help_messages.py` are gone; `src/cli/app.py`
  now only declares FlexFlow's commands, contexts and builtins.
- **Contexts are taken where the argument is declared.** `case_arg(parser)`,
  `node_arg`, `freq_arg`, `time_window`, `timestep_arg` and `context_flag`
  (`src/cli/context.py`) replace the token-insertion tables in the old
  `_inject_*_context`. Each command's parser now says which context fills
  which argument, including the derived ones (a single `time` as the
  `--t1/--t2` window, as `--timestep` for `field`, `t1` as `field convert`'s
  step, transfers' times only with `--binary`).
- **Tab completion is generated from the parsers**, so every subcommand and
  flag completes, with its help text, without a hand-kept list.
- Code that read `InteractiveShell._instance` uses `current_case()`,
  `current_dir()` and `current_rundir()` from `src/cli/context.py`.
- **`ff <command> ...` runs that one command and exits**; `ff` alone starts
  the shell as before.
- Pipes: every segment after the first runs in the OS shell, so
  `ls | grep plt` uses the real grep; commands that `print()` pipe too.
- `set prompt --level N` is now `set prompt_level N`; `set` alone lists
  every setting. `set debug on` shows tracebacks.
- The session timeout no longer cuts off a command that is still running;
  the shell exits once it finishes.
- History, aliases and settings stay in `~/.flexflow` with the same files.
- `install.sh` installs shellkit from `../shellkit` (or `$SHELLKIT_DIR`).

### ✨ Plot -> New builds panels from oisd.<name>.map too

- An outputSurface's data is a single aggregate time series for the whole
  surface (`totTrac`, `totMoment`, `totArea`, `avePres`, ...), so its
  `oisd.<name>.map` entries appear in the same map list `othd.<block>.map`
  entries already do (badged **Surface**), and picking one skips the
  node/point picker entirely -- there is only ever one row -- straight to
  the variable checkboxes.
- A surface's traces default into their own panel, separate from a case's
  nodal traces (mirroring how a spatial trace already gets its own panel
  kind): a nodal displacement and a surface's totArea rarely share a sane
  y-axis, so auto-overlaying them by default would likely just be
  confusing. Still overlayable onto any panel deliberately, via the
  existing panel-choice dropdown.
- `othId` and `osgId` are both plain integers starting at 0 -- a case can
  have an outputTimeHistory at group 0 *and* an outputSurface at group 0.
  Every layer that used to assume one flat `(case, group)` namespace now
  carries which kind alongside it (loader's cache key, `/meta`'s `surfaces`
  list kept separate from `groups`, `/history`'s new `kind` param, each
  trace's `source`), so the two can never collide or get batched into the
  same request.

### ✨ `case out --map` writes `oisd.<name>.map` for outputSurface blocks too

- An outputSurface is a different shape of output from an outputTimeHistory:
  its oisd holds **one aggregate record per timestep for the whole surface**
  (`totTrac`, `totMoment`, `totArea`, `avePres`), not one row per node, so
  there is no positional row to resolve against the mesh the way a nodal
  othd needs. `oisd.<name>.map` is written anyway, but for a different
  reason: not to make the oisd readable, but to record **which surface it
  is** -- the `.srf`/`.nbc` it is built from, and the `osgId` predicted for
  it, none of which the oisd file states either.
- Two tables, not one: every node from the `.nbc` (with its **undeformed
  coordinates**, resolved against the mesh in the same one-time pass a nodal
  othd map already pays for -- handy for rendering the surface alongside a
  PLT), and every element from the `.srf` (`parentId elemId node1...nodeN`
  -- verified against the actual writer, `gmshCnvt.c`'s `writeSrf`, not
  guessed from a sample). Coordinates are not repeated per element -- a
  reader joins an element's node ids back to the node table. The `.nbc` is
  not named in the outputSurface block; it is found by swapping the `.srf`'s
  suffix, since gmshCnvt writes both from the same physical-group tag.
- `osgId` is predicted the same way `othId` already is: declaration order
  among outputSurface blocks, shifted down by one for each earlier block
  whose `.srf` is missing or empty. An oisd record carries `osgId`, not a
  name, and nothing else says which block it belongs to.
- `--map [NAME]` now covers both kinds of block in one pass; `NAME` matches
  either a block name or its node/point/surface-set name, across both.
- `--list` now surveys outputSurface blocks too, in a second table (`Name,
  File, OsgId, ElementGroup, Shape, MapFile`) -- separate from the
  outputTimeHistory one rather than shared columns, since neither table's
  columns (`OthId`/`Type`/`Probe` vs. `OsgId`/`ElementGroup`/`Shape`) mean
  anything to the other. Printed only for a case that actually has one, so a
  registry where nothing uses outputSurface yet sees no extra, empty-handed
  section -- a genuine failure (missing case dir, unreadable `.def`) still
  surfaces regardless. Fixes a related bug: `--list` used to raise "declares
  no outputTimeHistory block" and list nothing at all for a case whose only
  declared output was an outputSurface block.

### ✨ `field compute wall_shear` / `separation`: where the flow leaves the surface

- **`field compute wall_shear` *(new)*** — viscous wall shear on every surface
  element, read straight out of the vorticity the solver already wrote. At a
  no-slip wall the velocity vanishes on the surface, so every tangential
  derivative of it does too and the stress collapses to an **identity**,
  `tau_w = mu_eff * (omega x n)` — exact, not a reconstruction. `xVor/yVor/zVor`
  are in the PLT, so nothing is differentiated at the one place an unstructured
  mesh is worst conditioned, and nothing outside numpy is loaded to do it.
  `mu` comes from the .def through the same chain as the density; `mu_eff` is
  `mu + rho*eddy`, and every table records the largest eddy viscosity actually
  seen at the wall, so "mu_eff = mu here" is a measurement rather than a hope.
  Writes `<body>.wall_shear/elements_<step>.csv` with the same leading columns as
  a force table, so one reader serves both.
- **`field compute separation` *(new)*** — the separation angle per spanwise
  section per timestep, plus a per-bin azimuthal table. A **reduction over what
  wall_shear wrote**, opening no PLT: the expensive part is reading a 162 MB file
  per step, and re-binning it at a different `--azimuthal`/`--sectional` costs
  nothing.
- **Two conventions, written into every header** because a reader that guesses
  them will guess one wrong. `theta = 0` at the forward stagnation point,
  increasing towards the lift direction, in (-180, 180]. And a section's centre is
  the **declared** axis (domain.yml origin + station × axis) plus the mean
  displacement around that ring — not the mean of the ring's own coordinates. On a
  round body the two agree; on a grooved one the facets are not symmetric about
  the axis, so the coordinate mean drifts with angle and reads as a separation
  shift that is not there.
- **The first zero is not separation.** `Cf_theta` vanishes at the forward
  stagnation point too, and on a deflecting, shedding body that point is not at
  `theta = 0` either. Each branch is walked outward from the front, its peak
  found, and the first sign change taken *after* it — interpolated between bins,
  since quantising puts a 10-degree staircase in a quantity whose interest is that
  it moves a degree or two along the span. A side that never reverses is `nan`,
  and `reversed_fraction` (area-weighted, so a grooved section's uneven facets
  cannot vote twice) is one number per section that survives an ambiguous crossing.
- **Every table states the whole reference state** — `rho`, `U_inf`, `diameter`,
  `length` and the three axes — rather than relying on a sibling `summary.csv`.
  `cyl.separation/` forces it: there is no `summary.csv` there to hold a block in
  common, because `separation.csv` is an answer rather than a header. A reader
  that parses these names out of the `#` block would otherwise get `NaN` for a
  quantity it then scales by, which fails silently. The spellings are pinned by a
  test — as is `mu` on a shear table and anything reduced from one, carried
  through from the header that made those numbers rather than re-read from a
  .def that may have moved since.
- **`theta_sep` is only a separation angle on a plain, settled section**, and the
  tables now say so. The search assumes a profile reversing four times around the
  perimeter — stagnation, two separations, rear. A groove breaks that, flipping the
  shear locally without the layer leaving the surface, and so does an unsettled
  field. Measured on the riser cases: bare 2/4/8 reversals (min/median/max),
  straight-grooved 6/8/12, helical 6/10/14. With that many crossings the first one
  after the peak is a groove, and `theta_sep` returns a plausible angle for the
  wrong feature. Not thresholded into a `nan` — the ranges overlap, a bare section
  reaching eight while a grooved one starts at six — so instead every row carries a
  **`crossings`** count and a run whose sections mostly exceed four warns. On a
  grooved body `reversed_fraction` is the number to read: it integrates the sign of
  the shear rather than hunting one crossing.
- **`DefConfig.viscosity()` *(new)***, sharing the material-chain walk with
  `density()`.

### 🐛 Sections were anchored to the mesh, not to the body

- `force_coeff --sectional` binned from the **first element centroid** rather than
  from the body's declared origin. That makes the slice edges a property of the
  discretisation: on a mesh whose element layers do not begin half a slice in, 96
  uniform layers land in slices of 1, 2 and 3 — measured at **252–756 elements
  against a uniform 504**, with about half the elements in the wrong slice, which
  reads as a spanwise variation and is not one. It also means two meshes of the
  same body get different slices, so their tables cannot be compared. Sections are
  now anchored at `domain.yml`'s origin, and a body that declares none says so.
  Unchanged on a mesh that happens to start half a slice in, which is why it was
  invisible on the bare cylinder.

### ✨ `field compute force_coeff`: Cd and Cl, normalised by what the case says

- **`field compute force_coeff` *(new)*** — the same pressure force `force`
  integrates, divided by a reference state: whole-body Cd/Cl per timestep, and
  with **`--sectional N`** the body cut into N spanwise slices with Cd/Cl for
  each, one table per timestep. This is the calculation that until now lived as a
  five-module script in a case's `binary/` directory, re-copied and re-edited per
  case.
- **The reference state is read, not typed.** `Cd = Fd / (½ρU²A)` needs four
  things no PLT holds, and the case already says all of them:
  - **ρ** from the .def, followed through its own chain of names —
    `elementGroup` → `elementProperty` → `materialModel` → `densityModel`;
  - **U and the flow direction** from `domain.yml` — the field's declared
    `velocity`, whose magnitude is U and whose direction is what drag is measured
    along; lift is perpendicular to it and to the span (`flow × span`);
  - **D, L and the span axis** from `domain.yml` — which is what `case domain` was
    for.

  The free stream is **declared, not read from the .def**. The nearest thing the
  .def has is `initField( velocity )`, and that is the *initial condition*: a case
  started from rest, or ramped up at the inlet, has one that says nothing about the
  flow the body ends up in — right often enough to be trusted, wrong quietly enough
  to matter.

- **Headers carry values, and the common block sits in `summary.csv`.** Each table
  states what a Cd was divided by as a number — `rho: 1000`, `q = 0.5*rho*U^2: 500`
  — rather than naming the file it was read from, since a `domain.yml` can be
  edited afterwards and a pointer to one says nothing about the numbers beneath
  it. The full reference block goes on `summary.csv`, which the run produces once;
  a `sectional_<step>.csv` carries four lines instead of twelve — which run, which
  step, and the single line needed to read its own rows. Each table names the area
  *it* used, so a one-file `--output NAME.csv` of sections says `D * dx` rather
  than the whole-body `D * L`. Where each number was read from is reported by `-v`.
  `--direction` and `--flow` override the two directions (`--flow` re-aims drag;
  U stays the declared magnitude); nothing else is overridable and **nothing is
  defaulted**. A body with no radius, or a field with no velocity, is an error
  naming the command that sets it, because a Cd normalised by a guessed diameter
  is wrong by exactly the factor nobody notices. Every number and its origin goes
  into the `#` header of each table written.
- **Validated against the case's own reference implementation.** `examples/`
  ships `sectional_Cd_Cl_<step>.csv` produced by the hand-rolled `binary/main.py`;
  the new command reproduces them to ~1e-9 relative — sectioning, axes, sign of
  lift and reference areas all agree. That comparison is a test.
- **`--zone` now resolves through `domain.yml`** for every `field compute`
  quantity: a body has three names and only the plttag is what a PLT calls it, so
  a name that is not a zone is looked up as a body before being called missing.
- **Output directories are named after the body**: with no `--output` (or one
  given with no name), a run writes to `<body>.forces` / `<body>.force_coeff` in
  the case directory. One place per body, so a case holding several does not have
  their tables collide, and a case organises itself without anyone inventing a
  name. The body is the one `--zone` names, resolved through `domain.yml` where
  there is one, so a zone `cyl` belonging to a body called `riser_body` writes to
  `riser_body.forces`. `--output NAME` is unchanged.
  *(Behaviour change: `field compute force` used to write nothing without
  `--output`. It now always writes.)*
- **No table on screen.** A run reports the path it wrote and nothing else. Every
  quantity writes a `summary.csv` holding exactly what the table held, so drawing
  it as well only invited the numbers to be read off a terminal instead of the
  file — and a run over forty timesteps scrolled the path out of view. `force_coeff`
  keeps its one-line Cd/Cl digest; `separation` keeps the warning when a body's
  sections reverse too often for `theta_sep` to mean anything.
- **`parse_blocks` reads unquoted block labels.** `initField( velocity )` writes
  its label bare where most of the .def quotes it; reading only the quoted form
  skipped the block silently, which is how the free-stream velocity went missing.
- **`DefConfig.density()` *(new)*** — the .def reader the above needs, following
  the chain rather than assuming a fixed key and returning `None` rather than a
  stand-in when a link is broken. There is deliberately no free-stream reader: see
  above.

### ✨ `case domain`: one name for a body, instead of four

- **`case domain` *(new)*** — a case names the same cylinder four times, in four
  vocabularies, and joins none of them up: `beamSolid( "beam_1" )` in the .def,
  `riser.cyl.srf` / `riser.cyl_BL.nbc` on disk, zone `cyl` in the PLT, and
  `outputTimeHistory( "riser_probe" )` writing along `riser.cyl_nodes.nbc`. So
  `field compute --zone cyl`, `case out --map cyl_nodes` and the beamSolid the
  displacements belong to are four names for one body, and only the person at the
  keyboard knows it. The command writes that join down once, in a **`domain.yml`**
  beside the .def, as a `field` and a list of `bodies` each carrying a **`name`**,
  a **`type`** (`beam` / `rigid` / `fixed`, the field is `fluid`), a **`geotag`**
  (the token in its geometry file names) and a **`plttag`** (its zone in a PLT);
  a body also carries **`geometry`** and **`outputs`** (the outputTimeHistory
  blocks written along it, each with the node file that orders its records), and
  the field a **`velocity`**. An entry resolves by *any* of its names, so
  whichever one a caller has to hand will find it.
- **It says where a thing is, not what it is made of.** A beam's stiffnesses and
  the fluid's density are not in it: the .def has them and the solver reads them
  from there, and a second copy would only drift. What *is* in it is what the case
  states nowhere — a body's **radius** and the field's **velocity**. Neither is a
  copy: the mesh has the shape but no number saying which diameter to normalise
  by, and the .def has no free stream at all, only an initial condition. Both are
  declared, and both start out `null`.
- **`--init` derives it from the case's own files.** The field is the first
  `elementGroup`, tagged from the element file it names (`riser.fluid.cnn` →
  `fluid`). Every `beamSolid` becomes a body, with origin, length and axis from
  `pnt1`/`pnt2`; its geotag comes from `surfaceOutputs` → `outputSurface` → the
  `.srf` that block names, and its outputs are the nodal `outputTimeHistory`
  blocks whose node file carries the body's tag (`riser.cyl_nodes.nbc` belongs to
  `cyl`; `riser.cylinder2.nbc` does not). plttags come from the zone names in the
  newest PLT under `binary/` — volume zone to the field, surface zone to a body —
  reading the header only, so it stays fast on a 500 MB file. A beam's **radius**
  is in the mesh, not the .def, so it is written `null` rather than guessed: a
  guessed radius silently rescales every coefficient normalised by it. Everything
  `--init` could not work out is printed as a note, including a body nothing
  records a history for and the velocity it will not guess at.
- **Editing:** `case domain body --list / --show NAME / --add / --remove NAME`,
  `case domain field --list / --show / --set`, with `--set key=value` taking
  dotted keys (`geometry.radius=0.5`) and reading the value as YAML, so `0.5` is a
  number and `[0, 0, 0]` is a vector. Anything else you want on an entry can be
  set by hand or with `--set`; `--init` simply does not invent it. Shorthands `--type --geotag --plttag
  --radius --length --origin --axis` write the same places. On `--add`, geotag and
  plttag default to the body's name and it says so.
- **Refusing to overwrite says when the existing file is from an older shape.**
  `--init` never overwrites, so a domain.yml written before `properties`/`source`
  were dropped stays as it was, and a fresh one looks different for no visible
  reason. The refusal now names the retired keys it still carries and says
  `--force` rewrites it.
- **`--check`** validates the file against the case: geotags against the geometry
  files present, plttags against the real PLT zones, every output's node file
  against what is on disk, types against the closed vocabulary, and every name/tag
  for collisions. Exits non-zero on an error. The
  errors it would raise are also reported straight after any edit.
- The `*` wildcard case works for `--list` and `--init` across the `.cases`
  registry; it is refused for edits, which would write the same body into every
  case.
- **`DefConfig.evaluate()` / `.resolved_variables` *(new)*** — `define{}` values are
  written in terms of each other (`SPAN = 12*DIA`, `EI = (4*PI^2 * ...)/(...)`), so
  a caller wanting a number has to follow the chain. It now can — which is what
  turns `pnt2 = {SPAN, 0, 0}` into a body 12 long — with `^` read as
  exponentiation rather than Python's xor, over an AST whitelist rather than
  `eval`. Non-arithmetic values (`fixFix`) and cycles give `None` rather than
  raising.
- **`parse_blocks()` *(new, in `def_parser`)*** — reads any `kind( "name" ) { ... }`
  block by matching braces by depth. The existing `\{([^}]*)\}` regexes cannot:
  a `beamSolid` body holds `pnt1 = {0, 0, 0}`, so the first `}` closes a vector and
  the parse ends four lines in, losing `bcType`, `activeDof` and `surfaceOutputs`.

### ♻️ Field command: Tecplot-free backend

- **Removed the Tecplot/pytecplot dependency** from `field`. PLT files are now
  read by a pure-numpy parser (`src/plt/fxplt.py`) — no Tecplot 360 license,
  and it works on Python 3.13+. Deleted `src/tecplot/`, the old
  `TecplotConverter`, and the duplicate `src/commands/field.py`.
- **`field info`** rewritten on the new backend; adds an **element-type / `nen`
  audit** that flags an 8-node brick mesh mis-written as 4-node tetrahedra
  (`simflow.config nen=4` → advises `nen=8`) and checks file-size consistency.
- **`field extract`** rewritten Tecplot-free: nodal variables with x/y/z
  subdomain filtering. Output by extension: **`.csv`** (tabular), **`.vtu`/`.vtk`**
  (a trimmed *mesh* carrying only the selected variables — cells kept, so it is
  contourable in ParaView), or **`.pvd`** (a time series of per-step trimmed
  meshes for a range). A bare `--output NAME` (no extension) creates a directory
  `NAME/` and writes the outputs inside it (`NAME/NAME.pvd` + per-step `.vtu`, or
  `NAME/NAME.vtu`); relative output paths are placed under the case directory.
  Supports a **timestep range** via
  `--t1`/`--t2` (or the `t1`/`t2` context): all PLTs in the range are
  consolidated into a single output with a `timestep` column/array; `--t1`
  alone (or `--timestep`) extracts one step. `--freq N` sub-samples the range to
  steps that are multiples of N. `--output` (alias `--output-file`) is required.
- **`field convert`** *(new)* — PLT volume zone → VTK `.vtu` (meshio), with
  `--nen` override, `--audit-only`, and an `--xmin…--zmax` **box crop** that
  exports a sub-region mesh (cells preserved).
- **`field check`** *(new)* — validate a produced file (`.vtu`/`.vtk`/`.vtp`, or
  a `.pvd` time-series collection): reports points, cells, bounds, and per-array
  ranges; for `.pvd` it lists timesteps, verifies every member file exists, and
  summarises one member. Flags empty files / NaN/Inf and exits non-zero on problems.
- **`field render <mode>`** *(new)* — pictures via **pyvista**, in two modes that
  differ only in the surface they cut out of the volume:
  - **`iso`** — an isosurface of a scalar (`--contour`, `--values`), the usual
    Q-criterion view of vortex tubes, coloured by another variable.
  - **`slice`** — a cut plane (`--normal` as an axis or a vector, `--origin`), or
    **`--slices N`** planes evenly spaced along that normal, placed strictly
    inside the mesh since a plane on a bounding face cuts nothing. A plane is
    invisible edge-on, so a slice defaults to a single view straight down its
    normal in parallel projection rather than iso's four.
  Both share the config-driven YAML (background, resolution, domain crop,
  threshold, camera orientation, and reusable camera frames from ParaView
  `.pvsm`/`.py` Save State or a saved `.yml`), and both auto-convert a case's PLT
  to a cached `.vtu`. `--write-template` writes the template for the mode asked
  for; a section belonging to the other mode is warned about rather than
  silently ignored, and a flag belonging to the other mode is an error.
  **`--output`** picks the format by extension: a bare `NAME` is the image
  prefix, `NAME.png` is that one image, and `.vtp`/`.vtu`/`.csv` write the cut
  surface itself with **no image rendered** — that path never constructs a
  plotter, so it works on a headless box without OSMesa.
- **`lambda2` as a contour variable, computed when the solver did not write it.**
  A vortex criterion is a function of the velocity gradient, so `lambda2` is
  derivable from U/V/W: the middle eigenvalue of S²+Ω² (Jeong & Hussain).
  `field render iso --contour lambda2 --values -1` computes it on demand — note
  it is **negative** in a vortex core, the opposite convention from
  `QCriterion`. Validated against the case's own QCriterion: correlation with
  −Q is 0.994, and 9.7% of nodes fall inside cores. It costs ~15s per timestep
  on 1.8M nodes, so it is **written back into the cached `.vtu`** (+5 MB) and a
  re-render is free; `input.cache_derived: false` turns that off.
- **`field compute lambda2 CASE --output NAME.vtu`** materialises it instead, for
  ParaView or anything outside FlexFlow. A nodal volume field, so unlike
  `compute force` it takes no `--zone`; a step range writes one file per step.
- **`field list`** *(new)* — the names you must know before you can use them, and
  which are not discoverable from your data. **`--color`** lists colormaps
  grouped by the kind of field they suit (diverging for signed quantities like
  velocity or lambda2, sequential for magnitudes, cyclic for phase), names the
  qualitative ones to avoid because a continuous field reads as banding, and
  gives the ParaView preset names that are accepted and translated. **`-v`**
  adds every installed colormap. **`--variables`** lists what can be computed.
- **`body:` / `--body ZONE`** — draw a surface zone alongside the isosurface, so
  the vortex tubes are seen against the body they shed from
  (`field render iso CASE --body cyl`). Colour, opacity and edges via the
  `body:` block in a config; a solid colour by default, since a second scalar
  bar competing with the isosurface's is rarely what was meant, or
  `body.variable` to colour it by a scalar. The zone is re-read **at every
  timestep** — a deforming riser moves, so a surface cached from one step would
  be drawn in the wrong place at the next. The camera frames the union of both,
  or a body spanning the domain would be cut off. When the isosurface comes out
  empty but a body is set, the body alone is still drawn: over a sweep those
  steps would otherwise be holes in the sequence.
- **`background: white` produced a black background.** `NAMED_COLORS["white"]`
  was `[1, 1, 1]` — *integers* — and pyvista reads an integer triple as 0-255,
  so white came out as RGB(1,1,1). `black` worked only because 0 is 0 either
  way, and `gray` only because it happened to be written as floats. The default
  background was the same literal, so **every render ever made had a black
  background**. Colours are floats throughout now, and `to_rgb` accepts either
  convention: anything above 1 is treated as 0-255, so `[255, 255, 255]` and
  `[1.0, 1.0, 1.0]` both give white.
- **`--no-vtp`** — images only. A `.vtp` of the cut surface is written beside
  each image by default (`output.save_vtp`), which is one more file per timestep
  and adds up over a sweep. The flag only turns it *off*, so it overrides a
  config that left it on without needing a config edit. The template now says
  what the setting costs, and notes that `output.prefix` is ignored — paths come
  from `--output` and the case directory.
- **An interrupted conversion no longer poisons the .vtu cache.** A render
  converts each PLT to a `.vtu` sidecar and reuses it when it is newer than the
  PLT — but a run killed mid-conversion left a *half-written* sidecar that was
  also newer, so every later run trusted it and failed inside VTK with
  `Error parsing XML ... no element found` followed by a misleading
  `Data array (U) not present`. Conversions now write to a temporary name and
  rename into place, so an interrupted one leaves nothing; an existing
  half-written sidecar is detected (a complete `.vtu` closes its `</VTKFile>`)
  and rebuilt rather than trusted.
- **A render error no longer gets blamed on the display.** The headless handler
  replaced *any* exception with "no display, and no working off-screen GL"
  whenever `DISPLAY` was unset — so a malformed config, a missing variable and a
  dead X server all read as the same problem, and the real cause was thrown
  away. The actual error is now always reported, with the headless note added
  underneath only as a possible contributing factor.
- **`--camera` given a render config is an error**, not a silent wrong picture.
  `load_camera` returned the whole config dict, whose `position`/`focal`/`up`
  are all absent, so the camera was left at VTK's default and a plausible-looking
  image came out of the wrong viewpoint with no warning. A frame without a
  `position:` is now rejected, and a file carrying config sections is named as
  such and pointed at `--config`. It is checked when the flag is read, so a bad
  camera stops the run before it converts a hundred PLT files.
- **`color.range` from a config is validated.** `range: [-0.5 0.5]` is valid
  YAML for a one-element list holding the *string* `"-0.5 0.5"`, which reached
  pyvista and failed there as `IndexError` with nothing pointing back at the
  file. The missing comma is now named.
- **A multi-step render says where it is** (`[7/100] timestep 350`). A hundred
  steps each converting a PLT and rendering can run for many minutes, and
  silence looks like a hang.
- **`--pick-camera FILE` / `--camera FILE`** — set the view once by eye and pin
  it across every timestep, which is what a Tecplot `.sty` is for.
  `--pick-camera` opens a window on one step; orbit to the view you want, close
  it, and that camera is written as a `.yml`. `--camera` renders from a saved
  frame: **one** image per step instead of the mode's default views, the camera
  identical in all of them. Picking needs a display and says so plainly when
  there is none (a virtual framebuffer does not help — you have to see it), so
  pick locally or over `ssh -X` and carry the file to the cluster.
  `--camera` also takes a ParaView **`.pvsm`**/`.py` Save State, and a view's
  `camera_file:` in a `--config` file takes any of the three.
- **`save_camera()` now exists.** `src/plt/camera.py` could read a `.yml` frame
  and its docstring advertised one "written by the GUI helper (save_camera)" —
  which was never written, so the format had no producer and the round trip was
  half a feature.
- **`--t1`/`--t2`/`--freq` render a whole range** — one figure per timestep in
  it, rather than a single step. The `t1`/`t2`/`freq` context feeds them, so
  `use t1:100 t2:500` then `field render iso` draws the sweep. (`--timestep`
  still takes one step; `field convert` keeps taking `--timestep` from `t1`.)
- **Output always goes in a directory under the case.** One run writes a file
  per camera view and a range multiplies that by the number of steps, so loose
  files named after the `.vtu` landed in the case's `binary/` among the PLTs.
  `--output NAME` now names the directory (`<case>/NAME/`, default
  `render_<mode>/`) and its extension picks what goes inside — `.png` for images
  only, `.vtp`/`.vtu`/`.csv` for the cut surface. Files inside are
  `<NAME>_<step>_<view>.png`, so a range sorts by step.
- **`--color-range MIN MAX`** fixes the colour scale. Without it the scale is
  taken from each surface as it is built, so the same variable gets a different
  scale at every timestep — two frames cannot be compared, and a sequence of
  them cannot be animated. Rendering a range without it is **warned about**.
  It applies to `slice` as well as `iso`, since the colouring is shared. Two
  space-separated numbers rather than `MIN,MAX`: argparse reads a lone `-0.5` as
  a value but `-0.5,0.5` as an option name, so the comma form would have
  rejected every range with a negative minimum. *(The same trap still applies to
  `field extract --probe -2.5,0,0`, which predates this and is not fixed here.)*
- **A case context no longer lands in the mode slot.** With `use case:X` set, a
  bare `field render` had the case injected at position 3 — but position 2, the
  mode word, was still empty, so the case slid into it and the command answered
  *"Unknown render mode /path/to/case"* instead of showing help. `field compute`
  had the same bug for its `quantity`, and `template script` for its type.
  Injection now requires every slot *before* the case to be filled.
- **A headless box gets a virtual framebuffer** when one is available: off-screen
  rendering still needs a GL context, and VTK prints *"bad X server connection"*
  without one. `xvfb` is started automatically if installed. The warning is
  cosmetic on a VTK that can fall back — images still come out — and when it
  genuinely cannot render, the error now names the ways out rather than leaving
  a raw VTK warning, including `--output NAME.vtp`, which needs no GL at all.
- **Nothing to render shows the mode's help**, not just a one-line complaint:
  `field render iso` with no case, no `--vtu` and no `input.vtu` is someone
  finding their way.
- **`field render --zone` now does something.** It was accepted and dropped on
  the floor: the conversion call never passed it on, so every render used the
  first volume zone whatever was asked for. The cached `.vtu` sidecar is named
  per zone (`<plt>.z<N>.vtu`), since a zone-specific conversion must not be
  handed back for the default one.
- **`use var:` / `use zone:` context** — set a default variable list / zone once
  and they're auto-injected into `field extract` (`--variables`, `--zone`) and
  `--zone` into `field convert`/`render`. A **`freq`** context injects `--freq`
  into `field extract` and `run post`. Shown in `pwd`, cleared via
  `unuse var`/`zone`/`freq`/`all`, with tab completion.
- **Fixed context injection scope**: `node`/`t1`/`t2` are now injected only where
  the target actually defines those flags — `data show` (node/t1/t2),
  `data stats` (node only), `plot` (node/t1/t2). They are no longer pushed into
  `field` commands (which don't accept them), and `t1`/`t2` are no longer pushed
  into `data stats`.
- **Dependencies**: removed `pytecplot`; added `meshio`, `pyvista`.

### ✨ New Features

#### `remote` — help per subcommand
- Every `remote` subcommand now has **its own help**, in a new
  `remote_impl/help_messages.py`: what the arguments mean, what is required,
  examples, and the notes that matter (remotes live in
  `~/.flexflow/remotes.json` with the **password in plain text**; nothing is
  contacted when a remote is added, so a wrong password only shows up on the
  first transfer; `remote modify` does not touch the base path).
- **A bare `remote add` prints that help** instead of `Error: remote name is
  required` — the error said what was missing but not what the command wants,
  and there was nowhere to read the flags. Same for `modify`, `delete` and
  `set-path`. An *incomplete* command (a name but no `--user`) still leads with
  what is missing, now naming each flag, and prints the help after it.
- **`remote add -h` showed the group help**, which listed all five subcommands
  and every flag any of them takes; it now shows `add`'s own.
- Both paths exit non-zero, so a command that did nothing does not report success.
- `--ip` is documented as an **IPv4 address**: the validator has always required
  four dotted octets, while the old help offered "IP address or hostname".
- Interactive tab completion knew the flags of `case out` and `field compute`
  but not the subcommand names themselves, so neither completed after `case ` /
  `field `. `field compute <TAB>` now offers `force` and `field render <TAB>`
  offers `iso`/`slice`, via the `_POSITIONAL_CHOICES` hook that already existed
  for `template` and had no `field` rows.

#### `case out` — a case's declared outputs, and maps that keep othd readable
- New **`case out`** subcommand (listed in `case --help`). **`--map`** writes
  one `othd.<block>.map` per `outputTimeHistory` block in the case's `.def` that
  names a file its records are indexed by:
  - **`type = nodal`** → `row, node, x, y, z` — the record's index, the mesh node
    it belongs to, and that node's **undeformed** coordinates from the mesh.
  - **`type = coordinates`** → `row, x, y, z` — the points the block asked for,
    read straight from its own probe file. No mesh is touched, and there is no
    node column: a requested point need not sit on one.
  - Any other type names no file to index its records by, so it is reported and
    skipped. The mesh file is only required when a nodal block is present, so a
    case of nothing but coordinates blocks maps without it.
- Why: a nodal history is written *positionally* — row k is the k-th node of the
  block's node file, with no id and no coordinate in the othd itself. Reading one
  back has therefore required the node file **and** the mesh coordinates, and the
  coordinates file is usually the largest input in a case (137 MB for a 1.8M-node
  riser) even when the output covers 49 nodes. With the map written, it can be
  deleted.
- Maps are named after the **block**, not its input file: two blocks may read the
  same node file at different frequencies, and naming by file put both on one
  path with the second silently overwriting the first. The name is also what the
  `.def` and the map header call the output, so the file agrees with its contents.
- Rows keep the source file's order, because that order is what indexes the othd —
  they are deliberately not sorted.
- Each map carries **`# othId: <n>`**, the output's index within the othd, so a
  reader holding two maps can tell which belongs to which block. Declaration order
  does not give it: an output whose input file is **missing or empty is not written
  at all**, and every id after it shifts down — on `BR0SG0U1P0`, `probe_dat.txt` is
  absent, so `"riser_probe"` is othId 0 rather than 1. The id is *predicted* from
  the `.def` and the files present rather than read from an othd, and the header
  states that basis: a reader that trusts a wrong id is worse off than one with
  none. When an input file is **newer than the case's othd files** — those were
  written without it, so their ids are lower — that is warned about and noted in
  the map.
- A `coordinates` point file is read as **`index x y z`** when it has four columns
  and the first reads as a row index, or `x y z` when it has three; the layout is
  checked rather than assumed, and anything else errors. Taking the first three
  fields of a four-column file turns the point `(0, 0, 3)` into `(1, 0, 0)` with
  nothing downstream able to detect it.
- A block whose input file is missing or empty is now **skipped rather than fatal**
  when scanning every block, matching what the solver does — naming it explicitly
  with `--map NAME` still errors. This also fixes a regression from mapping
  coordinates blocks: `case write --othd-map` had started failing outright on
  `BR0SG0U1P0`, whose `.def` references an absent `probe_dat.txt`.
- The coordinates file is read from the `.def`'s `nodeCoordinates` block rather
  than assumed to be `<problem>.crd`, and every map in a case is built from a
  single streamed pass over it. `--othd-map NAME` restricts it to one block, by
  block name or node/point-set name.
- **`--list`** prints a table of the case's `outputTimeHistory` blocks — *Name, File,
  OthId, Type, MapFile, Probe* — answering which blocks have maps yet and what
  each othId holds. It reads both sides: the blocks from the `.def`, the probe
  geometry back out of any map already written, since that is declared rather
  than derived. A missing input file is marked and its OthId shown as `--`,
  because the solver writes no record for it and later ids shift down. The table
  states that OthId is predicted, never presenting it as measured. `outputSurface`
  (which feeds the `.oisd`) is not covered yet.
  With the **`*` wildcard** (or `use case:*`) it surveys every case in the
  `.cases` registry as **one table with a Case column**, rather than one table
  per case: the question `*` asks is which cases still need mapping, and that
  is answered by scanning a column. A case it cannot read is reported under
  the table and does not end the run, and the title says how many of the
  registry actually made it in.
- Accepts the **`*` wildcard case** (including via `use case:*`), mapping every
  case in the `.cases` registry in turn. A case with nothing to map is *skipped*
  and one that genuinely fails is *reported*, and neither ends the batch — so a
  registry holding cases at different stages still gets the ones it can. The run
  exits non-zero only when no case could be mapped at all.
- **`--probe-type point|line|helix|surface|cloud`** declares how a probe set should
  be read — arc length along a line, axial position and angle along a helix, two
  coordinates on a surface, nothing shared between independent points — with
  **`--closed`** marking a curve that joins up.
  Recorded in the map as `# probe:` / `# closed:` and explicitly marked
  **declared, not derived**: it cannot be inferred from the coordinates (a dense
  grid snakes into a uniform-step path indistinguishable from a curve; rank alone
  does not separate a ring from a grid) and it is not in the `.def` or `.nbc`
  either. It applies to the maps a run writes, so `--othd-map NAME` gives
  different sets different types.
- `def_parser` gained `parse_output_time_history()` and `parse_node_coordinates()`,
  both of which strip `#` comments first so a commented-out block is never read
  as live.

#### `field compute force` — per-element pressure force on a surface zone
- New **`field compute <quantity> <case> --zone ZONE`** subcommand. `force` writes,
  for every surface element and every selected timestep, its centroid, **area**,
  **outward unit normal**, face pressure and the pressure force **−p n dA**:
  `timestep, element, x, y, z, area, nx, ny, nz, <Pressure>, Fx, Fy, Fz`.
  Without `--output` it prints the integrated totals per timestep instead.
- Areas and normals come from the **mesh itself**, so a grooved or otherwise
  non-circular section needs no special handling — no assumed cross-section, no
  `πD·dx` per-node area, no equal-chunk station binning. On the bare-riser case
  this removes a **2.1% bias**: allocating `πD·dx` across 49 stations covers 12.25
  units of span instead of 12.0, so the ends are double-counted.
- Normals are oriented **against the volume zone**: a body is a hole in the mesh,
  so each surface element belongs to exactly one volume cell, and that cell is on
  the fluid side. Verified unanimous over all 6,144 faces of the riser. Elements
  with no adjacent cell fall back to orienting the zone by its enclosed volume,
  and that is reported rather than assumed.
- The surface-to-volume mapping is built **once** and reused, since the element
  list does not change between timesteps (checked: byte-identical connectivity
  across `riser.100`…`riser.500`). If it ever does change, the command says so and
  rebuilds instead of silently trusting it.
- A bare **`--output NAME`** writes a directory under the case holding one
  `elements_<step>.csv` per timestep plus `summary.csv` (the per-timestep totals),
  instead of one combined table — the per-step split that post-processing scripts
  were doing by hand, and the part of that work which is general to any structure.
  Each file is written as its step is computed, so a long run is never held in
  memory. An extension still selects a single file: `.csv`, `.vtu`/`.vtk`, `.pvd`.
- **No Cd/Cl, no sectional binning, no reference length** — those need a flow
  direction and a reference area that belong to the user, and each is a sum over
  these rows. `.vtu`/`.pvd` output carries the values as **cell data** for viewing
  the force distribution on the deflecting surface in ParaView.
- Deliberate limitation, stated in the help and the CSV header: this is the
  **pressure (form) contribution only**. Viscous skin friction needs wall-normal
  velocity gradients from the volume mesh and is not included.
- New `src/plt/surface.py` (element geometry, face→cell matching, orientation) and
  `PltFile.load_connectivity()`, which reads a zone's elements without touching
  variable data.

#### Shared-variable (surface) zones — no Tecplot needed for surface data
- The PLT reader now **follows Tecplot variable sharing**. A zone that stores no
  data of its own — every variable flagged as shared from another zone, which is
  how FlexFlow writes a cylinder-surface zone riding on the volume zone's node
  array — is read by pulling each variable from the zone that owns it. Nothing has
  to be declared: the share is recorded per variable in the file's own data-section
  header, so `PltFile.variable_owner()` / `shared_from()` just read it.
- Such a zone is **compacted to the nodes its own elements cover** and its
  connectivity renumbered, so `field extract --zone cyl` yields the surface nodes
  (6,272 for the bare-riser case) rather than the whole 1.8M-node volume. This
  works for CSV, probes, and `.vtu` (a quad surface mesh for ParaView).
  `field extract --zone cyl` previously failed outright with *"carries no own data
  (variables are shared)"*; that error is now reserved for a zone whose variables
  are genuinely passive.
- **`field info --zones`** marks a zone that stores nothing of its own and names
  the zone it borrows from, so the arrangement is discoverable.
- A CSV extraction with **many nodes per timestep and no coordinate variable** now
  warns: without X/Y/Z a row cannot be tied to a point. Coordinates are still only
  written when asked for (`--variables X,Y,Z,Pressure`), and `.pvd` remains the
  option that keeps geometry and connectivity with the values.

#### `field extract --probe` — point probes and progress feedback
- New **`--probe X,Y,Z`** on `field extract`: instead of a box, sample the
  selected variables at fixed points — the usual way to pull a time signal
  (velocity in the wake, pressure at a gauge point) out of a run. Repeat the flag
  (or separate points with `;`) for several probes; give `X,Y` only on a 2D mesh
  and Z is ignored when matching.
- Each probe is **validated before any bulk data is read**: the coordinates are
  checked against the zone's bounds taken from the PLT header (the error names
  the offending axis and prints the domain box), and the requested variables are
  checked against the zone, which now says *"not available in zone 'X'"* and
  points at the volume zone when the variable exists but carries no data there.
  **`--probe-tol TOL`** allows slack for a probe sitting exactly on a boundary.
- Values come from the **nearest mesh node** by default; the output carries that
  node's index, coordinates and its distance from the probe, so what was sampled
  is visible. A warning fires when the nearest node is much farther than the mean
  node spacing (probe in a hole of the mesh). Points are located again every
  timestep, so moving/deforming meshes are followed correctly.
- **`--interpolate`** reports the value at the point itself instead, linearly
  interpolated inside the element containing it (VTK's probe filter via pyvista —
  the same as ParaView's *Probe Location*). Only a small box of mesh around the
  probes is handed to VTK, which keeps a time series 5–9x quicker than probing the
  whole zone. Needs connectivity, so a volume zone.
- Interpolated rows carry **`source`** in place of the nearest-node columns,
  saying where each value actually came from: `cell` (inside the containing
  element), `nudged`, or `node`. A probe meant to sit on a wall lands a hair
  *outside* the faceted boundary, where VTK finds no element at all and none of
  its tolerance settings help; such a probe is now stepped a fraction of a cell
  toward the interior until it lands inside one, and the displacement is
  reported rather than silently applied. A probe in a genuine hole of the mesh
  still falls back to its nearest node, and the warning now says so plainly —
  inside the bounds but in no element means inside the structure — with the
  nearest-node distance in units of mean node spacing.
- `--interpolate` **checks itself once per run**: a linear interpolant cannot
  leave the range of its own element's nodal values, so a violation means the
  cells are not what the file claims. New **`--nen`** on `extract` (as on
  `convert`) forces nodes-per-element for a brick mesh written as tetrahedra;
  it applies to the mesh outputs too.
- Probe output is a table of point values: `--output NAME.csv`, or **no
  `--output` at all** to print it on screen (the only mode where `--output` is
  optional). The probe coordinates are not repeated on every row — the case,
  zone, variables, sampling method and probe list head the file as `#` comment
  lines (`pandas.read_csv(path, comment='#')`), and the rows carry a plain probe
  number.
- **Progress bar** across timesteps for every `field extract` mode (csv, `.pvd`
  series, probes), and a spinner for a single large step, so a long extraction
  visibly makes headway. Skipped when output is redirected, with `--no-progress`,
  and with `--verbose` (which prints per-step lines instead).

#### `case upload/download --files` — carry a case's definition, not just its data
- New **`--files [PATTERNS]`** on `case upload` **and `case download`**, for the
  loose files in a case root rather than its data directories. On its own it takes the defaults
  `simflow.config,*.def,*.geo,*.map` — what defines the run, its settings, and any
  `othd.<set>.map` written by `case write`. They are globs, so the defaults hold
  whatever a case calls its problem.
- **`--files` without `--dir` uploads only those files.** The default directories
  include `binary/`, which is the opposite of a quick definition push; give both
  flags to send data and files together.
- Only files sitting **directly in the case root** are matched — a recursive glob
  would sweep up the very data `--files` exists to avoid (`binary/nested.map`
  matches `*.map` but is correctly left alone).
- Downloading matches the patterns against the **remote** listing, and drops
  remote subdirectories so a directory named like a pattern is never fetched as a
  file. The local case directory is created for the incoming files.
- Matching nothing is reported but not treated as a failure: a case that has no
  maps yet is not an error. File patterns are carried in the resumable transfer
  state, so `--resume` does not silently drop them, and the file target is counted
  alongside the directory targets so a files-only transfer reports as complete.

#### `case download` — fetch case directories from a remote
- New **`case download [case] --from REMOTE`** that pulls case directories
  (default `othd_files,oisd_files,binary`, override with `--dir`) from a
  configured remote server down to the local case via SFTP — the mirror image of
  `case upload`. Supports wildcard mode (`case download *` over `.cases`),
  `--remote-path` to override the remote base, and `--force` to create the local
  case directory when it does not exist. Honours the `use remote:<name>` context
  (injected as `--from`).

#### `set` command — program settings
- New interactive **`set`** command for program settings (separate from the
  data/analysis commands), extensible with future subcommands.
- **`set prompt --level N`** — show only the last N path components in the
  prompt (`0` = full path); `set prompt` shows the current value.
- Persisted to `~/.flexflow/settings.json`; tab completion for `set` / `prompt` /
  `--level`.

#### Command Chaining with Semicolons
- **Semicolon separator** - Chain multiple commands on one line
  - Example: `use case:Case005; data show --pendulum; plot --data-type pendulum`
  - Supports quoted strings: `plot --title "A; B"; data show`
  - Empty commands ignored (e.g., `cmd1;; cmd2`)
- **Smart tab completion** - Tab works correctly after semicolons
- **Context persistence** - Context set by `use` applies to all chained commands
- **Error handling** - Errors in one command don't stop the chain

#### Pendulum Data Support
- **`--pendulum` flag** - Added to `data show` command to display pendulum data
- **`pendulum` data type** - Added to `plot` command's `--data-type` option
- **New components** - Pendulum: displacement, velocity, acceleration, all
- **Pendulum plotting** - Time-series and FFT plots for pendulum data
- **Full documentation** - Help messages and examples updated

## Version 2.0.0 - Interactive Shell Release (2026-02-06)

### 🎉 Major Features

#### Interactive Shell Mode
- **Always-on REPL interface** - No more startup overhead between commands
- **Instant command execution** - Commands run 20x faster after initial load
- **Persistent command history** - History saved across sessions in `~/.flexflow/history`
- **Smart tab completion** - Complete commands, subcommands, and options
- **Professional UI** - Rich terminal formatting with colors, tables, and panels

#### File System Browsing
- **`ls` command** - List files with color coding and multiple formats
  - `ls` - Simple column view
  - `ls -l` - Long format with size, date, and type
  - `ls -a` - Show hidden files
  - `ll` - Alias for `ls -l`
  - `la` - Alias for `ls -a`
- **`cd` command** - Navigate directories
  - `cd <path>` - Change to any directory
  - `cd ~` or `cd` - Go to home directory
  - `cd ..` - Go to parent directory
- **`pwd` command** - Show current directory and case context
- **`find` command** - Search for FlexFlow case directories recursively
- **`tree` command** - Display directory structure with visual guides
  - `tree` - Show tree with depth 2 (default)
  - `tree <depth>` - Show tree with custom depth

#### Smart Case Detection
- Automatically identifies FlexFlow case directories
- Color codes cases in green in listings
- Detects based on:
  - Presence of `input/`, `output/`, `binary/` directories
  - Configuration files (`simflow.config`, `case.config`)
  - Data files (`.othd`, `.oisd`, `.plt`)

#### Case Context Management
- **`use <case>` command** - Set current case context
  - Automatically resolves relative and absolute paths
  - Injects case into commands when appropriate
  - Shows case name in shell prompt
- **Smart case injection** - Commands automatically use current case when set
  - `case show` - Uses current case
  - `data show` - Uses current case
  - `plot` - Uses current case
  - `field info` - Uses current case

#### Enhanced Shell Commands
- **`help` or `?`** - Show all available commands with descriptions
- **`exit` or `quit`** - Exit FlexFlow (also Ctrl+D)
- **`clear`** - Clear the screen (also Ctrl+L)
- **`history`** - Show command history (last 20 commands)

### 🏗️ Architecture Improvements

#### Code Refactoring
- **Minimal `main.py`** - Reduced from 133 to 32 lines
- **`src/cli/app.py`** - New application class with clean separation
- **`src/cli/interactive.py`** - Complete interactive shell implementation
- **Style guide compliance** - Following PEP 8 + Google Style Guide

#### Documentation
- **`STYLE_GUIDE.md`** - Comprehensive Python coding standards (400+ lines)
- **`INTERACTIVE_MODE.md`** - Complete interactive mode guide (500+ lines)
- **`BROWSING_GUIDE.md`** - File system browsing documentation (600+ lines)
- **Updated README.md** - Reflects new interactive mode
- **Updated docs/USAGE.md** - Enhanced with interactive examples

### 📦 Dependencies
- Added `prompt_toolkit>=3.0.43` - Powers the interactive shell

### 🎨 User Experience

#### Visual Enhancements
- **Color-coded file types**:
  - Blue - Directories
  - Green - Case directories
  - Magenta - Data files (`.othd`, `.oisd`, `.plt`)
  - White - Regular files
- **Smart prompt** - Shows current directory and case
  - Abbreviated paths for long directories
  - Home directory shown as `~`
  - Current case in brackets `[CS4SG1U1]`
- **Human-readable file sizes** - KB, MB, GB formatting
- **Formatted tables** - Rich tables for listings and information

#### Keyboard Shortcuts
- `Tab` - Auto-complete commands (partial path completion planned)
- `↑/↓` - Navigate command history
- `Ctrl+R` - Reverse search history
- `Ctrl+C` - Cancel current line (doesn't exit)
- `Ctrl+D` - Exit shell
- `Ctrl+L` - Clear screen

### 🚀 Performance
- **First command**: ~2 seconds (same as before)
- **Subsequent commands**: <0.1 seconds (20x faster)
- **Memory**: ~150 MB (persistent, more efficient overall)
- **No reload overhead**: All modules stay loaded

### 📝 Workflows Enabled

#### Quick Analysis
```bash
$ ff
flexflow → cd ~/simulations
flexflow ~/simulations → find CS4
flexflow ~/simulations → use CS4SG1U1
flexflow ~/simulations [CS4SG1U1] → case show
flexflow ~/simulations [CS4SG1U1] → plot --node 10
```

#### Cross-Project Comparison
```bash
flexflow /project1 → case show CS4SG1U1
flexflow /project1 → cd /project2
flexflow /project2 → case show CS4SG2U1
```

#### Exploration
```bash
flexflow → cd /data/new_simulations
flexflow /data/new_simulations → tree 2
flexflow /data/new_simulations → find
flexflow /data/new_simulations → ls -l
```

### 🔧 Technical Details

#### File Structure
```
src/
├── cli/
│   ├── app.py              # Application class
│   ├── interactive.py      # Interactive shell (900+ lines)
│   ├── registry.py         # Command registry
│   ├── help_messages.py    # Help system
│   └── completion.py       # Shell completion
├── commands/               # Command implementations
├── core/                   # Core data structures
└── utils/                  # Utilities

docs/
├── INDEX.md               # Documentation hub
├── USAGE.md               # Usage guide
└── technical/             # Technical docs

Root:
├── main.py                # Minimal entry point
├── STYLE_GUIDE.md         # Coding standards
├── INTERACTIVE_MODE.md    # Interactive guide
├── BROWSING_GUIDE.md      # Browsing guide
└── README.md              # Project overview
```

### 🔄 Migration

#### For Users
**Old way:**
```bash
ff case show CS4SG1U1
ff data show CS4SG1U1
```

**New way:**
```bash
ff
flexflow → use CS4SG1U1
flexflow [CS4SG1U1] → case show
flexflow [CS4SG1U1] → data show
```

#### For Scripts
**Old script:**
```bash
#!/bin/bash
ff case show CS4SG1U1
ff data show CS4SG1U1
```

**New script:**
```bash
#!/bin/bash
ff << EOF
use CS4SG1U1
case show
data show
exit
EOF
```

### ⚠️ Breaking Changes
- FlexFlow now always runs in interactive mode
- Direct command execution (`ff case show CS4SG1U1`) no longer supported
  - Must use heredoc or pipe for scripting
- Command history now in `~/.flexflow/history` instead of shell history

### 🎯 Future Enhancements

#### Planned for v2.1.0
- [ ] Tab completion for file paths
- [ ] Tab completion for case names
- [ ] `cd -` to return to previous directory
- [ ] Directory bookmarks
- [ ] Command aliases (custom shortcuts)

#### Planned for v2.2.0
- [ ] Multi-line command editing
- [ ] Syntax highlighting in commands
- [ ] Plugins system
- [ ] Custom themes
- [ ] Configuration file (`~/.flexflow/config.yaml`)

#### Under Consideration
- [ ] Scripting mini-language
- [ ] Batch operations
- [ ] Remote case access
- [ ] Case templates management
- [ ] Integrated plotting preview

### 🐛 Bug Fixes
- Fixed: Parser creation logic moved out of `main.py`
- Fixed: Module-level instantiation removed (style guide compliance)
- Fixed: Case context now properly resolved to full paths
- Fixed: System exit codes properly handled in interactive mode

### 📚 Documentation

#### New Documents
- `STYLE_GUIDE.md` - Python coding standards
- `INTERACTIVE_MODE.md` - Interactive shell guide
- `BROWSING_GUIDE.md` - File browsing guide
- `CHANGELOG.md` - This file

#### Updated Documents
- `README.md` - Now reflects interactive mode
- `docs/USAGE.md` - Enhanced with interactive examples
- `docs/INDEX.md` - Updated structure

### 👥 Contributors
- Architecture design and implementation
- Interactive shell with prompt_toolkit
- File system browsing commands
- Smart case detection
- Comprehensive documentation

### 🙏 Acknowledgments
- **prompt_toolkit** - Excellent readline replacement
- **rich** - Beautiful terminal formatting
- **Python community** - For PEP 8 and style guidelines

---

## Version 1.x (Previous)

### Version 1.0.0 - Initial Release
- Basic command-line interface
- Case analysis commands
- Data inspection
- Plotting capabilities
- SLURM job submission

---

**For complete documentation, see:**
- [Interactive Mode Guide](INTERACTIVE_MODE.md)
- [Browsing Guide](BROWSING_GUIDE.md)
- [Usage Guide](docs/USAGE.md)
- [Style Guide](STYLE_GUIDE.md)
