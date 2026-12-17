"""`auto show` on freshly built dummy cases (tools/make_dummy.py), with the fake
SLURM and the folder cloud: each case gets what dummy/README.md says."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from src.commands.auto.show import gather, resolve_cases
from src.core.auto.conf import AutoConfError

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def dummy(tmp_path, monkeypatch):
    root = tmp_path / 'dummy'
    subprocess.run([sys.executable, str(REPO / 'tools' / 'make_dummy.py'), '--root', str(root)],
                   check=True, capture_output=True)
    monkeypatch.setenv('PATH', f"{root / 'bin'}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv('FAKE_SLURM_DIR', str(root / 'slurm'))
    return root


def plans(dummy, case='*', base=None):
    results, confs, problems = gather(resolve_cases(case, base or dummy / 'bare'), 'local')
    return {snap.name: plan for snap, plan in results}, problems


def needs(plan):
    return [i.text for i in plan.items if i.kind == 'needs']


def test_every_case_gets_what_the_readme_says(dummy):
    got, problems = plans(dummy)
    assert problems == []
    assert {n: p.post for n, p in got.items() if p.post} == {
        'case2': (450, 600, 'full'),      # running: up to the last settled step
        'case3': (550, 700, 'full'),      # queued restart from 700
        'case5': (350, 500, 'full'),      # ended, history still in RUN_1
        'case10': (5, 115, 'full'),       # running at outFreq 5
        'case11': (650, 700, 'full'),     # 450 lost; 650-700 still posted
        'case12': (565, 600, 'full'),     # wrote every 50, then every 5: only 565-600 left
    }
    assert {n for n, p in got.items() if p.needs_you} == {
        'case5', 'case6', 'case7', 'case8', 'case9', 'case11', 'case12'}
    assert {i.kind for i in got['case1'].items} == {'note'}            # nothing to do
    assert [i.text for i in got['case1'].items] == [
        'The newest run is archive/riser1.othd (steps 1–1000). Its output steps: '
        '50–1000 every 50 (20 steps).',
        'No post job needed: all 20 output steps have a PLT (20 on local). Matched by file name '
        'and size; the md5 is checked before anything is deleted.']
    assert [i.kind for i in got['case4'].items] == ['wait', 'note']   # and the restart to queue after the post job
    assert got['case6'].post is None and needs(got['case6'])[0].startswith('Post job')
    assert 'archive/ is pruned or missing' in needs(got['case8'])[0]
    assert needs(got['case11'])[0].startswith('Step 450 has no PLT and no .out anywhere')
    assert got['case9'].state == 'skipped'
    assert [i.text for i in got['case5'].items if i.kind == 'history'] == [
        'Move RUN_1/riser.othd and .oisd into archive/ as run 2, then clean and compile '
        '(organise history update clean compile)']


def test_a_job_named_for_case1_does_not_make_case1_busy(dummy):
    got, _ = plans(dummy)
    assert got['case1'].state == 'done'
    assert got['case10'].state == 'running'
    assert any('named maincase1; for this case it should be maincase10' in i.text for i in got['case10'].items)


def test_unreadable_queue_looks_at_no_case(dummy):
    subprocess.run([str(dummy / 'bin' / 'fake-slurm'), 'fail', 'on'], check=True,
                   env={**os.environ, 'FAKE_SLURM_DIR': str(dummy / 'slurm')})
    got, problems = plans(dummy)
    assert got == {} and 'the queue could not be read' in problems[0]


def test_show_changes_nothing(dummy):
    def tree():
        return sorted((str(p.relative_to(dummy)), p.stat().st_size, p.stat().st_mtime)
                      for p in dummy.rglob('*') if p.is_file())
    before = tree()
    plans(dummy)
    assert tree() == before


def test_a_completed_post_that_made_no_plt_needs_you(dummy):
    import json
    queue = json.loads((dummy / 'slurm' / 'queue.json').read_text())
    post4 = next(j for j in queue if j['name'] == 'postcase4')
    subprocess.run([str(dummy / 'bin' / 'fake-slurm'), 'finish', post4['jobid'], 'COMPLETED'],
                   check=True, env={**os.environ, 'FAKE_SLURM_DIR': str(dummy / 'slurm')})
    got, _ = plans(dummy)
    # it 'completed' after the .out of 650-800 were written but made no PLT
    # (it is fake): auto does not post them again blindly
    assert got['case4'].post is None
    assert needs(got['case4'])[0].startswith(f"Post job {post4['jobid']} ended COMPLETED after "
                                             f"the .out of steps 650–800 every 50 (4 steps) were written")


# --- which cases: the argument, `use case:`, or '*' -----------------------------

def test_no_case_is_an_error(dummy):
    with pytest.raises(AutoConfError, match='no case given'):
        resolve_cases(None, dummy / 'bare')


def test_one_case_from_anywhere_uses_its_folders_settings(dummy, tmp_path):
    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    got, problems = plans(dummy, str(dummy / 'bare' / 'case3'), base=elsewhere)
    assert list(got) == ['case3'] and got['case3'].post == (550, 700, 'full')
    got, _ = plans(dummy, 'case3')                        # relative to the folder
    assert list(got) == ['case3']


def test_each_case_uses_its_own_folders_auto_conf(dummy, tmp_path):
    import shutil
    from src.core import cases_file
    other = tmp_path / 'other'
    shutil.copytree(dummy / 'bare' / 'case5', other / 'case5')
    cases_file.write(cases_file.CasesFile(cases_file.path_for(other),
                                          remotes={'local': str(dummy / 'cloud' / 'bare')}))
    mixed = tmp_path / 'mixed'
    mixed.mkdir()
    cases_file.write(cases_file.CasesFile(cases_file.path_for(mixed), cases=[
        {'name': 'case2', 'path': str(dummy / 'bare' / 'case2')},
        {'name': 'case5', 'path': str(other / 'case5')}]))
    results, confs, _ = gather(resolve_cases('*', mixed), 'local')
    assert set(confs) == {dummy / 'bare', other}
    assert {s.name for s, _ in results} == {'case2', 'case5'}
    assert confs[other].keep_rst is None and confs[dummy / 'bare'].keep_rst == 200


def test_a_folder_without_auto_conf_is_an_error(dummy, tmp_path):
    import shutil
    lone = tmp_path / 'lone'
    shutil.copytree(dummy / 'bare' / 'case2', lone / 'case2')
    with pytest.raises(AutoConfError, match='no .cases.yml'):
        gather(resolve_cases(str(lone / 'case2'), tmp_path), 'local')


def test_the_only_listed_remote_is_used_when_none_is_named(dummy):
    case = resolve_cases('case2', dummy / 'bare')
    results, confs, _ = gather(case, None)             # the dummy lists one: local
    assert [c.remote for c in confs.values()] == ['local'] and results


def test_with_several_remotes_one_must_be_named_and_listed(dummy):
    from src.core import cases_file
    folder = dummy / 'bare'
    cf = cases_file.read(folder)
    cf.remotes['cloud2'] = '/elsewhere'
    cases_file.write(cf)
    case = resolve_cases('case2', folder)
    with pytest.raises(AutoConfError, match='more than one'):
        gather(case, None)
    with pytest.raises(AutoConfError, match="no folder for remote 'nowhere'"):
        gather(case, 'nowhere')


def test_the_case_context(dummy, monkeypatch, capsys):
    import io
    from rich.console import Console
    from shellkit import Runtime
    from src.cli.app import create_app
    import shellkit.runtime
    monkeypatch.setenv('HOME', str(dummy / 'home'))
    monkeypatch.chdir(dummy / 'bare')
    # the runtime makes itself the current one; put the old one back after,
    # or its `use case:*` and folder leak into later tests
    monkeypatch.setattr(shellkit.runtime, '_current', shellkit.runtime._current)
    rt = Runtime(create_app(), console=Console(file=io.StringIO(), width=200, color_system=None),
                 err_console=Console(file=io.StringIO(), width=200, color_system=None))
    assert rt.execute_line('auto show --remote local') == 2      # no case set
    assert 'no case given' in capsys.readouterr().out
    assert rt.execute_line('use case:case3') == 0
    assert rt.execute_line('auto show') == 0                     # the one remote listed
    from src.core import cases_file
    cf = cases_file.read(dummy / 'bare')
    cf.remotes['cloud2'] = '/elsewhere'
    cases_file.write(cf)
    assert rt.execute_line('auto show') == 2                     # two: none is chosen
    assert 'which remote' in capsys.readouterr().out
    assert rt.execute_line('auto show --remote local') == 0
    out = capsys.readouterr().out
    assert 'case3  queued' in out and 'case2' not in out and 'summary' not in out
    # a case reads as labelled sections
    for heading in ('State', 'History', 'PLT files', 'OUT files', 'RST files',
                    'Inputs and case files', 'Steps:', 'Remote:', 'Action:'):
        assert heading in out
    assert 'main 1300105 PENDING, restarts from 700' in out
    assert '1: run post full --case case3 --t1 550 --t2 700 --no-remote' in out
    assert rt.execute_line('use case:*') == 0
    assert rt.execute_line('auto show --remote local') == 1      # some cases need you
    out = capsys.readouterr().out
    assert '15 cases' in out and 'summary' in out
    assert 'PLT files' not in out                                # table only for several
    assert rt.execute_line('auto show --remote local --detail --only plt') == 1
    out = capsys.readouterr().out
    assert out.count('PLT files') == 14 and 'RST files' not in out   # case9 has none
    assert rt.execute_line('auto show --remote local --only nonsense') == 2


# --- the report, auto commands, auto status --------------------------------------------

def report_of(dummy, case):
    from src.core.auto.report import build
    results, confs, _ = gather(resolve_cases(case, dummy / 'bare'), 'local')
    snap, plan = results[0]
    return {sec.key: sec for sec in build(snap, plan, confs[snap.dir.parent])}


def test_report_sections_of_a_queued_case(dummy):
    sec = report_of(dummy, 'case3')
    assert list(sec) == ['state', 'history', 'plt', 'out', 'rst', 'inputs']
    state = dict(sec['state'].rows)
    assert state['Steps'] == '760 of 1000 (76%)'
    assert state['Job'] == 'main 1300105 PENDING, restarts from 700'
    assert state['Last jobs'].startswith('main 1300104 TIMEOUT, ended ')
    plt = dict(sec['plt'].rows)
    assert sec['plt'].subtitle == 'run RUN_1/riser.othd: output steps 550–700 every 50 (4 steps)'
    # everything the remote holds, then what the run needs that is not there
    assert plt['Remote'] == ('present 50–500 every 50 (10 steps) · missing 550–700 every 50 '
                             '(4 steps)')
    assert plt['Binary'] == 'present 750 · broken none'
    assert plt['Skipped'] == '750: the queued job restarts from 700 and computes it again'
    assert sec['plt'].actions == ['run post full --case case3 --t1 550 --t2 700 --no-remote']
    # uploads first (the grid set 400), then the deletion that follows
    assert sec['rst'].actions[0] == ('case upload rst --case case3 --t1 400 --t2 400 --freq 400 '
                                     '--missing --remote local')
    assert sec['rst'].actions[1] == ('case organise rst --case case3 --keep-freq 200 '
                                     '--keep-newest 2 --t1 550 --t2 550')
    assert dict(sec['rst'].rows)['Thin'] == 'step 550: not multiples of 200'
    assert dict(sec['history'].rows)['Run dir'].startswith('riser.othd steps 501–760')


def test_report_needs_and_flags_come_after_state(dummy):
    sec = report_of(dummy, 'case6')
    assert list(sec)[:3] == ['state', 'needs', 'flags']
    assert dict(sec['plt'].rows)['Binary'] == 'present 450, 500 · broken 550'
    # the check first, then the upload, then the delete that follows from it
    assert sec['plt'].actions == [
        'case check plt --case case6 --remote local',
        'case upload plt --case case6 --t1 450 --t2 500 --missing --remote local',
        'case organise plt binary --case case6 --t1 450 --t2 500 --remote local']


def test_auto_commands_is_plain_text_to_read_or_save(dummy, monkeypatch, capsys):
    from types import SimpleNamespace
    from src.commands.auto.show import execute_commands
    monkeypatch.chdir(dummy / 'bare')
    assert execute_commands(SimpleNamespace(case='*', remote='local')) == 0
    out = capsys.readouterr().out
    assert '\x1b[' not in out                                     # no colour codes
    assert 'run post full --case case2 --t1 450 --t2 600 --no-remote    # 2, PLT files' in out
    assert '#   waiting: post job' in out                         # case4
    assert '#   needs you: Main job' in out                       # case7
    assert 'auto apply:' not in out and 'not built yet' not in out
    assert 'binary --case case6 --t1 450 --t2 500 --remote local    #' in out     # a command now
    assert '#   by hand: auto apply does not delete unless asked' in out


def test_auto_status_one_line_per_case(dummy, monkeypatch, capsys):
    from types import SimpleNamespace
    from src.commands.auto.show import execute_status
    monkeypatch.chdir(dummy / 'bare')
    assert execute_status(SimpleNamespace(case='*', remote='local')) == 1   # some need you
    out = ' '.join(capsys.readouterr().out.split())
    assert 'case4 post running 800/1000 post 1300107 running waits for post job 1300107' in out
    assert 'case3 queued 760/1000 main 1300105 pending' in out         # the job's id is there
    assert 'case1 done 1000/1000 - nothing' in out
    assert '15 case(s) · 12 with something to do · 7 need(s) you' in out   # the footer, as in auto show


def test_a_change_of_output_frequency_is_not_a_hole(dummy):
    """case12 wrote every 50 steps up to 500 and every 5 after (outFreq says 5 now)."""
    sec = report_of(dummy, 'case12')
    plt = dict(sec['plt'].rows)
    assert sec['plt'].subtitle == ('run archive/riser1.othd: output steps 50–500 every 50 '
                                   '(10 steps), 505–600 every 5 (20 steps)')
    assert plt['Remote'] == ('present 50–500 every 50 (10 steps), 505–560 every 5 (12 steps) · '
                             'missing 565–600 every 5 (8 steps)')
    assert 'Lost' not in plt
    assert sec['plt'].actions == ['run post full --case case12 --t1 565 --t2 600 --no-remote']


def test_every_action_is_a_command_and_the_rest_is_in_rows(dummy):
    from src.commands.auto.show import resolve_cases as _all
    from src.core.auto.report import build
    results, confs, _ = gather(_all('*', dummy / 'bare'), 'local')
    starts = ('case ', 'run ')
    for snap, plan in results:
        for sec in build(snap, plan, confs[snap.dir.parent]):
            for action in sec.actions:
                assert action.startswith(starts), (snap.name, action)
                assert 'not built' not in action and 'auto apply' not in action
    sec = report_of(dummy, 'case6')
    plt = dict(sec['plt'].rows)
    assert plt['Delete'].startswith('binary 450, 500: each only once the next file stands in')
    assert plt['By hand'].startswith('auto apply does not delete unless asked')
    # the copy of a live history file is a command too
    hist = report_of(dummy, 'case2')['history']
    assert 'case upload history --case case2 --live --remote local' in hist.actions
    assert dict(hist.rows)['Live copy'].startswith('a copy of the live riser.othd/.oisd')
    # what a section waits for is a row, not an action
    waiting = dict(report_of(dummy, 'case4')['plt'].rows)['Waiting']
    assert waiting.startswith('post job') and 'until it ends' in waiting
def test_a_case_that_needs_you_has_no_deletion_candidates(dummy):
    sec = report_of(dummy, 'case6')                  # a cut-short binary PLT and a bad post job
    assert 'auto apply all --delete deletes nothing' in dict(sec['plt'].rows)['Deleting']
    results, _, _ = gather(resolve_cases('case6', dummy / 'bare'), 'local')
    ctx = results[0][1].ctx
    assert ctx['delete_hold'] and not ctx['delete_allowed']


def test_a_single_step_reads_as_a_step(dummy):
    from src.core.auto.decide import steps_phrase
    assert steps_phrase([5740]) == 'Step 5740'
    sec = report_of(dummy, 'case3')
    # 650 is one of the two newest sets of the run (700 is the restart point); 750 is the earlier run's
    assert dict(sec['rst'].rows)['Thin'].startswith('step 550')


def test_the_sets_a_queued_restart_will_recompute_are_not_the_newest(dummy):
    rows = dict(report_of(dummy, 'case3')['rst'].rows)
    assert rows['Complete'].startswith('newest ') and int(rows['Complete'].split()[1]) <= 700
    assert rows['Old run'].startswith('750: above the queued restart point 700')
    assert dict(report_of(dummy, 'case5')['rst'].rows)['Complete'] == 'newest 500'


def test_the_footer_does_not_claim_apply_is_missing(dummy, monkeypatch, capsys):
    from types import SimpleNamespace
    from src.commands.auto.show import execute_show
    monkeypatch.chdir(dummy / 'bare')
    execute_show(SimpleNamespace(case='case3', remote='local', detail=False, only=None))
    out = ' '.join(capsys.readouterr().out.split())
    assert 'not built yet).' not in out
    assert '`auto apply all --dry-run` lists what it would do: history, uploads, post jobs; `--delete` adds the deletions.' in out


def test_the_rst_section_says_what_the_remote_holds_and_what_is_due(dummy):
    done = dict(report_of(dummy, 'case1')['rst'].rows)
    assert done['Remote'] == '5 sets: 200–1000 every 200 (5 steps)'
    # case1 is finished: grid sets every 400 and the final set 1000, all on the remote
    assert done['Upload'] == 'every 400 + the final set 1000: due none, up to date'
    sec = report_of(dummy, 'case12')['rst']
    assert sec.subtitle == 'keep_rst 200 · keep_newest_rst 2 · upload_rst 400'
    assert dict(sec.rows)['Remote'] == 'none'
    assert dict(sec.rows)['Upload'] == 'every 400: due 400 (not there)'
    assert sec.actions == ['case upload rst --case case12 --t1 400 --t2 400 --freq 400 --missing '
                           '--remote local']


def plan_and_report(dummy, case):
    from src.core.auto.report import build
    results, confs, _ = gather(resolve_cases(case, dummy / 'bare'), 'local')
    snap, plan = results[0]
    return plan, {s.key: s for s in build(snap, plan, confs[snap.dir.parent])}


def put_remote(dummy, case, rel, text='x'):
    path = dummy / 'cloud' / 'bare' / case / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_a_set_whose_remote_copy_differs_says_it_replaces_it(dummy):
    """The remote holds set 400 of case3, but at another size: an older run's copy."""
    for k in range(4):
        put_remote(dummy, 'case3', f'RUN_1/riser.400_{k}.rst', 'an older run wrote more' * 5)
    plan, sec = plan_and_report(dummy, 'case3')
    rows = dict(sec['rst'].rows)
    assert rows['Remote'] == '1 sets: 400'
    assert rows['Upload'] == 'every 400: due 400 (replaces 4 of 4 files that differ in size)'
    assert any(i.text.startswith('Restart set 400: 4 of 4 files on local differ in size from here, '
                                 'so they were probably written by an earlier run')
               for i in plan.items if i.kind == 'flag')
    assert plan.ctx['rst_why'] == {400: (0, 4, 4)}


