# CLAUDE.md

Caspian: a command-line shell (`ff`) and a Flask web UI for creating,
running and analysing FlexFlow riser simulations on an HPC cluster. Python,
built on the `shellkit` shell framework.

## Commands

```bash
python3 main.py                 # the interactive shell
python3 main.py case show C1    # one command
python3 main.py --ui            # the web UI
python3 -m pytest tests -q
```

## Working on the plan

The plan is managed with `repokit`; the `repokit` skill has the details:

- The SessionStart hook prints `repokit status --brief`; run `repokit status` for more.
- Finish a task with `git add <its files>` then `repokit task done <ID> -m <summary>
  [-m <paragraph>]`. Do not tick boxes, change a Status or write task commits by hand.
- Add tasks and phases with `repokit task add` / `phase add`; `repokit plan check`
  after any hand edit of `plan/phases.md`.
- Findings: `repokit observe`, committed with the work that found them.
- Ask the user before `repokit phase start`, `phase finish` (and never pass
  `--confirmed` without a yes), and any push or merge.

## Rules

Loaded from `.claude/rules/`:

- `git-workflow.md`: plan first; the user makes branches, merges, pushes and
  PRs, Claude commits one task at a time and resolves conflicts; the user
  tests and reports in `bug-report.md`; plain commit messages.
- `planning.md`: the task list in `plan/phases.md`; decisions in
  `plan/decisions.md`, open questions in `plan/questions.md`.
- `observations.md`: what was learned while working goes in
  `plan/observations.md`.
- `documentation.md`: docstrings, README and `docs/` follow the public interface.
- `output.md`: no Claude Artifacts; where documents go.
- `command-design.md`: at most 3 levels of words, values are flags (`--case`,
  `--name`), `use` fills what is left out and a typed flag wins, flags typed in
  full, deleting commands list and ask first.

## Where to look

| For | Read |
|---|---|
| Where code is and how a command is laid out | `.claude/context/code-map.md` |
| The plan: phases and tasks | `plan/phases.md` (format: `plan/README.md`) |
| Documentation index | `docs/README.md` |
| Design of `auto` and the web UI | `docs/architecture/auto.md`, `docs/architecture/webapp.md` |
| Bugs the user found testing (untracked) | `bug-report.md` |
| Notes handed over from the last session | `.claude/context/NEXT_SESSION.md` |
