# Plan

| File | What |
|---|---|
| [phases.md](phases.md) | The phases, each with a goal, a "Done when" line and checkbox tasks |
| [observations.md](observations.md) | What was found while working, newest first |
| [decisions.md](decisions.md) | Decisions taken; not reopened |
| [questions.md](questions.md) | Open questions and proposed features |

## The format of phases.md

```markdown
## Phase 2: Short title
Branch: phase2-topic · Status: in progress
Done when: `python -m pytest`

Free text: the goal, notes.

- [x] T2.1 A task done in one commit
- [ ] T2.2 A longer task, whose text
  continues on lines indented by two spaces
```

- `Status` is `proposed`, `planned`, `in progress` or `done`; `Branch` is required from
  `planned` on: `phase<N>-<topic>`, or `stacked` for a phase built on several branches
  `phase<N>/<topic>` (one pull request each). Fields may share a line, separated by
  ` · `.
- Task IDs are `T<phase>.<k>` and are never renumbered or reused.
- A `Done when` written as one command in backticks is run by `repokit phase finish`.
- `repokit` changes only checkboxes, the `Status` value and lines it adds; everything
  else may be edited by hand (then run `repokit plan check`).

The full description is in repokit's `docs/plan-format.md`.