def test_a_restore_message_checks_whether_the_remote_has_the_archive(dummy):
    plan, _ = plan_and_report(dummy, 'case8')
    need = [i.text for i in plan.items if i.kind == 'needs'][0]
    assert 'local has no archive/ copy either, so it cannot be restored from there' in need
    for ext in ('othd', 'oisd'):                       # put the archive on the remote
        put_remote(dummy, 'case8', f'{ext}_files/archive/riser1.{ext}')
    plan, _ = plan_and_report(dummy, 'case8')
    need = [i.text for i in plan.items if i.kind == 'needs'][0]
    assert 'local has it: restore with `case download history --case case8 --archive --remote local`' in need


def test_history_parts_only_on_the_remote_are_flagged(dummy):
    """BR0SG0U6P0: the remote holds archive runs 1-8; here archive/ is empty, cleaned/ has run 1."""
    for n in range(1, 9):
        for ext in ('othd', 'oisd'):
            put_remote(dummy, 'case8', f'{ext}_files/archive/riser{n}.{ext}')
    plan, sec = plan_and_report(dummy, 'case8')
    assert dict(sec['history'].rows)['Only there'] == 'archive runs 1–8 (on local, not here)'
    assert sec['history'].actions == ['case download history --case case8 --archive --remote local']
    flags = [i.text for i in plan.items if i.kind == 'flag']
    assert ('local holds archive runs 1–8 that this case does not have (archive/ here: empty), so '
            'they exist only on local. Bring them back with `case download history --case case8 '
            '--archive --remote local`.') in flags
    assert plan.ctx['hist_only_remote'][('othd', 'archive')] == list(range(1, 9))


