"""A binary PLT that is cut short is never sent over the remote's copy."""
from src.core.transfer.cloud import LocalCloud, send_checked

from checked_remote import checked_mock
from plt_files import write_plt


def test_a_cut_short_binary_plt_is_not_sent(tmp_path):
    local = tmp_path / 'case' / 'binary' / 'riser.50.plt'
    local.parent.mkdir(parents=True)
    local.write_bytes(b'#!TDV112' + b'x' * 40)
    ssh = checked_mock()
    res = send_checked(ssh, local, '/r/case/binary/riser.50.plt', mkdir=False)
    assert not res.ok and 'not sent' in res.detail
    ssh.upload_file.assert_not_called()


def test_a_local_cloud_keeps_its_copy_too(tmp_path):
    local = tmp_path / 'case' / 'binary' / 'riser.50.plt'
    local.parent.mkdir(parents=True)
    local.write_bytes(b'short')
    there = tmp_path / 'cloud' / 'case' / 'binary' / 'riser.50.plt'
    there.parent.mkdir(parents=True)
    there.write_bytes(b'the good copy')
    res = LocalCloud(tmp_path / 'cloud').put(local, 'case', 'binary/riser.50.plt')
    assert not res.ok
    assert there.read_bytes() == b'the good copy'


def test_a_whole_binary_plt_is_sent(tmp_path):
    (tmp_path / 'case' / 'binary').mkdir(parents=True)
    local = write_plt(tmp_path / 'case' / 'binary' / 'riser.50.plt')
    res = send_checked(checked_mock(), local, '/r/case/binary/riser.50.plt', mkdir=False)
    assert res.ok, res.detail
