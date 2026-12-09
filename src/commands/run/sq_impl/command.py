"""Execute run sq command - Show SLURM job queue status."""

import os
import re
import subprocess
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from rich.console import Console, Group
from rich.table import Table
from rich.panel import Panel
from rich import box
from rich.live import Live


def execute_sq(args):
    """Execute run sq command to show SLURM job queue."""

    if hasattr(args, 'help') and args.help:
        show_sq_help()
        return

    target = getattr(args, 'target', None)
    value = None
    if target in (None, 'watch', 'find'):
        job = getattr(args, 'job', None)
        if target == 'watch' and getattr(args, 'interval', None) is not None:
            value = args.interval
        elif target == 'find':
            value = getattr(args, 'key', None)
        elif target is None and job:
            target = job
    elif target is not None:
        print(f"Error: run sq: '{target}' is not a mode (watch, find); "
              f"the job is a flag now: --job {target}")
        return

    if not check_slurm_available():
        print("Error: SLURM commands not available")
        print("Make sure you're on an HPC cluster with SLURM installed")
        return

    if getattr(args, 'out', False) and target in (None, 'watch', 'find'):
        print("Error: --out requires <job_id> (usage: run sq --job <job_id> --out)")
        return

    # Watch mode: run sq watch [--interval <seconds>]
    if target == 'watch':
        try:
            interval = float(value) if value is not None else 10.0
        except ValueError:
            print(f"Error: watch interval must be a number of seconds, got '{value}'")
            return
        if interval <= 0:
            print("Error: watch interval must be a positive number of seconds")
            return
        watch_queue(args, interval)
        return

    # Search mode: run sq find --key <key>
    if target == 'find':
        if not value:
            print("Error: find requires a search key (usage: run sq find --key <key>)")
            return
        find_jobs(args, value)
        return

    if value is not None:
        print(f"Error: unexpected argument '{value}'")
        print("Usage: run sq [<job_id> | watch [<seconds>] | find <key>]")
        return

    # Job detail mode: run sq --job <job_id>
    if target:
        out_lines = getattr(args, 'n', 20)
        if out_lines <= 0:
            print("Error: -n/--lines must be a positive integer")
            return
        show_job_detail(target, show_out=getattr(args, 'out', False), out_lines=out_lines)
        return

    show_queue(args)


# ---------------------------------------------------------------------------
# SLURM availability
# ---------------------------------------------------------------------------

def check_slurm_available():
    """Check if SLURM commands are available."""
    try:
        result = subprocess.run(['which', 'squeue'], capture_output=True, text=True)
        return result.returncode == 0
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Queue data fetch + parse
# ---------------------------------------------------------------------------

# squeue format fields (pipe-delimited to allow spaces in Reason). %Z, the
# working directory, goes last and saves one scontrol call per job for --by-dir
# and find; output without it (11 fields) still parses, with workdir unknown.
_SQUEUE_FMT = '%i|%j|%T|%M|%D|%P|%C|%m|%V|%R|%E|%Z'
_SQUEUE_COLS = ['jobid', 'name', 'state', 'time', 'nodes',
                'partition', 'cpus', 'memory', 'submit', 'reason', 'dependency',
                'workdir']

_SORT_FIELD_ALIASES = {
    'id': 'jobid',
    'job-id': 'jobid',
    'jobid': 'jobid',
    'name': 'name',
    'state': 'state',
    'time': 'time',
    'nodes': 'nodes',
    'partition': 'partition',
    'cpus': 'cpus',
    'memory': 'memory',
    'submit': 'submit',
    'submitted': 'submit',
    'reason': 'reason',
    'dependency': 'dependency',
}


def get_queue_data(show_all=False):
    """Run squeue and return raw stdout.

    Raises QueueError when squeue fails -- exit code or anything on stderr,
    as squeue reports some errors with exit 0 -- so a failure is never shown
    as an empty queue.
    """
    from src.core.slurm import QueueError
    cmd = ['squeue', '--format', _SQUEUE_FMT, '--noheader']
    if not show_all:
        username = os.environ.get('USER', '')
        if username:
            cmd.extend(['-u', username])
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        raise QueueError("squeue did not answer within 30 s")
    except OSError as e:
        raise QueueError(f"could not run squeue: {e}")
    err = result.stderr.strip()
    if result.returncode != 0 or err:
        raise QueueError("squeue failed: " + (err.splitlines()[0] if err else f"exit {result.returncode}"))
    return result.stdout


