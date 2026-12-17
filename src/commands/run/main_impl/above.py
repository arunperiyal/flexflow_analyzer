"""`run main`: the restart sets a submission would leave above its start step.

A run that starts from step S computes every step above S again. The restart
sets of those steps are the earlier run's, and until the new run overwrites
them they look like the newest sets (Phase 57, docs/architecture/stale_run.md).
This lists them before the job is submitted and asks whether to delete them.
"""

import re
from pathlib import Path
from typing import Dict, List, Optional


def start_step(cfg, args) -> Optional[int]:
    """The step this submission starts from, or None when it cannot be known
    (a restart from the last written file takes its step from the files)."""
    if getattr(args, 'reset', False):
        return 0
    if getattr(args, 'restart', None):
        return int(args.restart)
    if getattr(args, 'restart_last', False):
        return None
    if cfg.restart_flag:
        return int(cfg.restart_tsid) if cfg.restart_tsid is not None else None
    return 0


def restart_sets(run_dir: Path, problem: str) -> Dict[int, List[Path]]:
    """{step: its .rst part files} of the run directory."""
    pattern = re.compile(rf'^{re.escape(problem)}\.(\d+)_\d+\.rst$')
    sets: Dict[int, List[Path]] = {}
    if run_dir and run_dir.is_dir():
        for f in run_dir.iterdir():
            m = pattern.match(f.name)
            if m:
                sets.setdefault(int(m.group(1)), []).append(f)
    return sets


def _size(files) -> int:
    total = 0
    for f in files:
        try:
            total += f.stat().st_size
        except OSError:
            pass
    return total


def _main_job_active(case_dir) -> bool:
    from ....core import slurm
    if not slurm.available():
        return False
    try:
        return any(j.kind == 'main' and j.active for j in slurm.case_jobs(case_dir))
    except Exception:
        return False


def _follows_a_main_job(case_dir, args) -> bool:
    """`run main --watch --dependency ID` with ID a main job of this case."""
    wanted = getattr(args, 'dependency', None)
    if not (getattr(args, 'watch', False) and wanted):
        return False
    from .guard import active_main_jobs
    return any(str(j.jobid) == str(wanted) for j in active_main_jobs(case_dir) or [])


def check_above(case_dir: Path, args, console, dry: bool = False) -> bool:
    """List the restart sets above the start step, offer the newest set of the
    run when the restart is from an earlier step, and ask before deleting.
    False when the user chose to abort; True otherwise (also when nothing is
    above)."""
    from ....core.simflow_config import SimflowConfig
    from ....core.auto.decide import steps_text
    from shellkit.builtins.files import format_size

    if _follows_a_main_job(case_dir, args):
        return True             # the follow-on picks its own restart step
    try:
        cfg = SimflowConfig.find(case_dir)
        run_dir = cfg.run_dir(case_dir)
        problem, nsg = cfg.problem, cfg.nsg
    except Exception:
        return True
    start = start_step(cfg, args)
    if start is None or not problem:
        return True
    sets = restart_sets(run_dir, problem)
    if not sets:
        return True

    complete = sorted(t for t, parts in sets.items() if nsg and len(parts) == nsg)
    above = sorted(t for t in sets if t > start)
    explicit = not getattr(args, 'reset', False)
    if explicit and complete and start < complete[-1]:
        console.print(f"[yellow]Starting from step {start}, but the newest complete restart set "
                      f"is {complete[-1]}.[/yellow] [dim]To continue from it: run main restart "
                      f"--time {complete[-1]}[/dim]")
    if not above:
        return True

    files = [f for t in above for f in sets[t]]
    console.print(f"[bold]Restart sets above step {start}:[/bold] {steps_text(above)} "
                  f"({len(above)} sets, {format_size(_size(files))})")
    console.print("  [dim]The run computes these steps again. Until it overwrites them they "
                  "look like the newest sets, so a later restart can pick one of them.[/dim]")
    if _main_job_active(case_dir):
        console.print("  [yellow]A main job of this case is queued or running: nothing is "
                      "deleted.[/yellow]")
        return True
    if dry:
        console.print("  [dim]--dry-run: it would ask whether to delete them.[/dim]")
        return True
    if getattr(args, 'delete_above', False):
        answer = 'y'
    else:
        try:
            answer = input("Delete them before submitting? [y/N/a=abort] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            answer = ''
    if answer in ('a', 'abort'):
        console.print("[yellow]Nothing changed, nothing submitted.[/yellow]")
        return False
    if answer not in ('y', 'yes'):
        console.print("  [dim]Kept.[/dim]")
        return True
    removed, freed = 0, _size(files)
    for f in files:
        try:
            f.unlink()
            removed += 1
        except OSError as exc:
            console.print(f"  [red]Could not remove {f.name}: {exc}[/red]")
    console.print(f"  [green]Deleted {removed} files "
                  f"({format_size(freed)}) of {len(above)} sets.[/green]")
    return True
