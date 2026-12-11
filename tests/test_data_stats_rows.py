"""`data stats --func maxloc|minloc|zeroloc` offers the PLT it chose, per case, to the
command after a `|` (shellkit rows): `data stats ... | case download plt`."""

import io
from types import SimpleNamespace

import pytest
from rich.console import Console

from src.commands.data.stats_impl.command import execute_statistics
from test_data_commands import args, case, registry  # noqa: F401  (fixtures)


@pytest.fixture
def offered(monkeypatch):
    rows = []
    monkeypatch.setattr('shellkit.current_runtime',
                        lambda: SimpleNamespace(emit=lambda r: rows.extend(r)))
    return rows


def test_maxloc_offers_the_plt_it_chose_for_each_case(registry, offered):
    execute_statistics(args(case="*", var=["aleDisp_x"], func=["maxloc"], freq=1))
    cases = [r['case'].rsplit('/', 1)[-1] for r in offered]
    assert cases == ['Good1', 'Good2']
    assert all(r['time'] and int(r['time']) >= 1 for r in offered)


def test_a_function_that_names_no_plt_offers_nothing(registry, offered):
    execute_statistics(args(case="*", var=["aleDisp_x"], func=["max"]))
    assert offered == []


def test_zeroloc_offers_both_directions(case, offered):
    execute_statistics(args(case=str(case), var=["aleDisp_x"], func=["zeroloc"], freq=1))
    assert len(offered) == 2 and {r['case'] for r in offered} == {str(case)}


def test_without_a_shell_nothing_is_needed(registry, monkeypatch):
    monkeypatch.setattr('shellkit.current_runtime', lambda: None)
    execute_statistics(args(case="*", var=["aleDisp_x"], func=["maxloc"], freq=1))


def test_an_older_shellkit_without_rows_still_gives_the_table(registry, monkeypatch, capsys):
    monkeypatch.setattr('shellkit.current_runtime', lambda: SimpleNamespace())   # no emit
    execute_statistics(args(case="*", var=["aleDisp_x"], func=["maxloc"], freq=1))
    assert 'maxloc' in capsys.readouterr().out


def test_piped_into_a_command_it_runs_per_case_at_that_step(registry, monkeypatch, tmp_path):
    from shellkit import Runtime
    from src.cli.app import create_app
    import shellkit.runtime
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    monkeypatch.setattr(shellkit.runtime, '_current', shellkit.runtime._current)
    out = io.StringIO()
    rt = Runtime(create_app(), console=Console(file=out, width=200, color_system=None),
                 err_console=Console(file=io.StringIO(), width=200, color_system=None))
    status = rt.execute_line('use freq:1; data stats --case * --var aleDisp_x --func maxloc | case show')
    text = out.getvalue()
    assert status == 0, text
    assert '── 1/2  case:Good1 time:' in text and '── 2/2  case:Good2 time:' in text
    assert text.count('Using case: ') == 2             # each run had its case from the row


def test_meanloc_crosses_the_mean_where_zeroloc_finds_nothing():
    import numpy as np
    from src.commands.data.stats_impl.command import _meanloc, _zeroloc
    tsids = np.arange(1, 201)
    values = 5.0 + np.sin(2 * np.pi * tsids / 40.0)              # never reaches zero
    times = tsids * 0.05
    assert _zeroloc(values, tsids, times, 10, "ascending")["count"] == 0
    for direction, offset_step in (("ascending", 0), ("descending", 20)):
        found = _meanloc(values, tsids, times, 10, direction)
        assert found["count"] >= 4 and found["mean"] == pytest.approx(5.0, abs=1e-9)
        assert found["plt_tsId"] % 40 == offset_step             # a PLT on a crossing
        assert found["value"] == pytest.approx(5.0, abs=0.2)
        assert found["plt_value"] == pytest.approx(5.0, abs=1e-6)
        assert found["plt_offset"] < 1e-6
        assert all(4.0 <= v <= 6.0 for _, v in found["plt_ranked"])


def test_meanloc_says_how_far_a_coarse_output_is_as_half_swings():
    import numpy as np
    from src.commands.data.stats_impl.command import _meanloc
    tsids = np.arange(1, 201)
    values = 5.0 + np.sin(2 * np.pi * tsids / 40.0)
    found = _meanloc(values + 0, tsids, tsids * 0.05, 40, "ascending")   # PLTs at mean
    assert found["plt_offset"] < 1e-6
    shifted = 5.0 + np.cos(2 * np.pi * tsids / 40.0)                     # PLTs on crests
    found = _meanloc(shifted, tsids, tsids * 0.05, 40, "ascending")
    assert found["plt_tsId"] is None or found["plt_offset"] > 0.9


def test_meanloc_of_a_flat_signal_finds_no_crossing():
    import numpy as np
    from src.commands.data.stats_impl.command import _meanloc
    tsids = np.arange(1, 11)
    assert _meanloc(np.full(10, 2.0), tsids, tsids * 0.1, 1, "ascending")["count"] == 0


def test_meanloc_table_and_csv(case, tmp_path, capsys):
    out = tmp_path / 'm.csv'
    execute_statistics(args(case=str(case), var=["aleDisp_x"], func=["meanloc"], freq=1,
                            output=str(out)))
    header = out.read_text().splitlines()[0].split(',')
    assert 'meanloc_mean' in header and 'meanloc_ascending_plt_tsId' in header
    assert not any(h.startswith('zeroloc') for h in header)
    assert len(out.read_text().splitlines()[1].split(',')) == len(header)