def _read_jobs(show_all: bool):
    """Parsed queue, or None after printing why squeue could not be read."""
    from src.core.slurm import QueueError
    try:
        return parse_queue_output(get_queue_data(show_all))
    except QueueError as e:
        console = Console()
        console.print()
        console.print(f"[red]Error:[/red] {e}")
        console.print("[dim]The queue could not be read, so it is not shown as empty.[/dim]")
        console.print()
        return None


def parse_queue_output(output: str) -> list:
    """Parse pipe-delimited squeue output into a list of dicts."""
    jobs = []
    for line in output.strip().splitlines():
        parts = line.split('|', len(_SQUEUE_COLS) - 1)
        if len(parts) == len(_SQUEUE_COLS) - 1:
            parts.append('')            # no %Z column: workdir looked up later
        if len(parts) == len(_SQUEUE_COLS):
            job = {k: v.strip() for k, v in zip(_SQUEUE_COLS, parts)}
            job['memory_raw'] = job['memory']
            job['submit_raw'] = job['submit']
            job['memory'] = _fmt_memory(job['memory'])
            job['submit'] = _fmt_submit_time(job['submit'])
            job['dependency'] = _fmt_dependency(job['dependency'])
            job['workdir'] = job['workdir'] or None  # else fetched by scontrol if needed
            jobs.append(job)
    return jobs


def _normalize_sort_field(sort_value: str) -> str:
    """Normalize --sort value to canonical job key."""
    if not sort_value:
        return None
    return _SORT_FIELD_ALIASES.get(sort_value.strip().lower())


