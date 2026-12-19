"""status_report.txt of a watched case (T77.5)."""
from pathlib import Path

from src.core import slurm
from src.core.auto import status_report
from src.core.auto.decide import CasePlan
from src.core.auto.observe import CaseSnapshot

from test_auto_apply import apply, dummy          # noqa: F401  (the fixture)


def snapshot(case):
    main = slurm.Job('11', 'mainC1', 'RUNNING', 'medium', str(case))
    after = slurm.Job('12', 'mainC1', 'PENDING', 'medium', str(case))
    ran = slurm.Job('11', 'mainC1', 'RUNNING', '', str(case), start='2026-12-19T00:00:00')
    return CaseSnapshot(name='C1', dir=case, max_steps=1000, jobs=[main, after], ended=[ran],
                        live=(101, 200), live_time=status_report._parse_time('2026-12-19 10:00:00'),
                        cloud={'binary/riser.150.plt': 1, 'binary/riser.50.plt': 1})


def test_the_report_says_step_speed_time_left_and_what_needs_you(tmp_path, monkeypatch):
    answers = {'%L': '1-00:00:00', '%r': 'Dependency'}
    monkeypatch.setattr(status_report, '_output', lambda cmd: answers.get(cmd[-1]) if cmd[0] == 'squeue'
                        else '/scratch 500 1000 1100 - 1 0 0 -')
    plan = CasePlan('C1', 'running')
    plan.add('needs', 'Main job 9 FAILED.')
    text = status_report.build(snapshot(tmp_path), plan, ['upload: no answer'])
    assert '200 of 1000 (20.0%)' in text
    assert '10.0 steps an hour' in text
    assert '11 RUNNING, 1-00:00:00 left, about step 440 at its end' in text
    assert '12 PENDING (Dependency)' in text
    assert 'PLT up to step 150' in text
    assert '50% of the quota' in text
    assert 'Needs you   2' in text and 'Main job 9 FAILED.' in text and 'upload: no answer' in text


def test_only_a_watched_case_gets_a_report_and_it_reaches_the_remote(dummy):
    case = dummy / 'bare' / 'case5'
    remote = dummy / 'cloud' / 'bare' / 'case5' / status_report.FILENAME
    assert apply('case5') == 0 and not (case / status_report.FILENAME).exists()
    (case / 'mainFlex.sh').write_text('#!/bin/bash\n#SBATCH -J maincase5\nWATCH=1\n')
    apply('case5')
    assert (case / status_report.FILENAME).read_text().startswith('case5: written')
    assert remote.read_text() == (case / status_report.FILENAME).read_text()
    remote.unlink()
    apply('case5', dry_run=True)
    assert not remote.exists()
