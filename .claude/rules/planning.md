# Planning

- `plan/phases.md` is the task list, in repokit's plan format (summarised in `plan/README.md`): each phase
  has a `Status`, a `Done when` line and tasks `- [ ] T<N>.<k> text`. Task IDs are never
  renumbered or reused.
- A task is one commit's worth of work. Split anything larger.
- Tick a task only through `repokit task done`, which ticks it in the same commit as its
  work. Never edit a checkbox by hand.
- After editing the plan by hand (new phases, tasks, rewording), run
  `repokit plan check` and fix every error.
- Run `repokit status` at the start of a session to find the current phase and task.
- Add phases and tasks with `repokit phase add` and `repokit task add`, which pick
  numbers never used before. Prefer a "Done when" that is a command in backticks.
- Start a phase with `repokit phase start <N>` and finish it with
  `repokit phase finish <N>`, both after asking the user. A phase is `done` only when
  its "Done when" check passes; never pass `--confirmed` unless the user said it holds.
- Decisions in `plan/decisions.md` are not reopened; new questions go in
  `plan/questions.md`.
- Use the `phase-plan` skill to produce or revise a phase breakdown, and ask the user to
  confirm it before implementing.
