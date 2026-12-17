"""The watcher of mainFlex.sh (run with a stand-in for caspian), and the folder
lock a job out of walltime must not leave behind."""

import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = (ROOT / 'src/templates/scripts/mainFlex.sh').read_text()
BLOCK = re.search(r'^# >>> watcher >>>$.*?^# <<< watcher <<<$', SCRIPT, re.M | re.S).group(0)


def _run(tmp_path, body, watch=1, fake='echo "$PWD: $*"'):
    case = tmp_path / 'C1'
    case.mkdir()
    ff = tmp_path / 'python'
    ff.write_text(f'#!/bin/bash\nshift\n{fake}\n')
    ff.chmod(0o755)
    (tmp_path / 'main.py').write_text('')
    script = BLOCK.replace('WATCH=0', f'WATCH={watch}') + '\n' + body
    env = dict(os.environ, SLURM_SUBMIT_DIR=str(case), FF_PYTHON=str(ff),
               FF_MAIN=str(tmp_path / 'main.py'), WATCH_EVERY='0.2')
    subprocess.run(['bash', '-c', script], env=env, cwd=case, check=True, timeout=30)
    log = case / 'watch.log'
    return case, log.read_text() if log.exists() else ''


def test_it_applies_for_this_case_without_delete(tmp_path):
    _, log = _run(tmp_path, 'watch_start; sleep 1; watch_stop')
    assert f'{tmp_path}: auto apply all --case C1 --remote cloud --yes\n' in log
    assert '--delete' not in log


def test_off_unless_asked(tmp_path):
    assert _run(tmp_path, 'watch_start; sleep 0.5; watch_stop', watch=0)[1] == ''


def test_a_failed_round_is_tried_again(tmp_path):
    _, log = _run(tmp_path, 'watch_start; sleep 1; watch_stop', fake='exit 3')
    assert log.count('round failed (exit 3)') >= 2


def test_stop_file_ends_it(tmp_path):
    _, log = _run(tmp_path, 'touch STOP; watch_start; wait')
    assert 'STOP file' in log and 'round started' not in log


def test_stopping_it_ends_the_round_in_progress(tmp_path):
    case, _ = _run(tmp_path, 'watch_start; sleep 1; watch_stop',
                   fake='trap "echo ended > ended; exit 0" TERM; sleep 20 & wait')
    assert (case.parent / 'ended').exists()


def test_a_terminated_run_removes_its_lock(tmp_path):
    code = ('import sys, time; from src.core.auto.runlog import FolderLock\n'
            'with FolderLock(sys.argv[1]):\n    print("held", flush=True); time.sleep(20)\n')
    p = subprocess.Popen([sys.executable, '-c', code, str(tmp_path)], cwd=ROOT,
                         stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == 'held'
    lock = tmp_path / 'auto_logs' / 'apply.lock'
    assert lock.exists()
    p.send_signal(signal.SIGTERM)
    assert p.wait(timeout=10) == 128 + signal.SIGTERM
    assert not lock.exists()