def _sort_key_int(value: str):
    """Sort helper for integer-like values."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return float('inf')


def _parse_memory_to_mb(raw: str) -> float:
    """Convert SLURM memory strings to MB for sorting."""
    if not raw:
        return float('inf')
    text = str(raw).strip()
    if not text:
        return float('inf')

    if text[-1].isalpha():
        unit = text[-1].upper()
        try:
            value = float(text[:-1])
        except ValueError:
            return float('inf')
        factors = {
            'K': 1.0 / 1024.0,
            'M': 1.0,
            'G': 1024.0,
            'T': 1024.0 * 1024.0,
            'P': 1024.0 * 1024.0 * 1024.0,
        }
        return value * factors.get(unit, float('inf'))

    try:
        # squeue %m returns MB when no unit suffix is present.
        return float(text)
    except ValueError:
        return float('inf')


def _parse_elapsed_seconds(raw: str) -> int:
    """Parse SLURM elapsed time ([days-]HH:MM:SS or MM:SS) into seconds."""
    if not raw:
        return float('inf')
    text = str(raw).strip()
    if not text:
        return float('inf')

    days = 0
    if '-' in text:
        day_text, _, time_text = text.partition('-')
        try:
            days = int(day_text)
        except ValueError:
            return float('inf')
    else:
        time_text = text

    parts = time_text.split(':')
    try:
        if len(parts) == 3:
            hh, mm, ss = (int(p) for p in parts)
        elif len(parts) == 2:
            hh = 0
            mm, ss = (int(p) for p in parts)
        elif len(parts) == 1:
            hh = 0
            mm = 0
            ss = int(parts[0])
        else:
            return float('inf')
    except ValueError:
        return float('inf')

    return days * 86400 + hh * 3600 + mm * 60 + ss


def _parse_submit_timestamp(raw: str):
    """Parse SLURM submit timestamp for sorting."""
    if not raw:
        return datetime.max
    text = str(raw).strip()
    if not text:
        return datetime.max
    try:
        return datetime.strptime(text[:19], '%Y-%m-%dT%H:%M:%S')
    except ValueError:
        return datetime.max


def _job_sort_key(job: dict, sort_field: str):
    """Build sorting key for a queue row."""
    if sort_field in ('jobid', 'nodes', 'cpus'):
        return _sort_key_int(job.get(sort_field))
    if sort_field == 'memory':
        return _parse_memory_to_mb(job.get('memory_raw') or job.get('memory'))
    if sort_field == 'time':
        return _parse_elapsed_seconds(job.get('time'))
    if sort_field == 'submit':
        return _parse_submit_timestamp(job.get('submit_raw') or job.get('submit'))
    if sort_field == 'dependency':
        dep = (job.get('dependency') or '').strip()
        return _sort_key_int(dep) if dep.isdigit() else dep.lower()
    return str(job.get(sort_field) or '').lower()


def sort_jobs(jobs: list, sort_value: str) -> list:
    """Return jobs sorted by requested column."""
    sort_field = _normalize_sort_field(sort_value)
    if not sort_field:
        return jobs
    return sorted(jobs, key=lambda job: _job_sort_key(job, sort_field))


def get_job_workdir(job_id: str) -> str:
    """Get WorkDir for a job using scontrol. Returns None if unavailable."""
    try:
        result = subprocess.run(
            ['scontrol', 'show', 'job', job_id],
            capture_output=True, text=True, timeout=5
        )
        for line in result.stdout.splitlines():
            if 'WorkDir=' in line:
                parts = line.split('WorkDir=')
                if len(parts) > 1:
                    return parts[1].strip()
        return None
    except Exception:
        return None


def enrich_jobs_with_workdir(jobs: list) -> list:
    """Fetch WorkDir for each job. Returns the same list with workdir populated."""
    for job in jobs:
        if job['workdir'] is None:
            job['workdir'] = get_job_workdir(job['jobid'])
    return jobs


def double_main_jobs(jobs: list) -> list:
    """[(case_dir, [jobs])] for every case with more than one main job that is
    queued or running and not chained behind another (a job with a
    dependency waits, it does not write beside the other). Only jobs named
    main* are looked up for their work directory."""
    from src.core.slurm import ACTIVE_STATES
    by_case = {}
    for job in jobs:
        if not job['name'].startswith('main') or job['state'] not in ACTIVE_STATES:
            continue
        if job.get('dependency') not in (None, '', '—'):
            continue
        if job.get('workdir') is None:
            job['workdir'] = get_job_workdir(job['jobid'])
        if not job['workdir']:
            continue
        by_case.setdefault(os.path.realpath(job['workdir']), []).append(job)
    return [(d, js) for d, js in sorted(by_case.items()) if len(js) > 1]


def double_main_lines(jobs: list) -> list:
    """The warning for double_main_jobs, one line per case (rich markup)."""
    return [f"[bold yellow]Warning:[/bold yellow] {len(js)} main jobs in one case "
            f"[cyan]{os.path.basename(d)}[/cyan]: "
            + ', '.join(f"{j['jobid']} ({j['state']})" for j in js)
            + " [dim]- they write the same history files and mix them; cancel one "
              "(scancel)[/dim]"
            for d, js in double_main_jobs(jobs)]


def group_jobs_by_workdir(jobs: list) -> dict:
    """Group jobs by parent directory of WorkDir. Returns dict: {parent_dir -> [jobs]}."""
    import os
    grouped = {}
    for job in jobs:
        workdir = job.get('workdir')
        if workdir:
            # Use parent directory for grouping (removes case name level)
            parent_dir = os.path.dirname(workdir)
        else:
            parent_dir = 'Unknown'
        
        if parent_dir not in grouped:
            grouped[parent_dir] = []
        grouped[parent_dir].append(job)
    return grouped


def create_grouped_queue_renderable(jobs: list):
    """Build a stacked renderable with one queue table per workdir."""
    grouped = group_jobs_by_workdir(jobs)
    tables = []
    for workdir in sorted(grouped.keys()):
        dir_jobs = grouped[workdir]
        table = create_queue_table(dir_jobs)
        table.title = f'SLURM Job Queue - {workdir}'
        tables.append(table)
    return Group(*tables)


def _resolve_stdout_path(raw_stdout: str, raw_workdir: str):
    """Resolve StdOut path, using WorkDir as base for relative paths."""
    if not raw_stdout or raw_stdout in ('—', '(null)', 'N/A', 'None'):
        return None

    stdout_path = Path(os.path.expandvars(os.path.expanduser(raw_stdout.strip())))
    if stdout_path.is_absolute():
        return stdout_path

    if raw_workdir and raw_workdir not in ('—', '(null)', 'N/A', 'None'):
        workdir_path = Path(os.path.expandvars(os.path.expanduser(raw_workdir.strip())))
        return workdir_path / stdout_path

    return stdout_path


def _tail_file_lines(path: Path, line_count: int) -> list:
    """Read the last line_count lines from a text file."""
    with path.open('r', encoding='utf-8', errors='replace') as file_obj:
        return list(deque(file_obj, maxlen=line_count))


def _fmt_memory(raw: str) -> str:
    """Convert squeue memory value (MB integer or suffix string) to readable form."""
    if not raw or raw in ('N/A', '0', '(null)'):
        return '—'
    # Already has suffix (e.g. '16G', '512M')
    if raw[-1].isalpha():
        return raw
    # Pure integer → MB
    try:
        mb = int(raw)
        if mb >= 1024:
            return f'{mb // 1024}G'
        return f'{mb}M'
    except ValueError:
        return raw


def _fmt_dependency(raw: str) -> str:
    """Shorten dependency string: afterok:12345 → 12345, N/A → —."""
    if not raw or raw in ('N/A', '(null)', 'None'):
        return '—'
    # Strip afterok:/afterany:/etc. prefix, keep just the job ID(s)
    raw = re.sub(r'\b(afterok|afterany|afternotok|after):', '', raw)
    return raw


def _fmt_submit_time(raw: str) -> str:
    """Compact submit time: show HH:MM if today, else MM-DD HH:MM."""
    if not raw or raw in ('N/A', 'Unknown', '(null)'):
        return '—'
    # Format: 2024-01-15T10:00:00
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})', raw)
    if not m:
        return raw
    year, mon, day, hh, mm = (int(x) for x in m.groups())
    today = datetime.today().date()
    if (year, mon, day) == (today.year, today.month, today.day):
        return f'{hh:02d}:{mm:02d}'
    return f'{mon:02d}-{day:02d} {hh:02d}:{mm:02d}'


# ---------------------------------------------------------------------------
# Table rendering
# ---------------------------------------------------------------------------

def _state_markup(state: str) -> str:
    if state == 'RUNNING':
        return f'[bold green]{state}[/bold green]'
    if state == 'PENDING':
        return f'[bold yellow]{state}[/bold yellow]'
    if state in ('COMPLETED', 'COMPLETING'):
        return f'[bold blue]{state}[/bold blue]'
    if state in ('FAILED', 'CANCELLED', 'TIMEOUT'):
        return f'[bold red]{state}[/bold red]'
    return state


def create_queue_table(jobs: list) -> Table:
    table = Table(
        box=box.ROUNDED,
        show_header=True,
        header_style='bold cyan',
        title='SLURM Job Queue',
        title_style='bold magenta',
    )
    table.add_column('Job ID',    style='yellow',  justify='right', min_width=10)
    table.add_column('Name',      style='green',   min_width=12)
    table.add_column('State',     justify='center')
    table.add_column('Time',      style='blue',    justify='right')
    table.add_column('Nodes',     style='magenta', justify='right')
    table.add_column('Partition', style='cyan')
    table.add_column('CPUs',      style='white',   justify='right')
    table.add_column('Memory',    style='white',   justify='right')
    table.add_column('Submitted',  style='dim')
    table.add_column('Reason',     style='dim')
    table.add_column('Dependency', style='dim', justify='right')

    if not jobs:
        table.add_row('—', 'No jobs in queue', '—', '—', '—', '—', '—', '—', '—', '—', '—')
        return table

    for job in jobs:
        table.add_row(
            job['jobid'],
            job['name'],
            _state_markup(job['state']),
            job['time'],
            job['nodes'],
            job['partition'],
            job['cpus'],
            job['memory'],
            job['submit'],
            job['reason'],
            job['dependency'],
        )
    return table


# ---------------------------------------------------------------------------
# Queue display
# ---------------------------------------------------------------------------

def show_queue(args):
    jobs = _read_jobs(getattr(args, 'all', False))
    if jobs is None:
        return
    _print_jobs(args, jobs)


def filter_jobs(jobs: list, key: str) -> list:
    """Jobs whose name or work directory contains key (case-insensitive).

    The work directory is only looked up (one scontrol call each) for jobs
    whose name does not already match.
    """
    needle = key.lower()
    matched = []
    for job in jobs:
        if needle in job['name'].lower():
            matched.append(job)
            continue
        if job.get('workdir') is None:
            job['workdir'] = get_job_workdir(job['jobid'])
        if needle in (job['workdir'] or '').lower():
            matched.append(job)
    return matched


def find_jobs(args, key: str):
    jobs = _read_jobs(getattr(args, 'all', False))
    if jobs is None:
        return
    jobs = filter_jobs(jobs, key)
    if not jobs:
        console = Console()
        console.print()
        console.print(f"[yellow]No jobs matching '{key}'[/yellow]")
        console.print()
        return
    # Always grouped by submit directory, as run sq --by-dir shows it
    _print_jobs(args, jobs, title=f"SLURM Jobs matching '{key}'", group_by_dir=True)


def _print_jobs(args, jobs: list, title: str = 'SLURM Job Queue', group_by_dir: bool = None):
    console = Console()
    if group_by_dir is None:
        group_by_dir = getattr(args, 'by_dir', False)
    jobs = sort_jobs(jobs, getattr(args, 'sort', None))

    if not jobs:
        console.print()
        console.print(create_queue_table(jobs))
        console.print()
        console.print('[dim]No jobs in queue[/dim]')
        console.print()
        return

    console.print()
    if group_by_dir:
        jobs = enrich_jobs_with_workdir(jobs)
        grouped = group_jobs_by_workdir(jobs)
        for workdir in sorted(grouped.keys()):
            table = create_queue_table(grouped[workdir])
            table.title = f'{title} - {workdir}'
            console.print(table)
    else:
        table = create_queue_table(jobs)
        table.title = title
        console.print(table)
    console.print()

    running = sum(1 for j in jobs if j['state'] == 'RUNNING')
    pending = sum(1 for j in jobs if j['state'] == 'PENDING')
    console.print(f'[dim]Total: {len(jobs)} jobs  |  Running: {running}  |  Pending: {pending}[/dim]')
    console.print()
    for text in double_main_lines(jobs):
        console.print(text)
    if double_main_jobs(jobs):
        console.print()


def watch_queue(args, interval: float = 10.0):
    console = Console()
    show_all = getattr(args, 'all', False)
    group_by_dir = getattr(args, 'by_dir', False)
    sort_by = getattr(args, 'sort', None)

    console.print()
    console.print(f'[bold cyan]Watch Mode[/bold cyan] - refreshing every {interval:g}s - Press Ctrl+C to exit')
    console.print()

    try:
        def get_live_table():
            from src.core.slurm import QueueError
            try:
                jobs = parse_queue_output(get_queue_data(show_all))
            except QueueError as e:
                return Panel(f"[red]{e}[/red]\n[dim]Trying again in {interval:g}s; "
                             f"the queue is not shown as empty.[/dim]",
                             title='[bold red]Queue not readable[/bold red]', box=box.ROUNDED)
            jobs = sort_jobs(jobs, sort_by)
            if not jobs:
                return create_queue_table(jobs)

            if group_by_dir:
                jobs = enrich_jobs_with_workdir(jobs)
                view = create_grouped_queue_renderable(jobs)
            else:
                view = create_queue_table(jobs)
            warnings = double_main_lines(jobs)
            return Group(view, *warnings) if warnings else view

        with Live(console=console, refresh_per_second=1 / interval) as live:
            while True:
                live.update(get_live_table())
                time.sleep(interval)
    except KeyboardInterrupt:
        console.print()
        console.print('[yellow]Watch mode stopped[/yellow]')
        console.print()


# ---------------------------------------------------------------------------
# Job detail view  (run sq --job <job_id>)
# ---------------------------------------------------------------------------

def show_job_detail(job_id: str, show_out: bool = False, out_lines: int = 20):
    """Show detailed info for a single job using scontrol + sstat."""
    console = Console()
    console.print()

    # --- scontrol show job ---
    try:
        result = subprocess.run(
            ['scontrol', 'show', 'job', job_id],
            capture_output=True, text=True
        )
        ctrl_text = result.stdout.strip()
    except Exception as e:
        console.print(f'[red]Error running scontrol: {e}[/red]')
        return

    if not ctrl_text or 'Invalid job id' in ctrl_text:
        console.print(f'[red]Job {job_id} not found[/red]')
        return

    # Parse key=value pairs from scontrol output
    ctrl = {}
    for token in re.split(r'\s+', ctrl_text):
        if '=' in token:
            k, _, v = token.partition('=')
            ctrl[k.strip()] = v.strip()

    state = ctrl.get('JobState', '—')

    # Build detail panel
    lines = [
        f'[bold]Job ID[/bold]       {ctrl.get("JobId", job_id)}',
        f'[bold]Name[/bold]         {ctrl.get("JobName", "—")}',
        f'[bold]State[/bold]        {_state_markup(state)}',
        f'[bold]Partition[/bold]    {ctrl.get("Partition", "—")}',
        f'[bold]Account[/bold]      {ctrl.get("Account", "—")}',
        f'[bold]User[/bold]         {ctrl.get("UserId", "—")}',
        '',
        f'[bold]Nodes[/bold]        {ctrl.get("NumNodes", "—")}  ({ctrl.get("NodeList", "—")})',
        f'[bold]CPUs[/bold]         {ctrl.get("NumCPUs", "—")}  (tasks: {ctrl.get("NumTasks", "—")})',
        f'[bold]Memory[/bold]       {_fmt_scontrol_mem(ctrl.get("MinMemoryNode") or ctrl.get("TRES", ""))}',
        '',
        f'[bold]Time limit[/bold]   {ctrl.get("TimeLimit", "—")}',
        f'[bold]Submitted[/bold]    {ctrl.get("SubmitTime", "—")}',
        f'[bold]Started[/bold]      {ctrl.get("StartTime", "—")}',
        f'[bold]End (est.)[/bold]   {ctrl.get("EndTime", "—")}',
        '',
        f'[bold]Work dir[/bold]     {ctrl.get("WorkDir", "—")}',
        f'[bold]Script[/bold]       {ctrl.get("Command", "—")}',
        f'[bold]StdOut[/bold]       {ctrl.get("StdOut", "—")}',
        f'[bold]StdErr[/bold]       {ctrl.get("StdErr", "—")}',
    ]

    console.print(Panel(
        '\n'.join(lines),
        title=f'[bold cyan]Job Detail: {job_id}[/bold cyan]',
        border_style='cyan',
        box=box.ROUNDED,
    ))

    # --- sstat live usage (running jobs only) ---
    if state == 'RUNNING':
        console.print()
        console.print('[bold]Live usage (sstat)[/bold]')
        try:
            stat_result = subprocess.run(
                ['sstat', '--format=JobID,CPUTime,MaxRSS,MaxVMSize,NTasks',
                 '-j', job_id, '--noheader', '-a'],
                capture_output=True, text=True
            )
            stat_out = stat_result.stdout.strip()
            if stat_out:
                stat_tbl = Table(box=box.SIMPLE, show_header=True, header_style='bold')
                stat_tbl.add_column('Step',    style='cyan')
                stat_tbl.add_column('CPU Time', justify='right')
                stat_tbl.add_column('Max RSS',  justify='right', style='green')
                stat_tbl.add_column('Max VMem', justify='right', style='dim')
                stat_tbl.add_column('Tasks',    justify='right')
                for sline in stat_out.splitlines():
                    sparts = sline.split()
                    if len(sparts) >= 5:
                        stat_tbl.add_row(sparts[0], sparts[1],
                                         _fmt_kb(sparts[2]), _fmt_kb(sparts[3]), sparts[4])
                console.print(stat_tbl)
            else:
                console.print('  [dim]No sstat data yet (job may not have started steps)[/dim]')
        except Exception as e:
            console.print(f'  [dim]sstat unavailable: {e}[/dim]')

    if show_out:
        stdout_path = _resolve_stdout_path(ctrl.get('StdOut', ''), ctrl.get('WorkDir', ''))
        console.print()
        console.print(f'[bold]StdOut tail[/bold] [dim](last {out_lines} lines)[/dim]')

        if stdout_path is None:
            console.print('  [dim]StdOut path is not available for this job[/dim]')
        elif not stdout_path.exists():
            console.print(f'  [yellow]StdOut file not found:[/yellow] {stdout_path}')
        elif not stdout_path.is_file():
            console.print(f'  [yellow]StdOut path is not a file:[/yellow] {stdout_path}')
        else:
            try:
                tail_lines = _tail_file_lines(stdout_path, out_lines)
            except OSError as e:
                console.print(f'  [red]Error reading StdOut file:[/red] {e}')
            else:
                if not tail_lines:
                    console.print('  [dim]StdOut file is empty[/dim]')
                else:
                    tail_text = ''.join(tail_lines).rstrip('\n')
                    if not tail_text:
                        tail_text = '[dim](blank output)[/dim]'
                    console.print(Panel(
                        tail_text,
                        title=f'[bold cyan]{stdout_path}[/bold cyan]',
                        border_style='cyan',
                        box=box.ROUNDED,
                    ))

    console.print()


def _fmt_scontrol_mem(raw: str) -> str:
    """Extract memory from scontrol MinMemoryNode or TRES string."""
    if not raw:
        return '—'
    # TRES format: cpu=16,mem=64G,node=4
    m = re.search(r'mem=([\d.]+[KMGT]?)', raw)
    if m:
        return m.group(1)
    return raw


def _fmt_kb(raw: str) -> str:
    """Format a KB value (as string) to human-readable."""
    if not raw or raw == '0':
        return '—'
    try:
        kb = int(raw.rstrip('K'))
        if kb >= 1024 * 1024:
            return f'{kb / 1024 / 1024:.1f} GB'
        if kb >= 1024:
            return f'{kb / 1024:.0f} MB'
        return f'{kb} KB'
    except ValueError:
        return raw


# ---------------------------------------------------------------------------
# Help
# ---------------------------------------------------------------------------

def show_sq_help():
    from src.utils.colors import Colors
    sort_columns = ', '.join(sorted(_SORT_FIELD_ALIASES.keys()))
    print(f"""
{Colors.BOLD}{Colors.CYAN}run sq — SLURM Job Queue{Colors.RESET}

