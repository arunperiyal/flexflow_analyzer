---
name: phase-plan
description: Split a phase into commit-sized checkbox tasks in plan/phases.md, on one branch. Use before starting a phase.
---

# Phase plan

1. Read the phase in `plan/phases.md`, `plan/decisions.md`, `plan/questions.md` and
   the format in `plan/README.md`.
2. Break it into small tasks, each one commit-sized, in the order they will be done,
   as `- [ ] T<N>.<k> text` with `<k>` from 1. Include the tests, validation and
   documentation tasks the repository's rules ask for (for research code: validation
   against known results, and the theory kept in step).
3. Write them under the phase, keeping its title and "Done when" line; add
   `Branch: phase<N>-<topic>` and set `Status: planned`.
4. Run `repokit plan check` and fix every error.
5. Commit on that branch, then ask the user to confirm the breakdown before implementing.
