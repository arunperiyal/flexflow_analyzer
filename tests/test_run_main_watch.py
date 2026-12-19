"""`run main --watch`: the case's script is rebuilt with the watcher."""

import pytest
from argparse import Namespace

from rich.console import Console

from src.commands.run.main_impl.watch import TEMPLATE, set_watch, unset_watch

OLD = '''#!/bin/bash
#SBATCH -J mainC1
#SBATCH -n 80
#SBATCH -t 48:00:00

cd "$SLURM_SUBMIT_DIR"
./my_own_step.sh
$MPISIMFLOW -n $SLURM_NTASKS
'''


def _case(tmp_path, text=OLD):
    script = tmp_path / 'mainFlex.sh'
    script.write_text(text)
    script.chmod(0o755)
    return script


def test_the_sbatch_lines_are_kept_and_the_old_script_saved(tmp_path, capsys):
    script = _case(tmp_path)
    assert set_watch(script, Namespace(yes=True), Console(width=200))
    new = script.read_text()
    assert '#SBATCH -n 80\n#SBATCH -t 48:00:00\n' in new and '#SBATCH -n 120' not in new
    assert '\nWATCH=1\n' in new and 'chain_begin' in new
    assert (tmp_path / 'mainFlex.sh.bak').read_text() == OLD
    assert script.stat().st_mode & 0o100
    assert './my_own_step.sh' in capsys.readouterr().out


def test_commands_that_would_go_are_asked_about(tmp_path, monkeypatch):
    script = _case(tmp_path)
    monkeypatch.setattr('builtins.input', lambda *_: 'n')
    assert not set_watch(script, Namespace(yes=False), Console())
    assert script.read_text() == OLD and not (tmp_path / 'mainFlex.sh.bak').exists()


def test_dry_run_changes_nothing(tmp_path):
    script = _case(tmp_path)
    assert set_watch(script, Namespace(yes=False), Console(), dry=True)
    assert script.read_text() == OLD


def test_an_up_to_date_script_is_only_switched(tmp_path, monkeypatch):
    script = _case(tmp_path, TEMPLATE.read_text())
    monkeypatch.setattr('builtins.input', lambda *_: (_ for _ in ()).throw(AssertionError()))
    assert set_watch(script, Namespace(yes=False), Console())
    assert '\nWATCH=1\n' in script.read_text()
    unset_watch(script)
    assert '\nWATCH=0\n' in script.read_text()


def _submit(tmp_path, monkeypatch, dependency, queued):
    """The sbatch command of `run main --watch --dependency N`."""
    from src.commands.run.main_impl import command
    from src.core import slurm
    script = _case(tmp_path, TEMPLATE.read_text().replace('{CASE_NAME}', tmp_path.name))
    calls = []
    for name in ('check_slurm_available', 'check_jobname_consistency', 'check_task_consistency'):
        monkeypatch.setattr(command, name, lambda *a, **k: True)
    monkeypatch.setattr(command, 'active_main_jobs',
                        lambda d: [slurm.Job(j, 'mainC1', 'RUNNING', 'medium', str(d)) for j in queued])
    monkeypatch.setattr(command.subprocess, 'run', lambda cmd, **k: (
        calls.append(cmd), Namespace(stdout='Submitted batch job 9'))[1])
    command.submit_main_job(script, tmp_path, Namespace(watch=True, dependency=dependency), Console())
    return calls[0]


def test_behind_a_main_job_it_runs_however_that_ends_and_picks_its_step(tmp_path, monkeypatch):
    cmd = _submit(tmp_path, monkeypatch, '7', queued=['7'])
    assert '--dependency=afterany:7' in cmd
    assert '--export=ALL,CHAIN_PARENT=7,CHAIN_COUNT=1' in cmd
    assert '\nAPPLY_RESTART=1' not in (tmp_path / 'mainFlex.sh').read_text()


def test_behind_another_job_it_is_an_ordinary_dependency(tmp_path, monkeypatch):
    cmd = _submit(tmp_path, monkeypatch, '5', queued=[])
    assert '--dependency=afterok:5' in cmd
    assert not any(a.startswith('--export') for a in cmd)


def test_a_mistyped_job_id_is_refused_while_the_case_has_a_main_job(tmp_path, monkeypatch, capsys):
    with pytest.raises(IndexError):                      # nothing was given to sbatch
        _submit(tmp_path, monkeypatch, '127156', queued=['1271560'])
    assert '127156 is not a main job of this case' in ' '.join(capsys.readouterr().out.split())
    assert '\nWATCH=1' not in (tmp_path / 'mainFlex.sh').read_text()


def test_watch_delete_is_switched_on_and_off_with_the_submit(tmp_path):
    script = _case(tmp_path)
    assert set_watch(script, Namespace(yes=True, watch_delete=True), Console())
    assert '\nWATCH_DELETE=1\n' in script.read_text()
    unset_watch(script)
    text = script.read_text()
    assert '\nWATCH_DELETE=0\n' in text and '\nWATCH=0\n' in text


def test_a_follow_on_gets_no_fresh_start_warning(tmp_path, monkeypatch):
    from src.commands.run.main_impl import above, guard
    from src.core import slurm
    monkeypatch.setattr(guard, 'active_main_jobs',
                        lambda d: [slurm.Job('7', 'mainC1', 'RUNNING', 'medium', str(d))])
    args = Namespace(watch=True, dependency='7')
    assert above._follows_a_main_job(tmp_path, args)
    assert not above._follows_a_main_job(tmp_path, Namespace(watch=True, dependency='8'))
    assert not above._follows_a_main_job(tmp_path, Namespace(watch=False, dependency='7'))


def test_an_older_templates_lines_are_replaced_without_a_question(tmp_path, monkeypatch, capsys):
    old = ('#!/bin/bash\n#SBATCH -n 80\n'
           'file_count=$(ls -p othd_files | grep -v / | wc -l)\n((file_count++))\n'
           'mv "${RUN_DIR}/${PROBLEM}.othd" "othd_files/${PROBLEM}${file_count}.othd"\n'
           'LATEST_OTHD=$(ls -t othd_files/*.othd 2>/dev/null | head -1)\n')
    script = _case(tmp_path, old)
    monkeypatch.setattr('builtins.input', lambda *_: (_ for _ in ()).throw(AssertionError()))
    assert set_watch(script, Namespace(yes=False), Console(width=200))
    out = capsys.readouterr().out
    assert 'replaced: 4 command line(s) of an older template' in out
    assert 'othd_files/archive/' in out and 'file_count' not in out
    assert (tmp_path / 'mainFlex.sh.bak').read_text() == old
