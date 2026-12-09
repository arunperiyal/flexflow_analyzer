"""Files of an earlier run are told apart by step and time (Phase 57)."""

import re

from src.core.auto.stale import (Boundary, declared_boundary, remote_times, run_boundary,
                                 stale_steps)


def test_a_restart_has_its_step_and_the_job_start():
    assert run_boundary(True, 5250, 1000.0) == Boundary(5250, 1000.0)


def test_a_fresh_start_begins_at_step_zero():
    assert run_boundary(False, None, 1000.0) == Boundary(0, 1000.0)
    assert run_boundary(False, 300, 1000.0) == Boundary(0, 1000.0)


def test_restart_without_a_step_cannot_be_judged():
    assert run_boundary(True, None, 1000.0) is None


def test_no_job_start_means_no_boundary():
    assert run_boundary(True, 5250, None) is None


def test_a_declared_reset_is_a_second_boundary():
    # a reset to 0 at time 400 nobody recorded; the run now restarted from 5250 at 1000
    times = {100: 300.0, 5000: 500.0, 5300: 600.0, 6000: 1500.0}
    declared = declared_boundary(400.0)
    assert declared == Boundary(0, 400.0)
    assert stale_steps(times, run_boundary(True, 5250, 1000.0)) == [5300]
    assert stale_steps(times, run_boundary(True, 5250, 1000.0), declared) == [100, 5300]


def test_no_declaration_is_no_boundary():
    assert declared_boundary(None) is None


def test_old_run_above_the_start_step_is_stale():
    # a run to 10950, reset to 1 at time 1000; the new run has written to 6350
    times = {step: 500.0 for step in (500, 6000, 6500, 10950)}
    times.update({6300: 1500.0, 6350: 1600.0})
    assert stale_steps(times, Boundary(0, 1000.0)) == [500, 6000, 6500, 10950]


def test_below_the_restart_step_is_never_stale():
    times = {1000: 100.0, 5250: 100.0, 5300: 100.0, 10950: 100.0}
    assert stale_steps(times, Boundary(5250, 1000.0)) == [5300, 10950]


def test_written_after_the_start_is_current():
    assert stale_steps({6000: 1000.0, 6500: 2000.0}, Boundary(5250, 1000.0)) == []


def test_without_a_boundary_nothing_is_stale():
    assert stale_steps({10950: 1.0}, None) == []


def test_remote_listing_to_steps():
    pat = re.compile(r'^binary/riser\.(\d+)\.plt$')
    got = remote_times({'binary/riser.50.plt': 1.0, 'binary/riser.100.plt': 2.0,
                        'riser.othd': 3.0, 'binary/riser.5.vtu': 4.0}, pat)
    assert got == {50: 1.0, 100: 2.0}


def test_snapshot_keeps_the_oldest_part_time_of_each_restart_set(tmp_path):
    import os, subprocess, sys
    from pathlib import Path
    from src.commands.auto.show import gather, resolve_cases
    root = tmp_path / 'dummy'
    repo = Path(__file__).resolve().parent.parent
    subprocess.run([sys.executable, str(repo / 'tools' / 'make_dummy.py'), '--root', str(root)],
                   check=True, capture_output=True)
    os.environ['PATH'] = f"{root / 'bin'}{os.pathsep}{os.environ['PATH']}"
    os.environ['FAKE_SLURM_DIR'] = str(root / 'slurm')
    case = root / 'bare' / 'case1'
    parts = sorted(case.rglob('riser.*_*.rst'))
    if not parts:
        return
    step = int(parts[0].name.split('.')[1].split('_')[0])
    mine = [p for p in parts if p.name.startswith(f'riser.{step}_')]
    for n, f in enumerate(mine):
        os.utime(f, (1000 + n, 1000 + n))
    results, _, _ = gather(resolve_cases('case1', root / 'bare'), 'local')
    snap = dict((s.name, s) for s, _ in results)['case1']
    assert snap.rst_time[step] == 1000
