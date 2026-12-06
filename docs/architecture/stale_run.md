# Files of an earlier run: what `auto` uses today

Written for Phase 57. It records how `auto` (and `case check plt`) tell a
current file from one of an earlier run now, and where that stops working.

## What is known

- `restartTsId` (T): from `simflow.config`, only when `restartFlag` is on
  (`observe.py`, `snap.restart_tsid`).
- The run's start time: `snap.main_start`, the start of the newest ended main
  job, from sacct (`observe._newest_main_start`).
- The solver's step: `snap.live`, the first and last step of the live
  `riser.othd` in the run directory. It exists only while the run directory
  holds that file.
- Times of files: local PLT times (`binary_time`), remote times
  (`cloud_mtime`) and when `auto` itself sent a file (`sent_at`).

## How a file is called "of the earlier run" today (`decide._restart_view`)

| What | Rule | Needs |
|---|---|---|
| Restart set (rst) | step > max(T, last live step) | `snap.live` |
| PLT on the remote or here | step > T and not written after `main_start` | `restarted` |
| `case check plt` | PLT older than the newest `.out`/`.rst` of a later step (`_stale_plts`) | files still in the run directory |

`restarted` is true only when the live `riser.othd` starts within 5 steps of T
(`0 < live[0] - T <= 5`), no restart is queued, and `main_start` is known.

## Where it stops working

1. **No live history, no staleness.** After the main job ends, the run
   directory's `riser.othd` is archived (`riser6`), so `snap.live` is `None`.
   Then `stale_rst` and `restarted` are both false: every set counts, and the
   old run's 10950 becomes "Complete: newest 10950" (seen 2026-12-06,
   `CS4SG3U4P0`).
2. **Only the step is used for restart sets.** A set above the solver's step is
   stale; one below it is trusted, even when it is older than the restart.
   A reset to step 1 over a run that reached 10950 leaves old sets at 6000,
   6500 and so on that the new run has not reached yet.
3. **Only T is used, and a reset to 0 has none.** After a reset, `restartFlag`
   is off, so `restart_tsid` is `None` and nothing is stale at all.
4. **The remote is judged only from PLT times.** Restart sets and history
   parts on the remote are never compared with the run's start.
5. **Nothing records a reset.** `.restarts` holds restarts, not the time of
   the run's start.

## What the next tasks build on

A run's start time (`main_start`, or a declared time) and the step it started
from. A file is of an earlier run when its step is above the start step and its
time is before the run's start. It does not need the live history, so it holds
after the job ends.
