---
name: repokit
description: Work through plan/phases.md with repokit - find the current task, finish tasks in one commit, add tasks and phases, log observations, start and finish phases. Use in any repository that has plan/phases.md, at the start of a session and whenever a task is finished or the plan changes.
---

# Working with repokit

The plan is `plan/phases.md`. repokit edits it; do not tick boxes or change a
`Status` by hand. Every command takes `--json` (results and refusals both carry
`"ok"`) and the ones that change something take `--dry-run`.

## At the start of a session
- Read the `repokit status --brief` lines the SessionStart hook added, or run
  `repokit status`. Work on the **Next** task of the current phase, on the phase's
  branch. Deal with warnings first (wrong branch, uncommitted changes, plan errors).
- When something about the setup seems off (no hook, plan not found), run
  `repokit doctor`; it names each problem and its fix, and changes nothing.

## Finishing a task
1. Do the work; run the tests the repository's rules ask for.
2. `git add` the task's files (only them).
3. `repokit task done <ID> -m "<summary>" -m "<why, and which tests were run>"`.
   It ticks the box and commits everything staged in one commit `<ID>: <summary>`.
   If it refuses, fix the cause it names; never tick the box by hand instead.

A task that needs several commits: earlier ones with plain `git commit`, the message
starting with `<ID>: `; the last one with `repokit task done`.

A stacked phase (`Branch: stacked`) is built on several branches `phase<N>/<topic>`,
named in the plan above each group of tasks: do a task on its group's branch, made as
the repository's git rules say (often stacked on the previous one, one pull request
each). The commands accept any `phase<N>/` branch of the phase.

## Changing the plan
- New task: `repokit task add <N> "<text>"` (next unused ID; a proposed phase
  becomes planned).
- New phase: `repokit phase add "<title>" --topic <topic> --done-when "<check>"`.
  Prefer a `Done when` that is a command in backticks, so `phase finish` can run it.
- After any hand edit of the plan: `repokit plan check`, and fix every error.
- Splitting a phase into tasks: use the `phase-plan` skill, then ask the user to
  confirm the breakdown before starting.
- These commands do not commit; commit plan changes with the related work. A phase
  planned on `main` (where commits are blocked) is committed by `phase start`, which
  carries the uncommitted plan onto the new branch.

## Observations
Something learned that the code and history do not show (a bug's cause, a
convergence rate, a surprising number): `repokit observe "<title>" -m "<what was
seen>" -m "<evidence>" -m "<what it means>"`, staged with the work that found it.

## Ask the user first
These are decisions or outward-facing; ask, and run them only after a yes:
- `repokit phase start <N>` (creates or switches branch, commits).
- `repokit phase finish <N>`, and **never** pass `--confirmed` unless the user said
  the `Done when` check holds. If it reports files its check changed, ask whether to
  commit or discard them.
- Any `git push`, merge into `main`, pull request, or force-push.
- `repokit new --remote` (creates a GitHub repository), `repokit adopt --settings`
  (makes Claude run a command at every session start), and `adopt --take` (replaces a
  rule or skill the user may have edited on purpose).
