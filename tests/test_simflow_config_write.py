"""A write of simflow.config that fails leaves the old file."""
import pytest

from src.core import simflow_config


def test_a_failed_write_keeps_the_old_file(tmp_path, monkeypatch):
    path = tmp_path / 'simflow.config'
    path.write_text('restartFlag = 1\n')

    def full(*args):
        raise OSError(28, 'No space left on device')
    cfg = simflow_config.SimflowConfig(path)
    monkeypatch.setattr(simflow_config.os, 'replace', full)
    with pytest.raises(OSError):
        cfg.comment_out_keys(['restartFlag'])
    assert path.read_text() == 'restartFlag = 1\n'
    assert [p.name for p in tmp_path.iterdir()] == ['simflow.config']
