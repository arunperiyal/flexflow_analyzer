"""The watcher of mainFlex.sh (run with a stand-in for caspian), and the folder
lock a job out of walltime must not leave behind."""

import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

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


def _sets(case, sizes):
    (case / 'RUN_1').mkdir(parents=True)
    for step, parts in sizes.items():
        for k, size in enumerate(parts):
            (case / 'RUN_1' / f'riser.{step}_{k}.rst').write_bytes(b'x' * size)


def _bash(case, body, **env):
    head = 'PROBLEM=riser; RUN_DIR=./RUN_1; CONFIG_FILE=simflow.config\n'
    return subprocess.run(['bash', '-c', head + BLOCK + '\n' + body], cwd=case, text=True,
                          capture_output=True, env=dict(os.environ, **env), timeout=30)


def _resume(tmp_path, sizes, last):
    case = tmp_path / 'C1'
    _sets(case, sizes)
    (case / 'simflow.config').write_text('nsg = 2\n#restartTsId = 10\n')
    (case / 'RUN_1' / 'riser.othd').write_text(f'tsId {last}\n')
    return _bash(case, 'chain_resume_step')


def test_resume_from_the_newest_whole_set_the_solver_passed(tmp_path):
    got = _resume(tmp_path, {100: [50, 40], 200: [50, 40], 300: [50, 40]}, last=300)
    assert got.stdout.strip() == '200'              # 300 may still have been written


def test_a_set_with_a_missing_short_or_empty_part_is_passed_over(tmp_path):
    got = _resume(tmp_path, {100: [50, 40], 200: [50], 300: [50, 12], 400: [0, 40]}, last=450)
    assert got.stdout.strip() == '100'


def test_no_whole_set_is_a_refusal(tmp_path):
    got = _resume(tmp_path, {100: [50]}, last=450)
    assert got.returncode != 0 and got.stdout == ''


def test_last_step_comes_from_the_highest_numbered_history(tmp_path):
    (tmp_path / 'othd_files' / 'archive').mkdir(parents=True)
    for n, t in ((2, 100), (10, 900)):
        (tmp_path / 'othd_files' / 'archive' / f'riser{n}.othd').write_text(f'tsId {t}\n')
    assert _bash(tmp_path, 'chain_last_tsid').stdout.strip() == '900'


def test_the_config_is_set_to_the_step(tmp_path):
    (tmp_path / 'simflow.config').write_text('dir = ./RUN_1\n#restartTsId = 10\n')
    assert _bash(tmp_path, 'chain_set_restart 250').returncode == 0
    assert (tmp_path / 'simflow.config').read_text() == \
        'dir = ./RUN_1\nrestartTsId = 250\n\nrestartFlag = 1\n'


def _slurm(tmp_path, **commands):
    """PATH with stand-ins for SLURM's commands; each logs its arguments."""
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir(exist_ok=True)
    for name, body in commands.items():
        (bin_dir / name).write_text(f'#!/bin/bash\necho "{name} $*" >> "{tmp_path}/calls"\n{body}\n')
        (bin_dir / name).chmod(0o755)
    return f"{bin_dir}:{os.environ['PATH']}"


def test_the_follow_on_is_submitted_after_this_job(tmp_path):
    path = _slurm(tmp_path, sbatch='echo 222', scontrol='true')
    (tmp_path / 'mainFlex.sh').write_text('')
    got = _bash(tmp_path, 'casestatus_log() { :; }; WATCH=1; chain_submit 250', PATH=path,
                SLURM_SUBMIT_DIR=str(tmp_path), SLURM_JOB_ID='111')
    assert got.returncode == 0, got.stderr
    call = (tmp_path / 'calls').read_text().splitlines()[-1]
    assert '--dependency=afterany:111' in call
    assert 'CHAIN_PARENT=111,CHAIN_COUNT=1,CHAIN_START=250' in call
    assert call.endswith(str(tmp_path / 'mainFlex.sh'))


def test_nothing_is_submitted_when_not_watching_or_stopped(tmp_path):
    path = _slurm(tmp_path, sbatch='echo 222')
    env = dict(PATH=path, SLURM_SUBMIT_DIR=str(tmp_path), SLURM_JOB_ID='111')
    _bash(tmp_path, 'chain_submit 0', **env)
    (tmp_path / 'STOP').write_text('')
    _bash(tmp_path, 'WATCH=1; chain_submit 0', **env)
    assert not (tmp_path / 'calls').exists()


def test_the_template_resumes_before_it_moves_anything_and_stops_the_watcher():
    order = [SCRIPT.index(mark) for mark in (
        '\nchain_begin\n', 'Step 1: Archiving', '\nchain_submit "', '\nwatch_start\n',
        '\n$MPISIMFLOW -n', '\nwatch_stop\n')]
    assert order == sorted(order)
    assert '"$APPLY_RESTART" -eq 1 ] && [ -z "${CHAIN_PARENT:-}" ]' in SCRIPT