def test_nothing_only_there_means_no_row_and_no_flag(dummy):
    plan, sec = plan_and_report(dummy, 'case1')
    assert 'Only there' not in dict(sec['history'].rows) and 'Only there' not in dict(sec['rst'].rows)
    assert not [i for i in plan.items if i.kind == 'flag' and 'holds archive run' in i.text]


def test_restart_sets_only_on_the_remote_are_listed(dummy):
    for k in range(4):
        put_remote(dummy, 'case1', f'RUN_1/riser.100_{k}.rst')
    _, sec = plan_and_report(dummy, 'case1')
    assert dict(sec['rst'].rows)['Only there'] == '100 (on local, not here)'


def test_run_numbers_read_as_ranges():
    from src.core.auto.decide import runs_text
    assert runs_text([1, 2, 3, 4, 5, 6, 7, 8]) == '1–8'
    assert runs_text([8, 1, 3, 4, 7]) == '1, 3–4, 7–8'
    assert runs_text([2]) == '2' and runs_text([]) == ''


def test_the_dry_run_says_what_the_files_are(dummy):
    import re
    from src.commands.auto.apply import _intended
    results, _, _ = gather(resolve_cases('case3', dummy / 'bare'), 'local')
    items = _intended(results[0][1], {'upload'})
    assert items[0][1].startswith('14 files, ')
    # sizes left out: the job scripts are among the files, and they grow
    assert [re.sub(r'[\d.]+ KB$', 'KB', t) for k, t in items if k == 'detail'] == [
        'inputs and case files: 10 files, KB', 'restart sets 400: 4 files, 112 B']
    plan = results[0][1]
    plan.ctx['rst_why'] = {400: (0, 4, 4)}                  # a set that replaces remote files
    detail = [t for k, t in _intended(plan, {'upload'}) if k == 'detail']
    assert 'set 400 replaces files on the remote that differ in size' in detail[1]


