"""run main does not submit a second main job of a case."""

import argparse
from types import SimpleNamespace

from rich.console import Console

from src.commands.run.main_impl import guard
from src.core import slurm


def job(jobid, name, state):
    return slurm.Job(jobid, name, state, 'medium', '/c/CS1')


def console(tmp_path):
    return Console(file=open(tmp_path / 'out.txt', 'w'), width=200)


def text(tmp_path):
    return (tmp_path / 'out.txt').read_text()


def stub(monkeypatch, jobs=None, error=False):
    monkeypatch.setattr(slurm, 'available', lambda: True)

    def case_jobs(case_dir):
        if error:
            raise slurm.QueueError('squeue failed')
        return jobs
    monkeypatch.setattr(slurm, 'case_jobs', case_jobs)


def test_a_running_main_job_refuses(tmp_path, monkeypatch):
    stub(monkeypatch, [job('11', 'mainCS1', 'RUNNING')])
    c = console(tmp_path)
    assert not guard.check_no_main_job(tmp_path, argparse.Namespace(), c)
    c.file.flush()
    assert '11 (RUNNING)' in text(tmp_path) and 'Not submitted' in text(tmp_path)


def test_a_queued_main_job_refuses(tmp_path, monkeypatch):
    stub(monkeypatch, [job('12', 'mainCS1', 'PENDING')])
    assert not guard.check_no_main_job(tmp_path, argparse.Namespace(), console(tmp_path))


def test_post_and_ended_jobs_do_not_count(tmp_path, monkeypatch):
    stub(monkeypatch, [job('13', 'postCS1', 'RUNNING'), job('14', 'mainCS1', 'COMPLETED')])
    assert guard.check_no_main_job(tmp_path, argparse.Namespace(), console(tmp_path))


def test_no_jobs_goes_on(tmp_path, monkeypatch):
    stub(monkeypatch, [])
    assert guard.check_no_main_job(tmp_path, argparse.Namespace(), console(tmp_path))


def test_dependency_is_allowed(tmp_path, monkeypatch):
    stub(monkeypatch, [job('11', 'mainCS1', 'RUNNING')])
    assert guard.check_no_main_job(tmp_path, SimpleNamespace(dependency='11'), console(tmp_path))


def test_dry_run_only_warns(tmp_path, monkeypatch):
    stub(monkeypatch, [job('11', 'mainCS1', 'RUNNING')])
    c = console(tmp_path)
    assert guard.check_no_main_job(tmp_path, argparse.Namespace(), c, dry=True)
    c.file.flush()
    assert 'would be refused' in text(tmp_path)


def test_an_unreadable_queue_says_so_and_goes_on(tmp_path, monkeypatch):
    stub(monkeypatch, error=True)
    c = console(tmp_path)
    assert guard.check_no_main_job(tmp_path, argparse.Namespace(), c)
    c.file.flush()
    assert 'not checked' in text(tmp_path)
