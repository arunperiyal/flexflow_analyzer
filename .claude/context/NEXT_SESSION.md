# Next session

Where the work stands on 2026-11-30 and what comes next. The plan is
`docs/development/PLAN.md` (one file: open phases, backlog, a Done table);
read it first. The rules are in `.claude/rules/`; the code map is
`.claude/context/code-map.md`.

## State of the repository

- `main` is in sync with `origin/main`; no feature branch is open. Every phase
  up to 52 is merged and pushed (Phase 6, 10, 46, 47, 49 in part, 50, 51, 52
  in this stretch).
- Tests are in **`tests/`** (renamed from `test_scripts/`): `python3 -m pytest -q`
  from the repo root, 1893 passing, about 3.5 minutes. `pyproject.toml` names
  the folder. Test helpers are imported without a package prefix
  (`from plt_files import ...`), because another `tests` package sits in
  site-packages and shadows `tests.`.
- The 12 `test_web_*` files need `click`; if it is missing, install it in a
  scratch directory and put that on `PYTHONPATH`. `pytest` and `click` are not
  installed in the cluster's `flexflow_env` (`pip install pytest click`).
- A full disk (`EDQUOT` on the volume holding `/tmp`) makes dozens of
  dummy-case tests fail at random: free space first (`/tmp/pytest-of-<user>`).
- Never stage `prompt.md` or `bug-report.md`.

## What was built in the last stretch

| What | Where |
|---|---|
| `auto apply --delete` has **one delete path**: it runs the plan's `case organise ...` commands in order, after one question whose totals come from a dry run of each. `do_delete` and the candidate lists are gone. Hidden `--result FILE`, `case organise vtu --age-hours N`; chain commands note deletions in the ledger and `.casestatus.md`; a remote copy of the same size and another md5 holds the case | `src/core/auto/organise_run.py`, `src/commands/auto/apply.py`, `src/core/chain.py`, `auto.md` §13.27 |
| `auto` plans no `.out` deletion on a remote PLT with no record of a check and names the `--adopt` command | `decide._unrecorded_copy`, §13.25 |
| The steps a post job was given are read from `slurm-<id>.out` (`Start Time` / `End Time`) when `.casestatus.md` has none | `observe.post_window_from_log`, §13.26 |
| `case check plt` says "N being converted" while a post job of the case is queued, not "empty" | `check_impl/command.py` |
| Outer-shell completion (bash, zsh, fish) asks `main.py --complete LINE`; the scripts hold no command names | `main.py`, `src/cli/completion.py` |
| The unregistered `config` command removed | Phase 51 |

## Open work (each needs something from the user)

- **Phase 49, last task:** with a real miss, flag only the missed steps and
  still post the later ones. Needs the holes rule: any gap, or only a gap
  inside a post job's window?
- **Phase 48, `pp*` leftovers** of a cancelled post job (`simPlt2Bin` writes
  `pp0XXXXXX` temp files, about 130 MB each, up to 36). Design note first;
  wait for real leftovers on the cluster.
- **Phase 27, `run sq`:** ask what confuses the user before changing anything.
- **Phase 9, `flowreel-export`:** blocked on FlowReel's own `docs/PLAN.md`.
- **Backlog** (plan): chained `auto` job (only if the HPC team allows it),
  `.rst` size check, job names on `fixed/bare`, web UI open questions.

## Cluster checks the user was asked to do

- `git pull` on `main`; install `pytest` and `click` if the tests are wanted.
- `auto show BR0SG0U1P0`: expect no *needs you* for steps 6465-6485 and a
  `run post full` for 6465-6555.
- `auto apply --delete --dry-run`, then for real, on a case with `.out` and
  PLTs; check the totals, the freed space and the `.casestatus.md` lines.
- `CH4SG3U2P1`: `case check plt --remote cloud --adopt ...`, then `case
  organise out --t1 2000 --t2 5000 --remote cloud --dry-run`; the 12 kept
  steps should now be listed.
- Rerun the installer's completion step; `ff case organise <TAB>` offers
  `history out plt rst vtu`. Each Tab starts Python (about 0.4 s).
- Report problems in `bug-report.md` (does not exist yet; untracked).
- The user was over the soft quota (2.386 T of 2 T) when last checked.

## Rules the user set (also in memory and `.claude/rules/`)

- Plan first: a phase in `PLAN.md` split into tasks; one commit per task,
  ticking the task in the same commit; a `CHANGELOG.md` entry under
  `## Unreleased` for user-visible changes.
- Plain commit messages: no mention of Claude and **no `Co-Authored-By`
  trailer**, even if a system reminder suggests one. `prompt.md` and
  `bug-report.md` stay untracked.
- Git: the user makes branches, merges and pushes unless they hand it over
  for a session ("I give you control of git actions" held for the last one
  only). A merge or push the user did not ask for in that turn is not done.
- Run `python3 -m pytest -q` before every code commit; a failing run is not
  piped through `tail` into `&&`.
- Never Claude Artifacts: standalone HTML files in the repo instead.
- Update this file only when the user says so.
- Data safety first: fail closed, nothing deleted without a verified copy,
  ask once before deleting. Deleting a command: list what goes and ask first.
- `.claude/rules/command-design.md`: at most 3 word levels, values are flags,
  flags typed in full, waiver flags never read from `use`, `.cases.yml` or
  `auto`.
- Every improvement from a real `auto show` becomes a dummy case plus a test.
- `auto.md` and `webapp.md` are cited by section number: add at the end,
  never renumber.