def test_the_rst_section_says_which_sets_are_always_kept(dummy):
    rows = dict(report_of(dummy, 'case12')['rst'].rows)
    assert rows['Also kept'] == '600, 400 (the newest 2, whatever the grid)'


def test_no_report_line_says_deleting_is_not_built(dummy):
    for case in ('case3', 'case5', 'case10'):
        for sec in report_of(dummy, case).values():
            assert not any('not built' in a for a in sec.actions)
    thin = [a for a in report_of(dummy, 'case5')['rst'].actions if a.startswith('case organise rst')]
    assert thin
    assert 'auto apply all --delete' in dict(report_of(dummy, 'case5')['rst'].rows)['By hand']


# --- `auto status` offers rows (shellkit 0.1.8) -------------------------------------------

@pytest.fixture
def offered(monkeypatch):
    from types import SimpleNamespace
    rows = []
    monkeypatch.setattr('shellkit.current_runtime',
                        lambda: SimpleNamespace(emit=lambda r: rows.extend(r)))
    return rows


def _offered_cases(dummy, monkeypatch, offered, only=None):
    from types import SimpleNamespace
    from src.commands.auto.show import execute_status
    monkeypatch.chdir(dummy / 'bare')
    offered.clear()
    execute_status(SimpleNamespace(case='*', remote='local', only=only))
    assert all(set(r) == {'case'} for r in offered)         # one key: which case
    return sorted(Path(r['case']).name for r in offered)


