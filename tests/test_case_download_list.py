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


def test_dry_run_lists_and_writes_nothing(tmp_path, remote, capsys):
    local = tmp_path / 'CS1'                        # not there: no --force needed
    code, got = run(tmp_path, remote, local, dry_run=True, freq=200)
    assert code == 0 and got == []
    assert not local.exists() and not (tmp_path / 'state.json').exists()
    out = ' '.join(capsys.readouterr().out.split())
    assert 'riser.200.plt' in out and 'riser.300.plt' not in out and 'Nothing fetched' in out


def test_dry_run_json(tmp_path, remote, capsys):
    local = binary(tmp_path / 'CS1', {'riser.100.plt': 'aaaa'})
    code, got = run(tmp_path, remote, local, dry_run=True, json=True, time='100,300,999')
    doc = json.loads(capsys.readouterr().out)
    (case,) = doc['cases']
    assert code == 0 and got == [] and doc['ok'] and doc['command'] == 'case download plt'
    assert [(f['timestep'], f['bytes'], f['here']) for f in case['files']] == \
        [(100, 4, True), (300, 4, False)]
    assert case['missing_times'] == [999] and case['total_bytes'] == 8


def test_dry_run_missing(tmp_path, remote, capsys):
    local = binary(tmp_path / 'CS1', {'riser.100.plt': 'aaaa'})
    code, _ = run(tmp_path, remote, local, dry_run=True, missing=True, json=True)
    (case,) = json.loads(capsys.readouterr().out)['cases']
    assert code == 0 and 'riser.100.plt' not in [f['name'] for f in case['files']]


@pytest.mark.parametrize('bad', [dict(what=None), dict(what='rst'), dict(files=True),
                                 dict(dir='binary')])
def test_dry_run_that_cannot_list_transfers_nothing(tmp_path, remote, bad):
    local = tmp_path / 'CS1'
    local.mkdir()
    assert run(tmp_path, remote, local, dry_run=True, **bad) == (1, [])
    assert list(local.iterdir()) == []


def test_json_without_dry_run_is_refused(tmp_path, remote):
    local = tmp_path / 'CS1'
    local.mkdir()
    assert run(tmp_path, remote, local, json=True) == (1, [])
