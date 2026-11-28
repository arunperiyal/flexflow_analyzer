"""Tab completion in the outer shell (bash, zsh, fish) reads the real command tree."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def run(line, home):
    out = subprocess.run([sys.executable, str(ROOT / 'main.py'), '--complete', line],
                         capture_output=True, text=True, cwd=home, env={'HOME': str(home), 'PATH': '/usr/bin:/bin'})
    assert out.returncode == 0, out.stderr
    return out.stdout.split()


def test_a_word_is_completed_to_the_whole_word(tmp_path):
    assert 'organise' in run('case or', tmp_path)
    assert set(run('case organise ', tmp_path)) >= {'history', 'out', 'plt', 'rst', 'vtu'}


def test_the_first_word_offers_commands_that_exist(tmp_path):
    words = run('', tmp_path)
    assert {'case', 'auto', 'run'} <= set(words)
    assert not {'info', 'new', 'preview', 'statistics', 'config'} & set(words)
