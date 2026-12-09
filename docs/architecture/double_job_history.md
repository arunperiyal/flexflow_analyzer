# History files written by two jobs of one case

Seen on `CS4SG3U5P0` (2026-12-04). Two main jobs were submitted for the same
case at the same second and both wrote its `riser6.othd` and `riser6.oisd`.

## What the files hold

`sacct` (`JobName=mainCS4SG3U5P0`):

| Job | Start | End | State |
|---|---|---|---|
| 1257563 | 2026-12-04 09:48:56 | 2026-12-07 09:49:21 | TIMEOUT |
| 1257564 | 2026-12-04 09:48:56 | 2026-12-04 10:38:45 | CANCELLED |

The `tsId` lines of `othd_files/archive/riser6.othd` (the `oisd` file has the
same shape):

```
5651 5651 5652 5652 ... 5661 5661     both jobs, in step, one block each
5662 5663 5662 5664 5665 5666 ...      job A at 5662 and 5663, job B's 5662, then A alone
```

- A step is written **twice** for 5651 to 5661, once by each job.
- One step goes **backwards** (`5663 -> 5662`): job B wrote its last block,
  5662, after job A had written 5663. From 5664 on there is one block per step.
- The blocks are **whole**. The `tsId` lines are 304 lines apart through the
  whole stretch, so each job wrote complete blocks: the damage is order and
  duplicates, not values cut in the middle.
- The very first block is 306 lines, not 304: the **second job's header**
  (`mask`, `nOths`, 2 lines) was written when it opened the file, after the
  first job's first block. `check_file` read it as part of that block ("1
  step(s) with an unusual layout (tsId 5651)") and refused the file, so the
  reader now ignores a header repeated at the end of a block, and a cleaned
  file does not copy it.

- In the `oisd` file the header came twice **before** the first block
  (`nOsfs 1`, `nOsfs 1`: both jobs opened the file before either wrote a
  step), so it differed from the one-line header of the older runs and `clean`
  refused to join them. A header that is its own pattern repeated is read as
  that pattern.

## Why `history clean` fails

It reads a step going back as a restart of the run and a step seen twice as a
broken file, so it cannot write one run out of it.

## Rule for the cleaner

The file is read as **interleaved streams**, not as a sequence:

1. Each block goes to the stream whose last step is below it and closest to it
   (a new stream starts when no stream fits).
2. The stream that **reaches furthest** is kept; the others are dropped, with
   their step range reported. Here the kept stream is job A's (it runs on to
   the end of the file), the dropped one is job B's (5651 to 5662).
3. A real restart (a step far below, not within the steps a stream is behind)
   still starts a new run, as before.

The kept stream is the one whose restart and PLT files carry on, so history
and files agree. Keeping "the first block of each step" was not chosen: the
first block can be the cancelled job's.

## What this does not repair

Both jobs also wrote restart sets and PLTs for the steps they shared. The
cleaner only reports it: for `CS4SG3U5P0` the steps 5651 to 5662 of `.rst`
and `.plt` may be a mix of the two jobs, so a restart is safer from a step
before the first duplicate.

`run main` (a main job already present is refused), `run sq` and `auto show`
(warnings) are there so it does not happen again.
