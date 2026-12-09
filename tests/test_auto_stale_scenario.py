"""Phase 57 from start to finish: a case ran to its end, was computed again from step 0, and
the job has ended (its live history archived). The first run's files are still there, local
and on the remote. `auto show` must not count them (docs/architecture/stale_run.md)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from src.commands.auto.show import gather, resolve_cases
from src.core import case_status

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def dummy(tmp_path, monkeypatch):
    root = tmp_path / 'dummy'
    subprocess.run([sys.executable, str(REPO / 'tools' / 'make_dummy.py'), '--root', str(root)],
                   check=True, capture_output=True)
    monkeypatch.setenv('PATH', f"{root / 'bin'}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv('FAKE_SLURM_DIR', str(root / 'slurm'))
    return root


def look(dummy, case='case1'):
    results, _, problems = gather(resolve_cases(case, dummy / 'bare'), 'local')
    assert problems == []
    return dict((s.name, (s, p)) for s, p in results)[case]


def age(path, when):
    os.utime(path, (when, when))


def make_first_run_old(dummy, steps, case='case1'):
    """Mark the files of `steps` (restart sets here, PLTs on the remote) as written long
    before the job that computed the case again."""
    snap, _ = look(dummy, case)
    long_ago = snap.main_start - 10 * 86400
    run = dummy / 'bare' / case / 'RUN_1'
    for t in steps:
        for f in run.glob(f'riser.{t}_*.rst'):
            age(f, long_ago)
        for f in (dummy / 'cloud' / 'bare' / case).rglob(f'riser.{t}.plt'):
            age(f, long_ago)
    return long_ago


def test_before_anything_is_marked_nothing_is_old(dummy):
    snap, plan = look(dummy)
    assert not plan.ctx.get('stale_rst') and not plan.ctx.get('stale_plt')


def test_the_first_runs_sets_are_not_the_newest_after_the_job_ends(dummy):
    make_first_run_old(dummy, (600, 800, 1000))
    snap, plan = look(dummy)
    assert snap.live is None                       # the live history is archived: no solver step
    assert plan.ctx['stale_rst'] == [600, 800, 1000]
    assert 1000 not in (plan.ctx.get('rst_newest_kept') or [])


def test_the_first_runs_plts_on_the_remote_are_posted_again(dummy):
    make_first_run_old(dummy, (100, 150))
    _, plan = look(dummy)
    assert plan.ctx['stale_plt'] == [100, 150]
    assert any('The run began at step 0' in i.text for i in plan.items if i.kind == 'flag')


def test_a_declared_reset_marks_the_files_below_a_restart_step(dummy):
    # the same case, but also restarted later from 400; the reset to 0 was declared
    snap, _ = look(dummy)
    long_ago = make_first_run_old(dummy, (200, 400))
    case_status.set_header(dummy / 'bare' / 'case1', 'run_since',
                           case_status.stamp(long_ago + 86400))
    _, plan = look(dummy)
    assert {200, 400} <= set(plan.ctx.get('stale_rst') or [])
    assert any('declared' in t for t in [i.text for i in plan.items if i.kind == 'flag'])
