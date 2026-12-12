# Git workflow

The plan is `plan/phases.md`, managed with `repokit`; see `planning.md`.

## Plan first

- There is one plan file. Do not create other plan files.
- Before building any new feature, add it to the plan as a **phase** split
  into **tasks**. Then build it.
- A phase is one feature or one coherent piece of work. A task is one step of
  it that can be committed and checked on its own.

## Who does what in git

The user creates branches, merges them, pushes and opens pull requests.
Claude does none of these, even when asked in passing, unless the user says
so for that one action. A yes to `repokit phase start <N>` is such a word
for that phase's branch.

- **Each phase is built on one branch**, named `phase<N>-<topic>` as in the
  plan. Small fixes outside a phase: `fix-<topic>`.
- **Start of a phase:** check `git branch --show-current`. If it is `main`,
  or a branch already merged, stop: ask whether to run
  `repokit phase start <N>`, or give the user the branch name to create. Do
  not edit before the phase's branch is checked out.
- **No commits on `main`**: the hook in `.githooks/` blocks them (enable it
  once per clone with `git config core.hooksPath .githooks`). It also stops
  the commit that ends a conflicted merge; the user passes `--no-verify` for
  that one.
- Never start an unrelated feature on the branch in progress; say so and let
  the user merge it first.
- **Conflicts:** when the user has a merge or rebase in progress and asks,
  Claude resolves the files, stages them and runs the tests. The user makes
  the merge commit.
- `prompt.md` and `bug-report.md` in the repo root are the user's notes. They
  stay untracked; never stage them.

## Commits

- **One commit per task**, made with `repokit task done <ID> -m <summary>`,
  which ticks its box in the same commit. A commit never mixes tasks; a long
  task may have earlier plain commits that start with the ID.
- Messages are plain: what changed, in the style of `git log`, after the ID
  (`T9.1: ...`). No mention of Claude and no `Co-Authored-By` trailer.

## Testing

- Claude runs `python3 -m pytest tests -q` before each commit that
  changes code, and a dummy case plus a test for every fix.
- The user tests on the cluster and real data, and reports what is wrong in
  `bug-report.md`. At the start of a session Claude reads it, fixes what is
  open, and notes the commit beside each entry. An entry is closed by the
  user, after trying it again.

## Before a commit

- Run `python3 -m pytest tests -q` when code changed.
- A user-visible change gets an entry under `## Unreleased` in `CHANGELOG.md`.