def test_status_offers_every_case_by_default(dummy, monkeypatch, offered):
    assert len(_offered_cases(dummy, monkeypatch, offered)) == 15
    assert _offered_cases(dummy, monkeypatch, offered, 'all') == \
        _offered_cases(dummy, monkeypatch, offered)


def test_status_only_needs_gives_the_cases_that_need_you(dummy, monkeypatch, offered):
    assert _offered_cases(dummy, monkeypatch, offered, 'needs') == sorted(
        ['case5', 'case6', 'case7', 'case8', 'case9', 'case11', 'case12'] +
        [n for n, p in plans(dummy)[0].items() if p.needs_you and n not in
         ('case5', 'case6', 'case7', 'case8', 'case9', 'case11', 'case12')])


def test_status_only_running_and_todo(dummy, monkeypatch, offered):
    running = _offered_cases(dummy, monkeypatch, offered, 'running')
    got, _ = plans(dummy)
    assert running == sorted(n for n, p in got.items()
                             if p.ctx.get('main_now') or p.ctx.get('post_now'))
    assert 'case4' in running and 'case1' not in running      # case4: a post job runs
    todo = _offered_cases(dummy, monkeypatch, offered, 'todo')
    assert 'case1' not in todo and 0 < len(todo) <= 12        # "12 with something to do"