{Colors.BOLD}USAGE:{Colors.RESET}
    run sq [--all] [--by-dir] [--sort <column>]
    run sq watch [--interval <seconds>] [--all] [--by-dir] [--sort <column>]
    run sq find --key <key> [--all] [--sort <column>]
    run sq --job <job_id> [--out] [-n <lines>]

{Colors.BOLD}SUBCOMMANDS:{Colors.RESET}
    {Colors.YELLOW}watch{Colors.RESET} [<seconds>]  Refresh every <seconds> (default: 10; Ctrl+C to stop)
    {Colors.YELLOW}find{Colors.RESET} <key>         Jobs whose name or work directory contains <key>
                       (case-insensitive), grouped by submit directory
    {Colors.YELLOW}<job_id>{Colors.RESET}           Show detailed info for a single job (scontrol + sstat)

{Colors.BOLD}OPTIONS:{Colors.RESET}
    {Colors.YELLOW}--all{Colors.RESET}       Show all users' jobs (default: yours only)
    {Colors.YELLOW}--by-dir{Colors.RESET}    Group jobs by parent directory (removes case name from path)
    {Colors.YELLOW}--sort{Colors.RESET}      Sort by queue column ({sort_columns})
    {Colors.YELLOW}--out{Colors.RESET}       With <job_id>, show tail of StdOut file
    {Colors.YELLOW}-n, --lines{Colors.RESET} Number of StdOut lines with --out (default: 20)
    {Colors.YELLOW}-h, --help{Colors.RESET}  Show this help message

