"""
status_report.txt of a watched case: how far the run is, how fast it goes, what
is queued, the disk and what needs a person. `auto apply` writes it after each
watcher round and copies it to the remote, so a run can be followed from there
without logging in to the cluster.

    text = build(snap, plan, failed)
    write(case_dir, text)
"""

import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import List, Optional

from .observe import _parse_time

FILENAME = 'status_report.txt'
TIMEOUT = 60


def is_watched(case_dir) -> bool:
    """Whether the case's mainFlex.sh runs the watcher (WATCH=1)."""
    try:
        text = (Path(case_dir) / 'mainFlex.sh').read_text(errors='replace')
    except OSError:
        return False
    return re.search(r'^WATCH=1\b', text, re.M) is not None


def _output(cmd: list) -> Optional[str]:
    """The stdout of cmd, or None when it is not there or fails."""
    if not shutil.which(cmd[0]):
        return None
    try:
        got = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return None
    return got.stdout if got.returncode == 0 else None


def hours(left: str) -> Optional[float]:
    """squeue's [D-]HH:MM:SS or MM:SS in hours; None when it is not a time."""
    m = re.match(r'(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+)$', left.strip())
    if not m:
        return None
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 24 + h + mi / 60 + s / 3600


def quota_line(case_dir) -> str:
    """The user's disk use against the quota, from lfs (in KB)."""
    out = _output(['lfs', 'quota', '-q', '-u', os.environ.get('USER', ''), str(case_dir)])
    numbers = [int(w.rstrip('*')) for w in (out or '').split() if re.fullmatch(r'\d+\*?', w)]
    if len(numbers) < 2 or not numbers[1]:
        return 'not known'
    used, limit = numbers[0], numbers[1]
    tb = 1024 ** 3                                  # KB in a TB
    return f"{used * 100 // limit}% of the quota ({used / tb:.2f} of {limit / tb:.2f} TB)"


def _speed(snap, job) -> Optional[float]:
    """Steps an hour of the running job: the run directory's .othd starts where
    this job did, and was last written at live_time."""
    entry = snap.sacct_entry(job.jobid)
    start = _parse_time(entry.start) if entry else None
    if not (start and snap.live and snap.live_time and snap.live_time > start):
        return None
    first, last = snap.live
    return (last - first + 1) * 3600 / (snap.live_time - start)


def build(snap, plan, failed: List[str] = (), when: Optional[float] = None) -> str:
    """The report of one case. `failed`: what this round could not do."""
    step = snap.live[1] if snap.live else (snap.archive_range[1] if snap.archive_range else None)
    lines = [f"{snap.name}: written {time.strftime('%Y-%m-%d %H:%M', time.localtime(when))}"]

    def row(label, text):
        lines.append(f"{label:<12}{text}")

    if step is None:
        row('Step', 'none yet')
    else:
        row('Step', f"{step}" + (f" of {snap.max_steps} ({100 * step / snap.max_steps:.1f}%)"
                                 if snap.max_steps else ''))
    mains = snap.active('main')
    running = next((j for j in mains if j.state == 'RUNNING'), None)
    speed = _speed(snap, running) if running else None
    if running:
        row('Speed', f"{speed:.1f} steps an hour (this job)" if speed else 'not known yet')
        left = (_output(['squeue', '-h', '-j', running.jobid, '-o', '%L']) or '').strip()
        ahead = ''
        if speed and step is not None and hours(left) is not None:
            end = int(step + speed * hours(left))
            ahead = f", about step {min(end, snap.max_steps or end)} at its end"
        row('Job', f"{running.jobid} RUNNING" + (f", {left} left" if left else '') + ahead)
    else:
        row('Job', 'no main job is running')
    waiting = [j for j in mains if j is not running]
    for job in waiting:
        why = (_output(['squeue', '-h', '-j', job.jobid, '-o', '%r']) or '').strip()
        row('Next job', f"{job.jobid} {job.state}" + (f" ({why})" if why else ''))
    if not waiting:
        row('Next job', 'none queued')
    if (snap.dir / 'STOP').exists():
        row('STOP', 'the file is there: no more rounds or follow-on jobs')
    sent = [int(m.group(1)) for rel in (snap.cloud or {})
            for m in [re.match(r'binary/.*\.(\d+)\.plt$', rel)] if m]
    row('On remote', f"PLT up to step {max(sent)}" if sent else
        ('no PLT yet' if snap.cloud is not None else 'not known'))
    row('Disk', quota_line(snap.dir))
    needs = [i.text for i in plan.items if i.kind == 'needs'] + [f"failed: {t}" for t in failed]
    row('Needs you', 'nothing' if not needs else f"{len(needs)}")
    lines += [f"  - {t}" for t in needs]
    return '\n'.join(lines) + '\n'


def write(case_dir, text: str) -> Path:
    """Write the report into the case, through a temporary name."""
    path = Path(case_dir) / FILENAME
    tmp = path.with_name(f".{FILENAME}.tmp")
    tmp.write_text(text)
    os.replace(tmp, path)
    return path
