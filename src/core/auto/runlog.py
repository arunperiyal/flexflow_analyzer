"""
The record of one `auto apply` run: <folder>/auto_logs/auto_<date>_<time>.log,
plain text, one line per action or check, so a run can be read back later (or
pasted into a conversation). Also the lock that keeps two runs off one folder.

    with FolderLock(folder): ...        # AutoLockError when another run holds it
    log = RunLog(folder); log.line('case3', 'upload', 'sent 12 files'); log.path
"""

import os
import re
import socket
import subprocess
import threading
import signal
import time
from datetime import datetime
from pathlib import Path
from typing import List, NamedTuple, Optional

from src.core.transfer.ledger import logs_dir

STALE_SECS = 12 * 3600


class AutoLockError(RuntimeError):
    pass


def _exit_on_term(signum, frame):
    raise SystemExit(128 + signum)


def _owner_gone(holder: str) -> bool:
    """Whether the run that wrote the lock is certainly gone: its process, when it
    was on this machine, or the SLURM job it ran in. False when that cannot be told."""
    m = re.match(r'(\S+) pid (\d+) \S+ \S+(?: job (\d+))?$', holder)
    if not m:
        return False
    host, pid, job = m.group(1), int(m.group(2)), m.group(3)
    if host == socket.gethostname():
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except OSError:
            pass
        return False
    if not job:
        return False
    try:
        got = subprocess.run(['squeue', '-h', '-j', job, '-o', '%i'], capture_output=True,
                             text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return False
    if got.returncode == 0:
        return not got.stdout.strip()
    return 'Invalid job id' in got.stderr


class FolderLock:
    """auto_logs/apply.lock, created with O_EXCL and holding host, pid, time and
    SLURM job. It is taken over when the run that made it is gone (_owner_gone),
    or when it is older than STALE_SECS and that cannot be told.

    While it is held, SIGHUP (the terminal closed) and SIGTERM end the run by SystemExit, so the lock is
    removed: a job out of walltime would otherwise leave it, and no run could
    start in the folder for STALE_SECS."""

    def __init__(self, folder):
        self.path = logs_dir(folder) / 'apply.lock'
        self.held = False
        self._old = {}

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in (1, 2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                try:
                    age = time.time() - self.path.stat().st_mtime
                    holder = self.path.read_text().strip()
                except OSError:
                    continue
                if attempt == 1 and (age > STALE_SECS or _owner_gone(holder)):
                    self.path.unlink(missing_ok=True)
                    continue
                raise AutoLockError(f"another auto apply holds {self.path} ({holder}, "
                                    f"{int(age // 60)} min ago); if it is gone, delete the file")
            with os.fdopen(fd, 'w') as f:
                f.write(f"{socket.gethostname()} pid {os.getpid()} "
                        f"{time.strftime('%Y-%m-%d %H:%M:%S')}"
                        + (f" job {os.environ['SLURM_JOB_ID']}"
                           if os.environ.get('SLURM_JOB_ID', '').isdigit() else ''))
            self.held = True
            if threading.current_thread() is threading.main_thread():
                for sig in (signal.SIGTERM, signal.SIGHUP):
                    # one already ignored (nohup) stays ignored
                    if signal.getsignal(sig) != signal.SIG_IGN:
                        self._old[sig] = signal.signal(sig, _exit_on_term)
            return self
        raise AutoLockError(f"could not take {self.path}")

    def __exit__(self, *exc):
        if self.held:
            self.path.unlink(missing_ok=True)
            self.held = False
        for sig, old in self._old.items():
            signal.signal(sig, old if old is not None else signal.SIG_DFL)
        self._old = {}


class RunLog:
    def __init__(self, folder, stamp=None):
        self.dir = logs_dir(folder)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / f"auto_{stamp or time.strftime('%Y-%m-%d_%H%M%S')}.log"
        self._f = open(self.path, 'a', buffering=1)

    def line(self, case: str, kind: str, text: str):
        stamp = time.strftime('%H:%M:%S')
        for part in str(text).splitlines() or ['']:
            self._f.write(f"{stamp}  {case or '-':<12} {kind:<8} {part}\n")

    def close(self):
        self._f.close()


# -- reading the logs back (`auto log`) -------------------------------------------------

_LINE = re.compile(r'^(\d\d:\d\d:\d\d)  (\S+)\s+(\S+)\s*(.*)$')
_NAME = re.compile(r'^auto_(\d{4}-\d\d-\d\d)_(\d\d)(\d\d)(\d\d)\.log$')


class LogEntry(NamedTuple):
    time: str
    case: str           # '' for the lines of the run itself (start, end)
    kind: str           # history, upload, delete, post, problem, start, end
    text: str


def list_logs(folder) -> List[Path]:
    """The run logs of this folder of cases, newest first."""
    return sorted((p for p in logs_dir(folder).glob('auto_*.log') if _NAME.match(p.name)),
                  key=lambda p: p.name, reverse=True)


def started_at(path) -> Optional[datetime]:
    """When the run began, from the log's name."""
    m = _NAME.match(Path(path).name)
    if not m:
        return None
    return datetime.strptime(f"{m.group(1)} {m.group(2)}{m.group(3)}{m.group(4)}", '%Y-%m-%d %H%M%S')


def read_log(path) -> List[LogEntry]:
    """The lines of one log. A line that does not match the format is kept as text of the
    kind '' (a log written by hand or cut short)."""
    entries = []
    for raw in Path(path).read_text(errors='replace').splitlines():
        m = _LINE.match(raw)
        if not m:
            entries.append(LogEntry('', '', '', raw))
            continue
        when, case, kind, text = m.groups()
        entries.append(LogEntry(when, '' if case == '-' else case, kind, text))
    return entries


def is_failure(entry: LogEntry) -> bool:
    """A step that failed, or a case that could not be read."""
    return entry.kind == 'problem' or entry.text.startswith('FAILED')


def summarise(entries: List[LogEntry]) -> dict:
    """What one run did, for the list: its command, how it ended, the cases it touched."""
    start = next((e.text for e in entries if e.kind == 'start'), '')
    end = next((e.text for e in entries if e.kind == 'end'), None)
    cases = []
    for e in entries:
        if e.case and e.case not in cases:
            cases.append(e.case)
    steps = [e for e in entries if e.case and e.text.startswith(('ok:', 'FAILED'))]
    return dict(start=start, end=end, cases=cases, steps=len(steps),
                failed=sum(1 for e in entries if is_failure(e)))
