"""`--delete-run-files` and `case organise out --on-remote`: what an unwatched
run may delete."""

import os
import subprocess
import sys
from pathlib import Path

from src.commands.auto.apply import run_files_only
from src.core.auto.decide import CasePlan
from src.core.chain import Chain, RemoteCopies

REPO = Path(__file__).resolve().parent.parent


def test_only_out_and_rst_stay_in_the_delete_stage():
    plan = CasePlan('C1', 'running')
    for key in ('delete-ascii', 'delete-binary', 'delete-out', 'thin-rst', 'delete-vtu'):
        plan.step('plt', 'delete', key, f'case organise {key}')
    plan.step('plt', 'post', 'post', 'run post')
    got = [(s.key, s.command) for s in run_files_only(plan).steps]
    assert got == [('delete-ascii', 'case organise delete-ascii --on-remote'),
                   ('delete-binary', 'case organise delete-binary'),
                   ('delete-out', 'case organise delete-out --on-remote'),
                   ('thin-rst', 'case organise thin-rst'), ('post', 'run post')]


def _chain(tmp_path, remote_written):
    (tmp_path / 'binary').mkdir()
    (tmp_path / 'RUN_1').mkdir()
    out = tmp_path / 'RUN_1' / 'riser.50_0.out'
    out.write_text('x')
    os.utime(out, (1000, 1000))
    good = {} if remote_written is None else {50: remote_written}
    return Chain(tmp_path, 'riser', tmp_path / 'RUN_1',
                 remote=RemoteCopies(lambda: (good, set(), None))), out


def test_on_remote_wants_a_verified_copy_newer_than_the_out(tmp_path):
    for n, (written, ok) in enumerate([(None, False), (900, False), (1100, True)]):
        (tmp_path / str(n)).mkdir()
        chain, out = _chain(tmp_path / str(n), written)
        assert chain.for_out(50, [out], on_remote=True).ok is ok


def test_a_whole_local_plt_is_not_enough(tmp_path, monkeypatch):
    from src.core import chain as chain_module
    chain, out = _chain(tmp_path, None)
    (tmp_path / 'binary' / 'riser.50.plt').write_text('x')
    monkeypatch.setattr(chain_module, 'check_plt', lambda p: type('C', (), {'ok': True})())
    assert chain.for_out(50, [out]).ok                      # the hand command's rule
    assert not chain.for_out(50, [out], on_remote=True).ok
    ascii_plt = tmp_path / 'RUN_1' / 'riser.50.plt'
    ascii_plt.write_text('x')
    os.utime(ascii_plt, (1000, 1000))
    assert chain.for_ascii(50).ok
    assert not chain.for_ascii(50, on_remote=True).ok
