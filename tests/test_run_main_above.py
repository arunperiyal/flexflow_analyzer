"""run main lists the restart sets above its start step and asks before deleting (Phase 57)."""

import argparse
import subprocess
import sys
from pathlib import Path

import pytest
from rich.console import Console

from src.commands.run.main_impl import above
from src.core.simflow_config import SimflowConfig

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def case(tmp_path):
    root = tmp_path / 'dummy'
    subprocess.run([sys.executable, str(REPO / 'tools' / 'make_dummy.py'), '--root', str(root)],
                   check=True, capture_output=True)
    case_dir = root / 'bare' / 'case1'
    cfg = SimflowConfig.find(case_dir)
    sets = above.restart_sets(cfg.run_dir(case_dir), cfg.problem)
    assert len(sets) >= 3, sets
    return case_dir, cfg, sorted(sets)


def args(**kw):
    base = dict(reset=False, restart=None, restart_last=False, delete_above=False)
    base.update(kw)
    return argparse.Namespace(**base)


def run(case_dir, a, answer=None, monkeypatch=None, dry=False):
    out = Console(record=True, width=200)
    if monkeypatch is not None:
        monkeypatch.setattr('builtins.input', lambda prompt='': answer)
    ok = above.check_above(case_dir, a, out, dry=dry)
    return ok, out.export_text()


def present(case_dir, cfg):
    return sorted(above.restart_sets(cfg.run_dir(case_dir), cfg.problem))


def test_start_step_follows_the_mode(case):
    _, cfg, _ = case
    assert above.start_step(cfg, args(reset=True)) == 0
    assert above.start_step(cfg, args(restart=300)) == 300
    assert above.start_step(cfg, args(restart_last=True)) is None


def test_a_reset_lists_every_set_and_deletes_on_yes(case, monkeypatch):
    case_dir, cfg, steps = case
    ok, text = run(case_dir, args(reset=True), 'y', monkeypatch)
    assert ok and f"({len(steps)} sets" in text and 'Deleted' in text
    assert present(case_dir, cfg) == []


def test_no_keeps_the_sets(case, monkeypatch):
    case_dir, cfg, steps = case
    ok, text = run(case_dir, args(restart=steps[0]), 'n', monkeypatch)
    assert ok and 'Kept' in text
    assert present(case_dir, cfg) == steps


def test_abort_stops_the_submission(case, monkeypatch):
    case_dir, cfg, steps = case
    ok, text = run(case_dir, args(reset=True), 'a', monkeypatch)
    assert not ok and 'nothing submitted' in text
    assert present(case_dir, cfg) == steps


def test_only_the_sets_above_the_start_step_go(case, monkeypatch):
    case_dir, cfg, steps = case
    ok, _ = run(case_dir, args(restart=steps[0], delete_above=True))
    assert ok and present(case_dir, cfg) == [steps[0]]


def test_restarting_below_the_newest_set_says_so(case, monkeypatch):
    case_dir, cfg, steps = case
    _, text = run(case_dir, args(restart=steps[0]), 'n', monkeypatch)
    assert f"newest complete restart set is {steps[-1]}" in text
    assert f"--time {steps[-1]}" in text


def test_restarting_from_the_newest_set_has_nothing_above(case):
    case_dir, cfg, steps = case
    ok, text = run(case_dir, args(restart=steps[-1]))
    assert ok and 'above step' not in text and present(case_dir, cfg) == steps


def test_dry_run_deletes_nothing(case):
    case_dir, cfg, steps = case
    ok, text = run(case_dir, args(reset=True), dry=True)
    assert ok and 'dry-run' in text and present(case_dir, cfg) == steps


def test_an_active_main_job_stops_any_deletion(case, monkeypatch):
    case_dir, cfg, steps = case
    monkeypatch.setattr(above, '_main_job_active', lambda d: True)
    ok, text = run(case_dir, args(reset=True, delete_above=True))
    assert ok and 'nothing is deleted' in text and present(case_dir, cfg) == steps


def test_restart_from_the_last_written_file_is_not_judged(case):
    case_dir, cfg, steps = case
    ok, text = run(case_dir, args(restart_last=True))
    assert ok and text.strip() == '' and present(case_dir, cfg) == steps
