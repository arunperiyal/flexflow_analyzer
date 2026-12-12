"""`case download plt --time`: separate steps (and --dry-run, the listing)."""

import json
from unittest.mock import patch

import pytest

from src.commands.case.download_impl import command as transfer
from src.commands.case.download_impl.command import parse_steps, select_steps
from test_case_transfer_missing import FULL, FakeRemote, binary, command, namespace


@pytest.fixture
def remote(tmp_path):
    return binary(tmp_path / 'remote', FULL)


def run(tmp_path, remote, local, **kw):
    ssh = FakeRemote(remote)
    args = namespace(case=str(local), **{'missing': False, **kw})
    with patch.object(transfer, 'SSHClientWrapper', return_value=ssh):
        code = command(tmp_path).execute_download(args)
    return code, sorted(n for n in ssh.sent if n.startswith('riser'))


def test_parse_steps():
    assert parse_steps('300,100, 100') == [100, 300]
    assert parse_steps(None) is None
    for bad in ('', '1-5', '10,', 'a'):
        with pytest.raises(ValueError):
            parse_steps(bad)


def test_select_named_steps():
    names = ['r.1.plt', 'r.2.plt', 'r.3.plt', 'x.py']
    assert select_steps(names, None, times=[1, 3]) == (['r.1.plt', 'r.3.plt'], ['x.py'])


def test_time_fetches_those_steps_and_names_the_absent(tmp_path, remote, capsys):
    local = tmp_path / 'CS1'
    local.mkdir()
    code, got = run(tmp_path, remote, local, time='100,300,999')
    assert code == 0 and got == ['riser.100.plt', 'riser.300.plt']
    assert 'not on the remote: step 999' in ' '.join(capsys.readouterr().out.split())


@pytest.mark.parametrize('other', [dict(t1=100), dict(freq=100)])
def test_time_beside_another_selection_is_refused(tmp_path, remote, other, capsys):
    local = tmp_path / 'CS1'
    local.mkdir()
    assert run(tmp_path, remote, local, time='100', **other) == (1, [])
    assert 'cannot be typed together' in ' '.join(capsys.readouterr().out.split())


def test_time_needs_plt(tmp_path, remote):
    local = tmp_path / 'CS1'
    local.mkdir()
    assert run(tmp_path, remote, local, what='rst', time='100') == (1, [])
