"""A lock left by a run that is gone does not block the folder for hours."""
import signal
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from src.core.auto import runlog

REPO = str(Path(__file__).parents[1])


def leave(folder, text):
    path = runlog.logs_dir(folder) / 'apply.lock'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def dead_pid():
    p = subprocess.Popen([sys.executable, '-c', ''])
    p.wait()
    return p.pid


def test_a_dead_process_here_is_taken_over(tmp_path):
    leave(tmp_path, f'{socket.gethostname()} pid {dead_pid()} 2026-01-01 00:00:00')
    with runlog.FolderLock(tmp_path):
        pass


def test_a_live_holder_or_an_unknown_machine_is_left(tmp_path):
    with runlog.FolderLock(tmp_path):
        with pytest.raises(runlog.AutoLockError):
            runlog.FolderLock(tmp_path).__enter__()
    leave(tmp_path, 'elsewhere pid 1 2026-01-01 00:00:00')
    with pytest.raises(runlog.AutoLockError):
        runlog.FolderLock(tmp_path).__enter__()


@pytest.mark.parametrize('code, out, err, gone', [
    (0, '', '', True), (0, '77\n', '', False),
    (1, '', 'slurm_load_jobs error: Invalid job id specified', True),
    (1, '', 'Unable to contact slurm controller', False)])
def test_another_machine_is_judged_by_its_job(monkeypatch, code, out, err, gone):
    monkeypatch.setattr(runlog.subprocess, 'run',
                        lambda *a, **k: subprocess.CompletedProcess(a, code, out, err))
    assert runlog._owner_gone('cn001 pid 5 2026-01-01 00:00:00 job 77') is gone


def test_a_closed_terminal_releases_the_lock(tmp_path):
    code = ("import sys, time; sys.path.insert(0, sys.argv[2])\n"
            "from src.core.auto.runlog import FolderLock\n"
            "with FolderLock(sys.argv[1]):\n"
            "    print('held', flush=True); time.sleep(30)")
    p = subprocess.Popen([sys.executable, '-c', code, str(tmp_path), REPO], stdout=subprocess.PIPE)
    p.stdout.readline()
    p.send_signal(signal.SIGHUP)
    p.wait(timeout=20)
    assert not (runlog.logs_dir(tmp_path) / 'apply.lock').exists()
