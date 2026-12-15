"""`run check`: what counts as an error."""

from rich.console import Console

from src.commands.run.check_impl.command import (check_required_directories,
                                                  check_required_files,
                                                  check_slurm_output_for_errors,
                                                  display_summary)


def files(case):
    return {name: mark for mark, name, _, _ in check_required_files(case, False, Console())}


def test_a_volume_file_is_wanted_only_when_the_config_names_one(tmp_path):
    (tmp_path / 'simflow.config').write_text('#vols = riser.vols\n')
    assert not any('vols' in name for name in files(tmp_path))
    (tmp_path / 'simflow.config').write_text('vols = riser.vols\n')
    assert files(tmp_path)['riser.vols'] == '✗'
    (tmp_path / 'riser.vols').write_text('')
    assert files(tmp_path)['riser.vols'] == '✓'


def test_interconnect_warnings_are_not_errors_and_repeats_are_counted(tmp_path):
    log = tmp_path / 'slurm-1.out'
    noise = ('WARNING: There was an error initializing an OpenFabrics device.\n'
             '[[57147,1],39] error obtaining device attributes for mlx5_0 errno says Success\n')
    log.write_text(noise)
    assert check_slurm_output_for_errors(log) == ('success', [])
    log.write_text(noise + 'unable to open file riser.cas; No such file\n' * 3 + 'Error: failed\n')
    assert check_slurm_output_for_errors(log) == (
        'failure', ['unable to open file riser.cas; No such file (3 times)', 'Error: failed'])


def test_verbose_is_not_suggested_to_one_already_using_it(capsys):
    results = {'files': [('✗', 'riser.def', 'Problem definition file', 'red')]}
    display_summary(results, Console(), verbose=False)
    assert 'run check --verbose' in capsys.readouterr().out
    display_summary(results, Console(), verbose=True)
    assert '--verbose' not in capsys.readouterr().out


def test_a_folder_a_job_will_create_is_a_warning_not_an_error(tmp_path):
    marks = {name: mark for mark, name, _, _ in check_required_directories(tmp_path, False, Console())}
    assert marks['binary/'] == '⚠'
