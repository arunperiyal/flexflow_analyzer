"""One main job per case: `run main` does not submit a second one.

Two main jobs of a case write the same riser*.othd / riser*.oisd, restart and
PLT files at once, so every history file of the case is mixed afterwards.
"""


def active_main_jobs(case_dir):
    """The queued or running main jobs of the case, or None when the queue
    could not be read (an empty list means the queue holds none)."""
    from ....core import slurm
    if not slurm.available():
        return None
    try:
        return [j for j in slurm.case_jobs(case_dir) if j.kind == 'main' and j.active]
    except slurm.QueueError:
        return None


def check_no_main_job(case_dir, args, console, dry=False) -> bool:
    """False (with the reason printed) when a main job of the case is queued
    or running. A job chained with --dependency waits for the other, so it is
    allowed. With dry=True the answer is only a warning."""
    if getattr(args, 'dependency', None):
        return True
    jobs = active_main_jobs(case_dir)
    if jobs is None:
        console.print("[yellow]Could not read the queue: not checked for a main job already "
                      "present.[/yellow]")
        return True
    if not jobs:
        return True
    names = ', '.join(f"{j.jobid} ({j.state})" for j in jobs)
    console.print()
    if dry:
        console.print(f"[yellow]A main job of this case is already present: {names}. "
                      f"Submitting now would be refused.[/yellow]")
        return True
    console.print(f"[red]Not submitted: a main job of this case is already present: {names}.[/red]")
    console.print("[dim]Two jobs write the same history and restart files and mix them. "
                  "Wait for it to end, cancel it (scancel), or chain this one with "
                  "--dependency.[/dim]")
    return False