A case with more than one main job queued or running (also one submitted
outside this program) is warned about under the table; a job chained with a
dependency is not counted.

{Colors.BOLD}COLUMNS (queue view):{Colors.RESET}
    Job ID · Name · State · Time · Nodes · Partition · CPUs · Memory · Submitted · Reason

{Colors.BOLD}JOB STATES:{Colors.RESET}
    {Colors.GREEN}RUNNING{Colors.RESET}    Currently executing
    {Colors.YELLOW}PENDING{Colors.RESET}    Waiting in queue
    {Colors.BLUE}COMPLETED{Colors.RESET}  Finished successfully
    {Colors.RED}FAILED / CANCELLED / TIMEOUT{Colors.RESET}

{Colors.BOLD}EXAMPLES:{Colors.RESET}
    run sq                  # Your jobs
    run sq --all            # All users
    run sq --by-dir         # Group your jobs by work directory
    run sq --sort submit    # Sort by submit timestamp
    run sq watch            # Auto-refresh every 10s
    run sq watch --interval 30         # Auto-refresh every 30s
    run sq find --key CS4SG3U3P0  # Jobs for one case
    run sq --job 1258586          # Detail for job 1258586
    run sq --job 1258586 --out    # Show last 20 StdOut lines
    run sq --job 1258586 --out -n 50
""")