def test_status_with_a_bad_only_says_so_and_offers_nothing(dummy, monkeypatch, offered, capsys):
    from types import SimpleNamespace
    from src.commands.auto.show import execute_status
    monkeypatch.chdir(dummy / 'bare')
    assert execute_status(SimpleNamespace(case='*', remote='local', only='bogus')) == 2
    assert 'one of all, needs, todo, running' in capsys.readouterr().out and offered == []


def test_status_without_a_shell_or_an_older_one_still_prints_the_table(dummy, monkeypatch, capsys):
    from types import SimpleNamespace
    from src.commands.auto.show import execute_status
    monkeypatch.chdir(dummy / 'bare')
    monkeypatch.setattr('shellkit.current_runtime', lambda: None)
    execute_status(SimpleNamespace(case='*', remote='local'))
    monkeypatch.setattr('shellkit.current_runtime', lambda: SimpleNamespace())    # no emit
    execute_status(SimpleNamespace(case='*', remote='local'))
    assert capsys.readouterr().out.count('15 case(s)') == 2


def test_status_piped_into_case_show_runs_once_per_picked_case(dummy, monkeypatch, tmp_path, capsys):
    import io
    from rich.console import Console
    from shellkit import Runtime
    from src.cli.app import create_app
    monkeypatch.chdir(dummy / 'bare')
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    out = io.StringIO()
    rt = Runtime(create_app(), console=Console(file=out, width=200, color_system=None),
                 err_console=Console(file=out, width=200, color_system=None))
    rt.execute_line('auto status --case * --remote local --only running | case show')
    text = out.getvalue()
    running = [n for n, p in plans(dummy)[0].items()
               if p.ctx.get('main_now') or p.ctx.get('post_now')]
    heads = [l for l in text.splitlines() if l.startswith('── ')]
    assert len(heads) == len(running) >= 2
    assert all('case:' in h for h in heads) and any('case4' in h for h in heads)


