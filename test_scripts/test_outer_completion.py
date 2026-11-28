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


def test_the_program_name_in_front_of_the_line_is_dropped(tmp_path):
    assert run('ff case or', tmp_path) == run('case or', tmp_path) == ['organise']


@pytest.mark.parametrize('shell', ['bash', 'zsh', 'fish'])
def test_the_scripts_hold_no_command_names(shell):
    sys.path.insert(0, str(ROOT))
    from src.cli.completion import generate_completion_script
    script = generate_completion_script(shell)
    assert '--complete' in script
    for gone in ('info', 'new', 'preview', 'statistics', 'config', 'plot', 'organise'):
        assert f' {gone} ' not in script and f'"{gone} ' not in script


def test_the_bash_script_completes_in_bash(tmp_path):
    from src.cli.completion import generate_completion_script
    script = tmp_path / 'c.bash'
    script.write_text(generate_completion_script('bash'))
    out = subprocess.run(
        ['bash', '-c', f"source {script}; COMP_LINE='ff case organise o'; COMP_POINT=${{#COMP_LINE}}; "
                       "_flexflow_complete; printf '%s\\n' \"${COMPREPLY[@]}\""],
        capture_output=True, text=True, env={'HOME': str(tmp_path), 'PATH': '/usr/bin:/bin'})
    assert out.stdout.split() == ['out']


def test_install_and_uninstall_write_into_home(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setattr(Path, 'home', lambda: tmp_path)
    from src.cli.completion import install_completion, get_completion_install_path, uninstall_completion
    assert install_completion('bash') and get_completion_install_path('bash').exists()
    assert uninstall_completion('bash') and not get_completion_install_path('bash').exists()