def _follow_on(tmp_path, state='TIMEOUT', last=450, quota='100 1000', running='', **env):
    """chain_why_not for a follow-on job of a case with whole sets at 200 and 400."""
    case = tmp_path / 'C1'
    _sets(case, {200: [50, 40], 400: [50, 40]})
    (case / 'simflow.config').write_text('nsg = 2\n')
    (case / 'riser.def').write_text('maxTimeSteps = 1000\n')
    (case / 'RUN_1' / 'riser.othd').write_text(f'tsId {last}\n')
    path = _slurm(tmp_path, sacct=f'echo "   {state} "', squeue=f'echo "{running}"',
                  lfs=f'printf "%s\\n" /scratch/x/a/long/path "  {quota} 0 - 5 0 0 -"')
    env = {'CHAIN_PARENT': '111', 'CHAIN_COUNT': '1', 'CHAIN_START': '0', 'PATH': path,
           'SLURM_SUBMIT_DIR': str(case), 'SLURM_JOB_ID': '222', 'SACCT_WAIT': '0', **env}
    return _bash(case, 'chain_why_not', **env).stdout.strip()


@pytest.mark.parametrize('state', ['TIMEOUT', 'COMPLETED', 'NODE_FAIL'])
def test_it_runs_after_a_job_that_ran_out_of_time_or_ended(tmp_path, state):
    assert _follow_on(tmp_path, state=state) == ''


@pytest.mark.parametrize('changed, why', [
    (dict(state='FAILED'), 'ended FAILED'),
    (dict(state='CANCELLED by 6176'), 'ended CANCELLED'),
    (dict(state=''), 'cannot be read'),
    (dict(last=1000), 'the run is done'),
    (dict(CHAIN_START='400'), 'no progress'),
    (dict(CHAIN_COUNT='11'), 'limit of 10'),
    (dict(quota='960* 1000'), 'quota is at 96%'),
    (dict(running='333|mainC1|{case}'), 'main job 333 is already running'),
])
def test_it_does_not_run(tmp_path, changed, why):
    if 'running' in changed:
        changed['running'] = changed['running'].format(case=tmp_path / 'C1')
    assert why in _follow_on(tmp_path, **changed)


def test_a_refused_follow_on_changes_nothing_and_submits_nothing(tmp_path):
    (tmp_path / 'STOP').write_text('')
    (tmp_path / 'simflow.config').write_text('#restartTsId = 10\n')
    got = _bash(tmp_path, 'casestatus_log() { :; }; casestatus_state() { :; }\n'
                          'chain_begin; echo went on', CHAIN_PARENT='111',
                SLURM_SUBMIT_DIR=str(tmp_path), SLURM_JOB_ID='222')
    assert got.returncode == 0 and 'STOP file' in got.stdout and 'went on' not in got.stdout
    assert (tmp_path / 'simflow.config').read_text() == '#restartTsId = 10\n'


def test_it_deletes_run_files_only_when_asked(tmp_path):
    _, log = _run(tmp_path, 'WATCH_DELETE=1; watch_start; sleep 1; watch_stop')
    assert '--remote cloud --delete-run-files --yes\n' in log


def _last_round(tmp_path, why, stop=False):
    """chain_final with caspian standing in: what it was asked, or ''."""
    case = tmp_path / 'C1'
    case.mkdir()
    if stop:
        (case / 'STOP').write_text('')
    ff = tmp_path / 'python'
    ff.write_text('#!/bin/bash\nshift\necho "$CASPIAN_IGNORE_JOB: $*"\n')
    ff.chmod(0o755)
    (tmp_path / 'main.py').write_text('')
    got = _bash(case, f'WATCH=1; WATCH_DELETE=1; chain_final "{why}"', FF_PYTHON=str(ff),
                FF_MAIN=str(tmp_path / 'main.py'), SLURM_SUBMIT_DIR=str(case),
                SLURM_JOB_ID='222')
    assert got.returncode == 0, got.stderr
    log = case / 'watch.log'
    return log.read_text() if log.exists() else ''


def test_a_finished_chain_does_one_last_round(tmp_path):
    log = _last_round(tmp_path, 'the run is done (200 of 200)')
    assert '222: auto apply all --case C1 --remote cloud --delete-run-files --yes' in log


def test_the_last_round_after_a_failed_job_deletes_nothing(tmp_path):
    log = _last_round(tmp_path, 'job 111 ended FAILED')
    assert 'auto apply all' in log and '--delete' not in log


@pytest.mark.parametrize('why, stop', [('main job 333 is already running in this case', False),
                                       ('there is a STOP file', True)])
def test_no_last_round_beside_another_job_or_after_stop(tmp_path, why, stop):
    assert 'auto apply' not in _last_round(tmp_path, why, stop)


def test_the_job_doing_the_last_round_is_not_the_cases_running_job(tmp_path, monkeypatch):
    from src.core import slurm
    path = _slurm(tmp_path, squeue=f'echo "222|mainC1|RUNNING|medium|{tmp_path}"')
    monkeypatch.setenv('PATH', path)
    monkeypatch.setenv('USER', 'u')
    assert [j.jobid for j in slurm.case_jobs(tmp_path)] == ['222']
    monkeypatch.setenv('CASPIAN_IGNORE_JOB', '222')
    assert slurm.case_jobs(tmp_path) == []
