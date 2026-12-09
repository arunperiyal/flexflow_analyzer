"""case status update --since: when the case was computed again from step 0 (Phase 57)."""

import argparse
import time

import pytest

from src.commands.case.status_impl.command import execute_status
from src.core import case_status


def args(case, **kw):
    base = dict(what='update', case=str(case), message=None, state=None, since=None,
                no_create=False, help=False)
    base.update(kw)
    return argparse.Namespace(**base)


def test_since_is_kept_in_the_header_and_logged(tmp_path):
    assert execute_status(args(tmp_path, since='2026-12-02 09:30')) == 0
    meta, body = case_status.read(tmp_path)
    assert meta['run_since'] == '2026-12-02 09:30'
    assert 'computed again from step 0 at 2026-12-02 09:30' in body
    assert case_status.run_since(tmp_path) == time.mktime((2026, 12, 2, 9, 30, 0, 0, 0, -1))


def test_a_second_declaration_replaces_the_first(tmp_path):
    execute_status(args(tmp_path, since='2026-12-02 09:30'))
    execute_status(args(tmp_path, since='2026-12-03'))
    meta, _ = case_status.read(tmp_path)
    assert meta['run_since'] == '2026-12-03 00:00'
    assert case_status.read(tmp_path)[0]['state'] == 'new'      # the rest of the header stays


@pytest.mark.parametrize('text', ['yesterday', '2026-13-40', ''])
def test_a_bad_time_is_refused(tmp_path, text):
    if not text:
        return
    assert execute_status(args(tmp_path, since=text)) == 2
    assert case_status.run_since(tmp_path) is None


def test_the_future_is_refused(tmp_path):
    future = time.strftime('%Y-%m-%d %H:%M', time.localtime(time.time() + 86400 * 3))
    assert execute_status(args(tmp_path, since=future)) == 2
    assert case_status.run_since(tmp_path) is None


def test_no_declaration_reads_none(tmp_path):
    assert case_status.run_since(tmp_path) is None
    case_status.ensure(tmp_path)
    assert case_status.run_since(tmp_path) is None
