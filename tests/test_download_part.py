"""A download that stops leaves what was there, and no half file."""
from pathlib import Path

import pytest

from src.utils.ssh_client import SSHClientWrapper


def client(get):
    ssh = SSHClientWrapper('h', 'u', 'p')
    ssh.connected = True
    ssh.sftp_client = type('Sftp', (), {'stat': lambda self, p: None,
                                        'get': lambda self, r, l, callback=None: get(Path(l))})()
    return ssh


@pytest.mark.parametrize('stop, raised', [(OSError, IOError), (KeyboardInterrupt, KeyboardInterrupt)])
def test_a_stopped_download_keeps_the_old_file(tmp_path, stop, raised):
    def half(path):
        path.write_bytes(b'ha')
        raise stop('dropped')
    local = tmp_path / 'riser.50.plt'
    local.write_bytes(b'the old one')
    with pytest.raises(raised):
        client(half).download_file('/r/riser.50.plt', str(local))
    assert local.read_bytes() == b'the old one'
    assert [p.name for p in tmp_path.iterdir()] == ['riser.50.plt']


def test_a_whole_download_takes_the_name(tmp_path):
    local = tmp_path / 'sub' / 'riser.50.plt'
    client(lambda p: p.write_bytes(b'all of it')).download_file('/r/riser.50.plt', str(local))
    assert local.read_bytes() == b'all of it'
