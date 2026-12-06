# Files of an earlier run

Phase 57. A case is sometimes computed again: restarted from an earlier step,
or reset to step 0 (a wrong geometry, a new parameter). The files of the run
before stay on disk and on the remote, and look like the new run's. This is how
`auto` tells them apart, and what is done about them.

## The rule

A run begins at a step S at a time T. A file for a step above S that was
written before T belongs to an earlier run: the new run computes that step
again. The rule is in `src/core/auto/stale.py` and needs no live history, so it
holds after the job has ended.

| Boundary | Step S | Time T | From |
|---|---|---|---|
| The newest main job | `restartTsId` (`restartFlag` on), or 0 (`restartFlag` off) | its start (sacct) | `observe.py`, `run_boundary` |
| A declared reset | 0 | the time given | `case status update --since`, `run_since:` in `.casestatus.md` |

A file is old when **any** boundary says so. A restart with no `restartTsId`
(the solver takes the last written set), or a case with no job start on
record, has no boundary of the first kind: nothing is called old.

Times used: local restart sets (`snap.rst_time`, the oldest part of a set, so a
set the new run has overwritten only in part still counts as old), local binary
PLTs (`binary_time`), the remote listing (`cloud_mtime`).

## What `auto show` does with it

- Old restart sets and PLTs are not "present", not "newest", not kept as the
  newest sets, not sent. They are listed as an old run, and old PLTs (here or
  on the remote) are posted again.
- It names the step to restart from (`run main restart --case C --time N`, N
  the newest complete set of the run itself), also while a post job runs. Then
  it is a note: submit after the post job ends, since the main job archives the
  run directory's output first.
- The older check that works from the live `riser.othd` (sets above the
  solver's step, PLTs after a restart, `case check plt`) is still there and
  adds to the rule above.

## What `run main` does

Before submitting it finds the restart sets above the step the run starts from
(`reset` is 0, `restart --time N` is N, a plain submit follows
`simflow.config`; `restart` without `--time` takes its step from the files and
is not judged). It lists them with their size and asks whether to delete them
(`y`, `N` keeps, `a` aborts). `--delete-above` answers yes, `--dry-run` only
lists, and nothing is deleted while a main job of the case is queued or
running. `--yes` does not delete: it only skips the restart question.

## Declaring a reset nobody recorded

Nothing writes down that a case was reset. Give the time once:

    case status update --case C --since '2026-12-02 09:30'

Files written before it are an earlier run's, also for steps below the restart
step. A second declaration replaces the first; remove the `run_since:` line of
`.casestatus.md` to withdraw it.

## Not covered

- A PLT that `auto` itself sent after the declared time but before the newest
  main job started is still read as old; the cost is one more post, never a
  wrong skip.
- Cloud restart sets and history parts are not compared with the run's start.
  Only PLTs are, because only their times are in the remote listing.
- Clocks: the times of the cluster (files, sacct) and of the remote are
  compared as they are, with no allowance for a difference between them.
