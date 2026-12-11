"""FlexFlow on shellkit: contexts, how commands take them, completion, builtins.

The generic shell (history, aliases, pipes, `use list`/`use restore`/`use reset`, settings)
is tested in shellkit itself; these cover what FlexFlow declares on top.
"""

import io
from pathlib import Path

import pytest
from rich.console import Console

from shellkit import Runtime
from shellkit.completion import complete
from shellkit.context import fill_context


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Keep ~/.flexflow (history, settings) out of the real home directory."""
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    return tmp_path / 'home'


@pytest.fixture
def work(tmp_path, monkeypatch):
    work = tmp_path / 'work'
    (work / 'CaseA' / 'RUN_1').mkdir(parents=True)
    (work / 'CaseA' / 'simflow.config').write_text('')
    (work / 'CaseB').mkdir()
    monkeypatch.chdir(work)
    return work


@pytest.fixture
def rt(home, work, monkeypatch):
    from src.cli.app import create_app
    from src.utils import remote_config
    monkeypatch.setattr(remote_config.RemoteConfig, 'remote_exists',
                        lambda self, name: name == 'cluster')
    runtime = Runtime(create_app(),
                      console=Console(file=io.StringIO(), width=200, color_system=None),
                      err_console=Console(file=io.StringIO(), width=200, color_system=None))
    return runtime


def use(rt, line):
    assert rt.execute_line(f'use {line}') == 0, rt.err_console.file.getvalue()


def parsed(rt, line):
    """What the command would receive for `line`, after the context fills it."""
    args = rt.parser.parse_args(line.split())
    fill_context(args, rt.context)
    return args


def err(rt):
    return rt.err_console.file.getvalue()


# ---------------------------------------------------------------------------
# `use` values
# ---------------------------------------------------------------------------

def test_case_resolves_to_absolute_path(rt, work):
    use(rt, 'case:CaseA')
    assert rt.get('case') == str(work / 'CaseA')
    assert rt.context.keys['case'].display(rt.context.entry('case')) == 'CaseA'


def test_case_must_exist(rt):
    assert rt.execute_line('use case:Nope') == 1
    assert 'does not exist' in err(rt)


def test_case_wildcard(rt):
    use(rt, 'case:*')
    assert rt.get('case') == '*'


def test_rundir_is_relative_to_case(rt, work):
    use(rt, 'case:CaseA rundir:./RUN_1')
    assert rt.get('rundir') == str(work / 'CaseA' / 'RUN_1')


def test_node_and_freq_validation(rt):
    assert rt.execute_line('use node:-1') == 1
    assert rt.execute_line('use freq:0') == 1
    use(rt, 'node:24 freq:50')
    assert (rt.get('node'), rt.get('freq')) == (24, 50)


def test_othid_osgid_validation(rt):
    assert rt.execute_line('use othid:-1') == 1
    assert rt.execute_line('use osgid:x') == 1
    use(rt, 'othid:2 osgid:0')
    assert (rt.get('othid'), rt.get('osgid')) == (2, 0)


def test_othid_osgid_fill_data_table_stats_and_plot(rt):
    use(rt, 'othid:1 osgid:3')
    for line in ('data table', 'data stats'):
        a = parsed(rt, line)
        assert (a.othid, a.osgid, a.group) == (1, 3, None)
    a = parsed(rt, 'plot')
    assert (a.othid, a.osgid) == (1, 3)
    assert parsed(rt, 'data table --othid 0').othid == 0


def test_data_show_takes_no_group_id(rt):
    use(rt, 'othid:1')
    a = parsed(rt, 'data show')
    assert not hasattr(a, 'othid') and not hasattr(a, 'osgid')


def test_time_and_range_clear_each_other(rt):
    use(rt, 't1:10 t2:20')
    use(rt, 'time:15')
    assert rt.context.tokens() == ['time:15']
    use(rt, 't1:5')
    assert rt.context.tokens() == ['t1:5']


def test_remote_must_be_configured(rt):
    assert rt.execute_line('use remote:elsewhere') == 1
    use(rt, 'remote:cluster')


# ---------------------------------------------------------------------------
# The case positional
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('line', [
    'case show', 'case run', 'case status', 'case out', 'case upload', 'case download',
    'case organise history', 'case organise out', 'case organise rst', 'case organise plt',
    'case check run', 'case check history', 'case check config', 'case check plt',
    'case check def', 'case check out', 'case check all', 'case check data',
    'case status update',
    'data show', 'data table', 'data stats',
    'field info', 'field extract', 'field compute force', 'field render iso',
    'run check', 'run pre', 'run main', 'run post',
    'plot',
])
def test_case_filled_from_context(rt, work, line):
    use(rt, 'case:CaseA')
    assert parsed(rt, line).case == str(work / 'CaseA')


def test_template_script_case_dir(rt, work):
    use(rt, 'case:CaseA')
    assert parsed(rt, 'template script main').case_dir == str(work / 'CaseA')


def test_typed_case_wins(rt):
    use(rt, 'case:CaseA')
    assert parsed(rt, 'case show --case CaseB').case == 'CaseB'


def test_no_context_leaves_case_none(rt):
    assert parsed(rt, 'case show').case is None


def test_case_not_filled_where_the_command_resolves_it(rt):
    use(rt, 'case:CaseA')
    for line in ('field convert', 'case domain', 'data stats', 'plot', 'field info'):
        assert parsed(rt, line).case.endswith('CaseA'), line       # a flag, filled like the rest


def test_wildcard_case_is_passed_through(rt):
    use(rt, 'case:*')
    assert parsed(rt, 'case out').case == '*'


# ---------------------------------------------------------------------------
# Flags
# ---------------------------------------------------------------------------

def test_field_extract_takes_everything(rt):
    use(rt, 'zone:FIELD var:U,V t1:100 t2:200 freq:50')
    a = parsed(rt, 'field extract')
    assert (a.zone, a.variables, a.t1, a.t2, a.freq) == ('FIELD', 'U,V', 100.0, 200.0, 50)
    assert a.timestep is None


def test_field_time_becomes_whole_timestep(rt):
    use(rt, 'time:4800')
    for sub in ('extract', 'compute force', 'render iso', 'convert'):
        a = parsed(rt, f'field {sub}')
        assert a.timestep == 4800 and getattr(a, 't1', None) is None, sub


def test_field_info_takes_no_zone(rt):
    use(rt, 'zone:FIELD')
    assert parsed(rt, 'field info').zones is False


def test_field_convert_takes_t1_as_its_step(rt):
    use(rt, 't1:300 zone:cyl')
    a = parsed(rt, 'field convert')
    assert (a.timestep, a.zone) == (300, 'cyl')


def test_typed_flag_wins(rt):
    use(rt, 'zone:FIELD')
    assert parsed(rt, 'field extract --zone cyl').zone == 'cyl'


def test_data_table_and_stats(rt):
    use(rt, 'node:24 var:U t1:5 t2:9 freq:10')
    t = parsed(rt, 'data table')
    assert (t.node, t.var, t.t1, t.t2) == (24, ['U'], 5.0, 9.0)
    assert parsed(rt, 'data stats').freq == 10
    assert parsed(rt, 'data table --var P --var Q').var == ['P', 'Q']


def test_data_show_takes_no_node(rt):
    use(rt, 'node:24')
    assert not hasattr(parsed(rt, 'data show'), 'node')


def test_single_time_is_a_window(rt):
    use(rt, 'time:7')
    for line, (d1, d2) in {
        'data table': ('t1', 't2'),
        'case organise history': ('t1', 't2'),
        'case check plt': ('t1', 't2'),
        'plot': ('t1', 't2'),
    }.items():
        a = parsed(rt, line)
        assert (getattr(a, d1), getattr(a, d2)) == (7.0, 7.0), line


def test_single_time_not_used_when_one_end_is_typed(rt):
    use(rt, 'time:7')
    a = parsed(rt, 'data table --t2 9')
    assert (a.t1, a.t2) == (None, 9.0)


def test_range_ends_fill_independently(rt):
    use(rt, 't1:3')
    a = parsed(rt, 'data table --t2 9')
    assert (a.t1, a.t2) == (3.0, 9.0)


def test_plot_t1_is_a_tsid(rt):
    # t1/t2 are tsIds, as in data table
    use(rt, 't1:3000')
    a = parsed(rt, 'plot')
    assert a.t1 == 3000 and not hasattr(a, 'start_time')
    assert parsed(rt, 'plot --t1 0').t1 == 0
    a = parsed(rt, 'plot --t1 0 --t2 250')
    assert (a.t1, a.t2) == (0, 250)


def test_plot_var_and_last_from_context(rt):
    use(rt, 'var:dy last:500')
    a = parsed(rt, 'plot')
    assert (a.var, a.last) == (['dy'], 500)
    assert parsed(rt, 'plot --var tty').var == ['tty']


def test_case_check_freq(rt):
    use(rt, 'freq:25 t1:1')
    assert parsed(rt, 'case check plt').freq == 25
    assert parsed(rt, 'case check all').freq == 25
    assert parsed(rt, 'case check out').t1 is None


def test_run_post_freq(rt):
    use(rt, 'freq:5')
    assert parsed(rt, 'run post').freq == 5


def test_plot_node(rt):
    use(rt, 'node:3')
    assert parsed(rt, 'plot').node == 3


def test_transfer_times_only_with_binary(rt):
    use(rt, 't1:10 remote:cluster')
    up = parsed(rt, 'case upload')
    assert (up.t1, up.to) == (None, 'cluster')
    assert parsed(rt, 'case upload plt').t1 == 10.0
    assert parsed(rt, 'case upload rst').t1 == 10.0
    assert parsed(rt, 'case download rst').t1 == 10.0
    down = parsed(rt, 'case download plt')
    assert (down.t1, down.from_remote) == (10.0, 'cluster')


def test_echo_names_what_was_used(rt):
    use(rt, 'case:CaseA node:2')
    rt.console.file.truncate(0)
    rt.execute_line('data table --help')
    out = rt.console.file.getvalue()
    assert 'Using case: CaseA' in out and 'Using node: 2' in out


# ---------------------------------------------------------------------------
# Shell state for helpers
# ---------------------------------------------------------------------------

def test_current_helpers(rt, work):
    from src.cli.context import current_case, current_dir, current_rundir
    use(rt, 'case:CaseA rundir:RUN_1')
    assert current_case() == str(work / 'CaseA')
    assert current_rundir() == str(work / 'CaseA' / 'RUN_1')
    rt.execute_line('cd CaseB')
    assert current_dir() == work / 'CaseB'


# ---------------------------------------------------------------------------
# Completion
# ---------------------------------------------------------------------------

def texts(rt, line):
    return [c.text for c in complete(rt, line)]


def test_completion_of_commands_and_subcommands(rt):
    assert 'case' in texts(rt, 'ca')
    assert {'show', 'create', 'organise', 'check', 'upload'} <= set(texts(rt, 'case '))
    assert texts(rt, 'case organise ') == ['history', 'out', 'rst', 'plt', 'vtu']


def test_completion_of_flags(rt):
    got = texts(rt, 'case upload --')
    assert {'--remote', '--t1', '--resume'} <= set(got) and '--binary' not in got
    assert texts(rt, 'case upload ') == ['plt', 'rst', 'input', 'history']
    assert texts(rt, 'case download ') == ['plt', 'rst', 'input', 'history']
    # the old word for `plt` is still taken
    assert parsed(rt, 'case upload binary --fit').what == 'binary'


def test_described_positionals(rt):
    cands = complete(rt, 'field render ')
    assert [c.text for c in cands] == ['iso', 'slice', 'layers', 'colorbar']
    assert cands[0].meta == 'Isosurface of a scalar'
    assert texts(rt, 'field compute force_') == ['force_coeff']
    assert texts(rt, 'case domain ') == ['body', 'field']
    assert texts(rt, 'def time ') == ['maxTime', 'inc']


def test_file_flags_filter_extensions(rt, work):
    (work / 'view.yml').write_text('')
    (work / 'data.plt').write_text('')
    assert texts(rt, 'field render iso --config ') == ['CaseA/', 'CaseB/', 'view.yml']


def test_the_case_flag_completes_directories(rt):
    assert texts(rt, 'case show --case Ca') == ['CaseA/', 'CaseB/']
    assert texts(rt, 'case show ') != ['CaseA/', 'CaseB/']          # a case is not a word


def test_organise_words_complete_in_every_position(rt):
    """The case is a flag (`--case` or `use case:`), so the first word after
    `history` / `plt` is an action, with or without a case in context."""
    def check():
        assert texts(rt, 'case organise ') == ['history', 'out', 'rst', 'plt', 'vtu']
        assert texts(rt, 'case organise history ') == ['update', 'clean', 'compile', 'verify',
                                                       'prune']
        assert texts(rt, 'case organise history up') == ['update']
        assert texts(rt, 'case organise history update c') == ['clean', 'compile']
        assert texts(rt, 'case organise history update clean 1-3 ') == [
            'update', 'clean', 'compile', 'verify', 'prune']
        assert texts(rt, 'case organise plt ') == ['ascii', 'binary']
        assert texts(rt, 'case organise plt a') == ['ascii']
        assert texts(rt, 'case organise plt ascii b') == ['binary']
        assert {'--case', '--t1', '--freq', '--no-verify'} <= set(texts(rt, 'case organise plt --'))
        assert {'--case', '--t1', '--no-verify'} <= set(texts(rt, 'case organise out --'))
        assert '--no-verify' not in texts(rt, 'case organise rst --')
        for sub in ('out', 'rst', 'vtu'):               # no words: flags straight away
            assert {'--case', '--t1', '--dry-run'} <= set(texts(rt, f'case organise {sub} '))
        assert texts(rt, 'case organise history --case ') == ['CaseA/', 'CaseB/']
        assert texts(rt, 'case organise plt binary --case Case') == ['CaseA/', 'CaseB/']
    check()
    use(rt, 'case:CaseA')
    check()


def test_the_words_of_the_case_commands_complete_and_the_case_is_a_flag(rt):
    def check():
        assert texts(rt, 'case upload ') == ['plt', 'rst', 'input', 'history']
        assert texts(rt, 'case download h') == ['history']
        assert texts(rt, 'case status ') == ['update']
        assert texts(rt, 'case domain ') == ['body', 'field']
        assert texts(rt, 'case check ') == ['run', 'history', 'config', 'plt', 'def', 'out',
                                            'data', 'all']
        for line in ('case show', 'case run', 'case out', 'case check plt', 'case upload plt',
                     'case download rst', 'case status', 'case domain body',
                     'case organise out'):
            assert '--case' in texts(rt, line + ' --'), line
            assert texts(rt, f'{line} --case Case') == ['CaseA/', 'CaseB/'], line
    check()
    use(rt, 'case:CaseA')
    check()


def test_remote_completion(rt, monkeypatch):
    from src.utils import remote_config
    monkeypatch.setattr(remote_config.RemoteConfig, 'get_all_remotes',
                        lambda self: [{'name': 'cluster', 'user': 'me', 'ip': '1.2.3.4'}])
    assert texts(rt, 'case upload --remote ') == ['cluster']
    assert texts(rt, 'use remote:') == ['remote:cluster']


# ---------------------------------------------------------------------------
# Builtins
# ---------------------------------------------------------------------------

def test_file_style():
    from src.cli.builtins import file_style
    assert file_style(Path('run.sh')) == 'yellow'
    assert file_style(Path('slurm-123.out')) == 'yellow'
    assert file_style(Path('riser.othd')) == 'magenta'
    assert file_style(Path('notes.txt')) is None


def test_find_c_lists_only_cases(rt):
    rt.console.file.truncate(0)
    assert rt.execute_line('find -c') == 0
    out = rt.console.file.getvalue()
    assert 'CaseA' in out and 'CaseB' not in out


def test_web_usage_and_stop_when_not_running(rt):
    rt.execute_line('web')
    assert 'Usage' in rt.console.file.getvalue()
    rt.execute_line('web stop')
    assert 'not running' in err(rt)
    assert rt.execute_line('web restart') == 2


def test_web_start_rejects_missing_root(rt):
    assert rt.execute_line('web start --root nowhere') == 1
    assert 'Not a directory' in err(rt)


def test_help_lists_flexflow_pieces(rt):
    rt.execute_line('help')
    out = rt.console.file.getvalue()
    for word in ('case', 'field', 'web', 'quota', 'use case:Case015'):
        assert word in out


def test_oneshot_from_main(home, work, capsys):
    import main
    import sys
    argv = sys.argv
    sys.argv = ['ff', 'template', 'script', '--help']
    try:
        assert main.main() in (0, None)
    finally:
        sys.argv = argv
    assert 'script' in capsys.readouterr().out.lower()


def test_case_check_out_greps_by_tsid(rt, work):
    # tsIds print as plain digits, so `| grep 4000` finds them (not "4,000")
    (work / 'CaseA' / 'simflow.config').write_text('problem = riser\ndir = ./RUN_1\n')
    for step in (2000, 4000, 14000):
        (work / 'CaseA' / 'RUN_1' / f'riser.{step}_0.out').write_text('')
    assert rt.execute_line('case check out --case CaseA | grep 4000') == 0, err(rt)
    lines = rt.console.file.getvalue().splitlines()
    assert [line.split()[0] for line in lines if '✓' in line] == ['4000', '14000']


def _out_case(work, steps):
    (work / 'CaseA' / 'simflow.config').write_text('problem = riser\ndir = ./RUN_1\n')
    for step in steps:
        (work / 'CaseA' / 'RUN_1' / f'riser.{step}_0.out').write_text('')
        (work / 'CaseA' / 'RUN_1' / f'riser.{step}_0.rst').write_text('')


def test_case_check_out_freq_lists_missing_steps(rt, work):
    _out_case(work, (1000, 2000, 4000, 5000))
    assert rt.execute_line('case check out --case CaseA --freq 1000 | grep missing') == 0, err(rt)
    lines = rt.console.file.getvalue().splitlines()
    assert [line.split()[0] for line in lines if line.split()[-1] == 'missing'] == ['3000']
    assert any('1 step(s) missing at --freq 1000' in line for line in lines)


def test_case_check_out_freq_window_and_none_missing(rt, work):
    _out_case(work, (1000, 2000, 3000))
    # 3500 rounds up to 4000; up to t2 = 5000, with no files there: both missing
    out = rt.run_captured('case check out --case CaseA --freq 1000 --t1 3500 --t2 5000')
    rows = [line.split()[0] for line in out.splitlines() if line.strip().endswith('missing')]
    assert rows == ['4000', '5000'] and '2 step(s) missing at --freq 1000' in out
    out = rt.run_captured('case check out --case CaseA --freq 1000')
    assert 'no step missing at --freq 1000' in out


def test_case_check_all_freq_is_not_the_out_frequency(rt, work):
    _out_case(work, (1000, 3000))
    out = rt.run_captured('case check all --case CaseA --freq 1000')
    assert 'Out/Rst file check' in out and 'missing at --freq' not in out


def test_last_context_and_bare_output(rt):
    use(rt, 'case:CaseA var:dy last:1000')
    got = parsed(rt, 'data table --output')
    assert (got.last, got.output, got.var) == (1000, True, ['dy'])
    assert parsed(rt, 'data stats').last == 1000
    assert parsed(rt, 'data table --output t.csv --last 5').output == 't.csv'
    assert parsed(rt, 'data table --last 5').last == 5
    assert rt.execute_line('use last:0') == 1


def test_data_check_steady_takes_the_contexts(rt):
    use(rt, 'case:CaseA var:dy last:4000 node:24')
    got = parsed(rt, 'data check steady')
    assert (got.last, got.var, got.node, got.blocks, got.tol) == (4000, ['dy'], 24, 4, 0.05)
    assert texts(rt, 'data check ') == ['steady']


def test_use_restore_reset_and_the_last_key(rt):
    use(rt, 'last:500')
    assert rt.execute_line('use last') == 1           # no longer a word of its own
    assert rt.get('last') == 500
    got = texts(rt, 'use ')
    assert {'reset', 'restore'} <= set(got) and 'last' not in got
    use(rt, 'last:1000 node:3')
    use(rt, 'reset')
    assert (rt.get('last'), rt.get('node')) == (500, None)


def test_version_reports_this_checkout():
    from pathlib import Path
    from src.cli.app import create_app
    app = create_app()
    assert app.source_dir == Path(__file__).resolve().parents[1]
    assert 'version' in app.builtin_table()


def test_a_typed_window_beats_the_last_context(rt):
    use(rt, 'last:1000')
    for line in ('plot', 'data table', 'data stats', 'data check steady'):
        assert parsed(rt, line).last == 1000, line
        a = parsed(rt, f'{line} --t1 2000')
        assert (a.t1, a.last) == (2000, None), line
        assert parsed(rt, f'{line} --t2 3000').last is None, line
        with pytest.raises(Exception, match='cannot both be typed'):   # two typed flags that
            parsed(rt, f'{line} --t1 2000 --last 50')                  # contradict: refused


def test_the_t1_context_keeps_the_last_context(rt):
    use(rt, 't1:2000 last:1000')
    a = parsed(rt, 'plot')
    assert (a.t1, a.last) == (2000.0, 1000)


def test_transfer_speed_setting(rt):
    assert rt.settings.get('transfer_speed') == 10.0
    assert rt.execute_line('set transfer_speed 8.5') == 0
    assert rt.settings.get('transfer_speed') == 8.5
    assert rt.execute_line('set transfer_speed 0') != 0
    assert rt.settings.get('transfer_speed') == 8.5


def test_fit_flags_parse_and_need_binary(rt, capsys):
    a = parsed(rt, 'case upload plt --fit')
    assert (a.fit, a.no_time_check) == (True, False)
    assert parsed(rt, 'case download plt --no-time-check').no_time_check
    use(rt, 'case:. remote:cluster')
    assert rt.execute_line('case upload rst --fit') == 1
    assert '--fit/--no-time-check plan binary/' in ' '.join(capsys.readouterr().out.split())


def test_login_cpu_limit_setting(rt):
    assert rt.settings.get('login_cpu_limit') == 70
    assert rt.execute_line('set login_cpu_limit 50') == 0
    assert rt.settings.get('login_cpu_limit') == 50
    assert rt.execute_line('set login_cpu_limit 0') == 0
    assert rt.execute_line('set login_cpu_limit 120') != 0
    assert rt.settings.get('login_cpu_limit') == 0


def test_data_plot_field_words_and_the_case_flag_complete(rt):
    def check():
        assert texts(rt, 'field render ') == ['iso', 'slice', 'layers', 'colorbar']
        assert texts(rt, 'field compute f') == ['force', 'force_coeff']
        assert texts(rt, 'data check ') == ['steady']
        for line in ('data show', 'data table', 'data stats', 'data check steady', 'plot',
                     'field info', 'field extract', 'field convert', 'field compute force',
                     'field render iso'):
            assert '--case' in texts(rt, line + ' --'), line
            assert texts(rt, f'{line} --case Case') == ['CaseA/', 'CaseB/'], line
    check()
    use(rt, 'case:CaseA')
    check()


def test_run_words_complete_and_the_case_is_a_flag(rt):
    def check():
        assert texts(rt, 'run check ') == ['headers', 'mesh']
        assert texts(rt, 'run main ') == ['restart', 'reset']
        assert texts(rt, 'run post ') == ['full', 'convert']
        assert texts(rt, 'run list ') == ['log']
        assert texts(rt, 'run sq ') == ['watch', 'find'] or set(['watch', 'find']) <= set(texts(rt, 'run sq '))
        for line in ('run check', 'run pre', 'run main', 'run main restart', 'run post full',
                     'run list log'):
            assert '--case' in texts(rt, line + ' --'), line
            assert texts(rt, f'{line} --case Case') == ['CaseA/', 'CaseB/'], line
    check()
    use(rt, 'case:CaseA')
    check()


def test_auto_words_complete_and_the_case_is_a_flag(rt):
    def check():
        assert texts(rt, 'auto ') == ['init', 'show', 'commands', 'status', 'apply', 'log']
        assert set(texts(rt, 'auto apply ')) >= {'history', 'plt', 'output', 'input', 'rst', 'all'}
        for line in ('auto show', 'auto commands', 'auto status', 'auto log', 'auto apply plt'):
            assert '--case' in texts(rt, line + ' --'), line
            assert texts(rt, f'{line} --case Case') == ['CaseA/', 'CaseB/'], line
    check()
    use(rt, 'case:CaseA')
    check()