def test_status_piped_into_apply_runs_apply_once_per_picked_case(dummy, monkeypatch, tmp_path,
                                                                 capsys):
    import io
    from rich.console import Console
    from shellkit import Runtime
    from src.cli.app import create_app
    monkeypatch.chdir(dummy / 'bare')
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    out = io.StringIO()
    rt = Runtime(create_app(), console=Console(file=out, width=200, color_system=None),
                 err_console=Console(file=out, width=200, color_system=None))
    rt.execute_line('auto status --case * --remote local --only running | '
                    'auto apply plt --remote local --dry-run')
    text = out.getvalue() + capsys.readouterr().out
    heads = [l for l in text.splitlines() if l.startswith('── ')]
    assert [h.split('case:')[1] for h in heads][:1] == ['case2'] and len(heads) >= 2
    # apply's own dry run for the cases that have something for plt (case4 only waits)
    assert text.count('--dry-run: nothing was done.') >= 2
    assert 'run post full --t1 5 --t2 115 --freq 5' in text.split('── 4/4  case:case10')[1]


def test_an_input_edited_without_changing_its_size_is_sent_again(dummy):
    """Size alone would call it present: the md5 says the remote holds the old one."""
    case = dummy / 'bare' / 'case1'
    config = case / 'simflow.config'
    remote = dummy / 'cloud' / 'bare' / 'case1'
    remote.mkdir(parents=True, exist_ok=True)
    (remote / 'simflow.config').write_bytes(config.read_bytes())

    got, _ = plans(dummy, 'case1')
    assert 'simflow.config' not in got['case1'].uploads

    old = config.read_bytes()
    new = old[:-1] + (b' ' if old[-1:] != b' ' else b'\n')
    config.write_bytes(new)
    got, _ = plans(dummy, 'case1')
    assert 'simflow.config' in got['case1'].uploads
