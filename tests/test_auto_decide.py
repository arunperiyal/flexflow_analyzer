"""src/core/auto/decide.py: the plan for one case, from a made-up snapshot."""

from pathlib import Path

import pytest

from src.core.auto.conf import AutoConf
from src.core.auto.decide import decide
from src.core.auto.observe import CaseSnapshot, History
from src.core.plt_valid import PltCheck
from src.core.slurm import Job

CONF = AutoConf(source=Path('.auto.conf'), remote='local', path='/cloud', keep_rst=200)


def job(name, state, workdir='/c/case', jobid='1'):
    return Job(jobid, name, state, 'medium', workdir)


def snap(**kw):
    """case 'case': outFreq 50, nsg 4, 1000 steps, archive part 1 over 1..600,
    .out 450..600 settled, nothing on the cloud."""
    base = dict(name='case', dir=Path('/c/case'), problem='riser', nsg=4, out_freq=50,
                max_steps=1000, run_rel='RUN_1',
                history={'othd': History(archive={1: Path('a/riser1.othd')},
                                         cleaned={1: Path('c/riser1.othd')}),
                         'oisd': History(archive={1: Path('a/riser1.oisd')},
                                         cleaned={1: Path('c/riser1.oisd')})},
                archive_range=(1, 600), settled=[450, 500, 550, 600],
                out={t: [] for t in (450, 500, 550, 600)}, cloud={})
    base.update(kw)
    return CaseSnapshot(**base)


def cloud_with(*steps):
    return {f"binary/riser.{t}.plt": 424 for t in steps}


def kinds(plan, kind):
    return [i.text for i in plan.items if i.kind == kind]


def test_none_on_cloud_posts_the_whole_run():
    plan = decide(snap(cloud=cloud_with()), CONF, True, True)
    # nothing posted for 50-400 (no .out, no PLT anywhere): flagged; 450-600 can still be posted
    assert plan.post == (450, 600, 'full')
    assert kinds(plan, 'needs')[0].startswith(
        'Steps 50–400 every 50 (8 steps) have no PLT and no .out anywhere (local or here)')


def test_unbroken_prefix_posts_the_rest():
    plan = decide(snap(cloud=cloud_with(*range(50, 401, 50))), CONF, True, True)
    assert plan.post == (450, 600, 'full')
    assert not plan.needs_you


def recorded(*steps, how='md5'):
    return {f"binary/riser.{t}.plt": dict(verified=how, md5='x', size=424, mtime=1.0)
            for t in steps}


def test_all_on_cloud_posts_nothing():
    plan = decide(snap(cloud=cloud_with(*range(50, 601, 50)), ledger=recorded(*range(450, 601, 50))),
                  CONF, True, True)
    assert plan.post is None and not plan.needs_you


def test_all_on_cloud_with_no_record_says_how_to_adopt():
    """.out left, their PLTs only on the remote and never checked: nothing is planned for the
    .out, and the user is told the command that makes the copies count."""
    plan = decide(snap(cloud=cloud_with(*range(50, 601, 50))), CONF, True, True)
    assert plan.post is None and plan.needs_you
    assert plan.ctx['del_out'] == []
    text = kinds(plan, 'needs')[0]
    assert '--adopt --t1 450 --t2 600 --freq 50' in text and 'nothing records' in text
    adopted = decide(snap(cloud=cloud_with(*range(50, 601, 50)),
                          ledger=recorded(*range(450, 601, 50), how='adopted')), CONF, True, True)
    assert not adopted.needs_you


def test_whole_local_plt_counts_as_converted():
    binary = {t: PltCheck(Path(f'b/{t}'), True, '', 424, 424) for t in (450, 500)}
    plan = decide(snap(cloud=cloud_with(*range(50, 401, 50)), binary=binary), CONF, True, True)
    assert plan.post == (550, 600, 'full')
    assert 'binary/riser.450.plt' in plan.uploads


def test_holes_need_you():
    plan = decide(snap(cloud=cloud_with(*range(50, 401, 50), 500)), CONF, True, True)
    assert plan.post is None
    assert kinds(plan, 'needs')[0] == ('Holes on the remote: steps 450, 550, 600 have no PLT, '
                                       'while later steps have one. Find out why before posting.')


def test_running_stops_at_the_last_settled_step():
    s = snap(live=(401, 652), settled=[450, 500, 550], jobs=[job('maincase', 'RUNNING')],
             cloud=cloud_with(*range(50, 401, 50)))
    plan = decide(s, CONF, True, True)
    assert plan.post == (450, 550, 'full') and plan.state == 'running'
    assert not kinds(plan, 'history')                     # history stays in RUN_1


def test_queued_restart_cuts_the_window():
    s = snap(live=(501, 760), restart_tsid=700, archive_range=(1, 520),
             settled=list(range(550, 751, 50)), out={t: [] for t in range(550, 751, 50)},
             jobs=[job('maincase', 'PENDING')], cloud=cloud_with(*range(50, 501, 50)),
             binary={750: PltCheck(Path('b/750'), True, '', 424, 424)})
    plan = decide(s, CONF, True, True)
    assert plan.post == (550, 700, 'full') and plan.state == 'queued'
    assert 'binary/riser.750.plt' not in plan.uploads     # provisional
    assert 'Step 750 is left alone: the queued job restarts from 700 and computes it again.' in kinds(plan, 'note')


def test_ended_run_still_in_run_dir_is_organised_and_posted():
    s = snap(live=(601, 820), archive_range=(1, 600), settled=list(range(650, 801, 50)),
             out={t: [] for t in range(650, 801, 50)}, cloud=cloud_with(*range(50, 601, 50)),
             ended=[job('maincase', 'TIMEOUT')])
    plan = decide(s, CONF, True, True)
    assert kinds(plan, 'history')[0].startswith('Move RUN_1/riser.othd and .oisd into archive/ as run 2')
    assert plan.post == (650, 800, 'full')


def test_active_post_job_waits():
    plan = decide(snap(jobs=[job('postcase', 'RUNNING')]), CONF, True, True)
    assert plan.post is None and kinds(plan, 'wait') and not plan.uploads


def test_post_that_ended_badly_needs_you():
    s = snap(cloud=cloud_with(*range(50, 401, 50)), ended=[job('postcase', 'TIMEOUT', jobid='9')],
             binary={550: PltCheck(Path('b/550'), False, 'cut short', 200)})
    plan = decide(s, CONF, True, True)
    assert plan.post is None
    assert kinds(plan, 'needs')[0].startswith('Post job 9 ended TIMEOUT: steps')


def test_archive_pruned_breaks_the_rule():
    s = snap(history={'othd': History(cleaned={1: Path('c/riser1.othd')}),
                      'oisd': History(cleaned={1: Path('c/riser1.oisd')})}, archive_range=None)
    plan = decide(s, CONF, True, True)
    assert plan.post is None and 'archive/ is pruned or missing' in kinds(plan, 'needs')[0]


def test_convert_when_every_step_has_ascii():
    s = snap(cloud=cloud_with(*range(50, 401, 50)), settled=[], ascii={450, 500, 550, 600})
    assert decide(s, CONF, True, True).post == (450, 600, 'convert')


def test_no_cloud_or_no_sacct_decides_no_post():
    assert decide(snap(cloud=None), CONF, False, True).post is None
    plan = decide(snap(cloud=cloud_with(*range(50, 401, 50))), CONF, True, False)
    assert plan.post is None and any('sacct' in n for n in kinds(plan, 'note'))


def test_job_and_script_named_for_another_case_are_flagged():
    s = snap(jobs=[job('maincase1', 'RUNNING')], live=(401, 652), settled=[],
             script_names={'postFlex.sh': 'postcase6'})
    flags = kinds(decide(s, CONF, True, True), 'flag')
    assert any('is named maincase1; for this case it should be maincase.' in f for f in flags)
    assert any('postFlex.sh names its jobs postcase6' in f for f in flags)


def test_failed_main_and_skipped_config_need_you():
    assert decide(snap(error='simflow.config has no `problem`'), CONF, True, True).state == 'skipped'
    s = snap(history={'othd': History(), 'oisd': History()}, archive_range=None,
             ended=[job('maincase', 'FAILED', jobid='5')])
    assert kinds(decide(s, CONF, True, True), 'needs') == [
        'Main job 5 FAILED. Find the cause first (run list log, case check run).']


def test_rst_thinning_keeps_restart_point_and_newest():
    s = snap(cloud=cloud_with(*range(50, 601, 50)), restart_tsid=350,
             rst={t: 4 for t in (200, 250, 300, 350, 400, 450)})
    deletes = kinds(decide(s, CONF, True, True), 'delete')
    assert deletes[-1].startswith('Steps 250, 300: not a multiple of 200.')


def test_stopped_short_is_asked():
    s = snap(cloud=cloud_with(*range(50, 601, 50)), ended=[job('maincase', 'TIMEOUT')])
    assert kinds(decide(s, CONF, True, True), 'needs')[-1].startswith('Stopped at step 600 of 1000 with nothing queued')


def test_completed_post_that_left_steps_unconverted_needs_you():
    done = Job('7', 'postcase', 'COMPLETED', '', '/c/case', '2026-11-08T10:00:00')
    s = snap(cloud=cloud_with(*range(50, 401, 50)), ended=[done],
             out_time={t: 1_000.0 for t in (450, 500, 550, 600)})
    plan = decide(s, CONF, True, True)
    assert plan.post is None and kinds(plan, 'needs')[0].startswith('Post job 7 ended COMPLETED')
    # .out written after that post job: posting them is right
    s.out_time = {t: 4e9 for t in (450, 500, 550, 600)}
    assert decide(s, CONF, True, True).post == (450, 600, 'full')


def test_completed_post_is_only_held_to_the_steps_it_was_given():
    done = Job('7', 'postcase', 'COMPLETED', '', '/c/case', '2026-11-08T10:00:00')
    s = snap(cloud=cloud_with(*range(50, 451, 50)), ended=[done],
             out_time={t: 1_000.0 for t in (450, 500, 550, 600)},
             post_windows={'7': (400, 450)})
    # it was given 400..450 only (and made them); 500-600 are new work
    assert decide(s, CONF, True, True).post == (500, 600, 'full')


def test_steps_read_as_a_phrase():
    from src.core.auto.decide import steps_phrase, steps_text
    assert steps_phrase([750], 50) == 'Step 750'
    assert steps_phrase([450, 500, 550, 700], 50) == 'Steps 450–550 every 50 (3 steps), 700'
    assert steps_text([5, 10, 15], 5) == '5–15 every 5 (3 steps)'
    assert steps_text([450, 500]) == '450, 500'


def test_post_says_which_run_and_where_the_plts_are():
    binary = {t: PltCheck(Path(f'b/{t}'), True, '', 424, 424) for t in (550, 600)}
    plan = decide(snap(cloud=cloud_with(*range(50, 501, 50)), binary=binary), CONF, True, True)
    notes = kinds(plan, 'note')
    assert notes[0] == ('The newest run is archive/riser1.othd (steps 1–600). Its output steps: '
                        '50–600 every 50 (12 steps).')
    assert notes[1].startswith('No post job needed: all 12 output steps have a PLT '
                               '(10 on local, 2 only in binary/ (not uploaded yet)).')
    s = snap(cloud=cloud_with(*range(50, 401, 50)))
    assert kinds(decide(s, CONF, True, True), 'post') == [
        'Submit `run post full --t1 450 --t2 600`: 4 output steps with no PLT yet; '
        'the 8 before 450 have one (8 on local)']


# --- a run that changed its output frequency --------------------------------------

def mixed_remote():
    """Every 50 steps up to 500, then every 5 up to 4000, all on the remote."""
    return cloud_with(*range(50, 501, 50), *range(505, 4001, 5))


def test_a_change_of_frequency_is_neither_a_hole_nor_missing():
    s = snap(out_freq=5, max_steps=5000, archive_range=(1, 4000), cloud=mixed_remote(),
             settled=[], out={})
    plan = decide(s, CONF, True, True)
    assert not plan.needs_you and plan.post is None
    assert plan.ctx['lost'] == [] and plan.ctx['missing'] == []
    assert kinds(plan, 'note')[0] == ('The newest run is archive/riser1.othd (steps 1–4000). Its '
                                      'output steps: 50–500 every 50 (10 steps), 505–4000 every 5 '
                                      '(700 steps).')


def test_the_new_steps_are_posted_at_their_own_frequency():
    steps = list(range(4005, 4101, 5))
    s = snap(out_freq=5, max_steps=5000, archive_range=(1, 4100), cloud=mixed_remote(),
             settled=steps, out={t: [] for t in steps})
    plan = decide(s, CONF, True, True)
    assert plan.post_jobs == [(4005, 4100, 5, 'full')] and not plan.needs_you
    assert kinds(plan, 'post')[-1] == ('Submit `run post full --t1 4005 --t2 4100`: 20 output '
                                       'steps with no PLT yet; the 710 before 4005 have one '
                                       '(710 on local)')


def test_two_schedules_need_two_post_jobs_each_with_its_freq():
    steps = list(range(50, 501, 50)) + list(range(505, 526, 5))
    s = snap(out_freq=5, archive_range=(1, 525), cloud={}, settled=steps,
             out={t: [] for t in steps})
    plan = decide(s, CONF, True, True)
    assert plan.post_jobs == [(50, 500, 50, 'full'), (505, 525, 5, 'full')]
    assert plan.post == (50, 525, 'full') and not plan.needs_you
    posts = kinds(plan, 'post')
    assert posts[0].startswith('Submit `run post full --t1 50 --t2 500 --freq 50`: 10 output steps')
    assert posts[1].startswith('Submit `run post full --t1 505 --t2 525 --freq 5`: 5 output steps')
    assert any('takes 2 post jobs' in n for n in kinds(plan, 'note'))


def test_a_step_missing_inside_a_stretch_is_flagged_but_the_rest_is_posted():
    have = [t for t in range(50, 401, 50) if t != 300]
    s = snap(cloud=cloud_with(*have))
    plan = decide(s, CONF, True, True)
    assert plan.ctx['lost'] == [300] and plan.post == (450, 600, 'full')
    assert kinds(plan, 'needs')[0].startswith('Step 300 has no PLT and no .out anywhere')


def test_steps_off_the_grid_of_their_spacing_cannot_be_posted():
    steps = [55, 105, 155, 205]                    # every 50, but not on a multiple of 50
    s = snap(archive_range=(1, 205), cloud={}, settled=steps, out={t: [] for t in steps})
    plan = decide(s, CONF, True, True)
    assert plan.post_jobs == [] and plan.post is None
    assert 'not on a multiple of the spacing around them' in kinds(plan, 'needs')[-1]


def test_a_run_that_stops_short_of_its_last_step_is_flagged_at_the_tail():
    s = snap(out_freq=5, max_steps=5000, archive_range=(1, 5000), cloud=mixed_remote(),
             settled=[], out={})                        # the run reached 5000, PLTs stop at 4000
    plan = decide(s, CONF, True, True)
    assert plan.ctx['lost'] == list(range(4005, 5001, 5))
    assert kinds(plan, 'needs')[0].startswith('Steps 4005–5000 every 5 (200 steps) have no PLT')


# --- restart sets: keep_rst here, upload_rst on the remote ------------------------------

CONF_RST = AutoConf(source=Path('.auto.conf'), remote='local', path='/cloud', keep_rst=500,
                    upload_rst=1000)


def rst_files(*steps, parts=4):
    return {t: {f"RUN_1/riser.{t}_{k}.rst": 10 for k in range(parts)} for t in steps}


def on_remote(*steps, parts=4):
    return {f"RUN_1/riser.{t}_{k}.rst": 10 for t in steps for k in range(parts)}


def rst_snap(local, remote=(), **kw):
    base = dict(max_steps=7000, archive_range=(1, 5759), settled=[], out={}, nsg=4,
                rst={t: 4 for t in local}, rst_files=rst_files(*local),
                cloud=on_remote(*remote))
    base.update(kw)
    return snap(**base)


def test_sets_on_the_upload_grid_are_due_not_the_newest():
    s = rst_snap([500, 1000, 1500, 2000, 4000, 5000, 5740],
                 remote=[500, 4000, 5000], restart_tsid=5740, jobs=[job('maincase', 'PENDING')])
    plan = decide(s, CONF_RST, True, True)
    assert plan.ctx['rst_due'] == [1000, 2000, 4000, 5000]
    assert sorted(plan.ctx['rst_todo']) == [1000, 2000]          # 4000 and 5000 are there
    assert kinds(plan, 'upload')[-1] == 'Restart sets, steps 1000, 2000: 8 files, 80 B'
    assert 'RUN_1/riser.5740_0.rst' not in plan.uploads          # the newest is not sent
    assert plan.ctx['rst_remote'] == {500: 4, 4000: 4, 5000: 4}


def test_a_finished_runs_final_set_is_sent_when_it_is_off_the_grid():
    s = rst_snap([1000, 7000, 7350], remote=[1000, 7000], archive_range=(1, 7350), max_steps=7350)
    plan = decide(s, CONF_RST, True, True)
    assert plan.state == 'done' and plan.ctx['rst_final'] == 7350
    assert sorted(plan.ctx['rst_todo']) == [7350]
    assert 'final set of the finished run' in kinds(plan, 'upload')[-1]
    # still running or stopped short: no final set, grid only
    running = rst_snap([1000, 2000], remote=[1000], archive_range=(1, 2100))
    assert decide(running, CONF_RST, True, True).ctx['rst_final'] is None


def test_without_upload_rst_no_restart_set_is_uploaded():
    conf = AutoConf(source=Path('.auto.conf'), remote='local', path='/cloud', keep_rst=500)
    plan = decide(rst_snap([1000, 5000], remote=[]), conf, True, True)
    assert not any(k.endswith('.rst') for k in plan.uploads)
    assert 'Restart sets are not uploaded: auto.upload_rst is not set' in kinds(plan, 'note')[-1]


def test_a_grid_set_a_queued_restart_will_compute_again_waits():
    s = rst_snap([1000, 4000, 5000], remote=[1000], restart_tsid=4500,
                 jobs=[job('maincase', 'PENDING')])
    plan = decide(s, CONF_RST, True, True)
    assert plan.ctx['rst_due'] == [1000, 4000] and sorted(plan.ctx['rst_todo']) == [4000]


def test_a_partial_set_on_the_remote_is_sent_again():
    s = rst_snap([1000], remote=[], cloud={**on_remote(1000, parts=2)})
    plan = decide(s, CONF_RST, True, True)
    assert sorted(plan.uploads) == ['RUN_1/riser.1000_2.rst', 'RUN_1/riser.1000_3.rst']
    assert plan.ctx['rst_remote'] == {1000: 2}


def test_a_grid_set_that_exists_nowhere_is_flagged():
    s = rst_snap([500, 1000, 2000, 4000], remote=[3500, 5000])
    # 3000 would be in line (every 500 here, and on the grid) but is neither here nor there
    s.rst = {t: 4 for t in (500, 1000, 1500, 2000, 2500, 3500, 4000, 4500)}
    s.rst_files = rst_files(*s.rst)
    s.cloud = on_remote(3500, 5000)
    plan = decide(s, CONF_RST, True, True)
    assert plan.ctx['rst_lost'] == [3000]
    assert ('Restart step 3000 is on the upload grid (every 1000) but exists neither here nor '
            'on local.') in kinds(plan, 'flag')


# --- thinning keeps the newest N complete sets ----------------------------------------

def thin_of(local, **kw):
    # no history window: nothing for the post decision to flag (a case that needs you
    # is held back from every deletion)
    conf = AutoConf(source=Path('.auto.conf'), remote='local', path='/cloud', keep_rst=500, **kw)
    s = rst_snap(local, remote=[], max_steps=7000, archive_range=None)
    s.out_freq = 50
    return decide(s, conf, True, True)


def test_a_stop_at_5020_keeps_5000_and_4950_with_the_grid():
    steps = list(range(4000, 5001, 50))
    plan = thin_of(steps)                                    # keep_newest_rst defaults to 2
    assert plan.ctx['rst_newest_kept'] == [4950, 5000]
    assert 4950 not in plan.ctx['thin'] and 5000 not in plan.ctx['thin']
    assert plan.ctx['thin'] == [t for t in steps if t % 500 and t not in (4950, 5000)]


def test_keep_newest_one_lets_the_second_newest_go():
    plan = thin_of(list(range(4000, 5001, 50)), keep_newest_rst=1)
    assert plan.ctx['rst_newest_kept'] == [5000] and 4950 in plan.ctx['thin']


def test_a_cut_short_newest_set_does_not_count_among_the_newest_complete():
    s = rst_snap([4900, 4950, 5000], remote=[], max_steps=7000, archive_range=(1, 5020))
    s.rst[5050] = 2                                          # being written: 2 of 4 parts
    s.rst_files.update(rst_files(5050, parts=2))
    conf = AutoConf(source=Path('.auto.conf'), remote='local', path='/cloud', keep_rst=500)
    plan = decide(s, conf, True, True)
    assert plan.ctx['rst_newest_kept'] == [4950, 5000] and 5050 not in plan.ctx['thin']


def test_a_set_above_a_queued_restart_is_not_among_the_newest_kept():
    # restart queued from 700; set 750 is the earlier run's and is computed again
    s = rst_snap([500, 550, 600, 650, 700, 750], remote=[], max_steps=1000, restart_tsid=700,
                 archive_range=(1, 760), jobs=[job('maincase', 'PENDING')])
    conf = AutoConf(source=Path('.auto.conf'), remote='local', path='/cloud', keep_rst=500)
    plan = decide(s, conf, True, True)
    assert plan.ctx['rst_newest_kept'] == [650, 700]          # not [700, 750]
    assert 750 not in plan.ctx['thin'] and 650 not in plan.ctx['thin']
    assert 550 in plan.ctx['thin'] and 600 in plan.ctx['thin']


# --- real-cluster findings ---------------------------------------------------------

def test_a_running_case_reports_its_own_position_not_an_earlier_runs_end():
    s = snap(live=(1, 300), archive_range=(1, 600), cloud=cloud_with(),
             jobs=[job('maincase', 'RUNNING')], settled=[250, 300])
    plan = decide(s, CONF, True, True)
    assert plan.ctx['reached'] == 300


def test_steps_of_an_earlier_run_on_the_cloud_are_listed_for_deletion():
    # the running window is 500-600; steps 450 and 475 come from the run before
    s = snap(live=(500, 600), archive_range=(1, 600), settled=[450, 475, 550, 600],
             out={t: [] for t in (450, 475, 550, 600)},
             cloud=cloud_with(*range(50, 601, 50), 475))
    s.ledger = {f"binary/riser.{t}.plt": dict(size=424, md5='x', verified='md5', mtime=1e9)
                for t in (450, 475, 550, 600)}
    plan = decide(s, CONF, True, True)
    assert {450, 475} <= set(plan.ctx['del_out'])


# --- a restart: the earlier run's files above the restart point ----------------------

import time as _time

START = _time.mktime(_time.strptime('2026-11-09 03:31:00', '%Y-%m-%d %H:%M:%S'))


def restarted_snap(**kw):
    """Restarted from 300; the solver is at 450. The first run had reached 600, so PLTs
    for 350-600 are on the cloud and restart sets 500, 550 are still here."""
    base = dict(restart_tsid=300, live=(301, 450), archive_range=(1, 600), main_start=START,
                jobs=[job('maincase', 'RUNNING')],
                out={t: [] for t in (350, 400)}, settled=[350, 400],
                rst={300: 4, 350: 4, 400: 4, 500: 4, 550: 4},
                rst_files={t: {f"RUN_1/riser.{t}_{k}.rst": 100 for k in range(4)}
                           for t in (300, 350, 400, 500, 550)},
                cloud=cloud_with(*range(50, 601, 50)))
    base.update(kw)
    return snap(**base)


def test_plts_on_the_cloud_from_before_the_restart_are_posted_again():
    plan = decide(restarted_snap(), CONF, True, True)
    assert plan.ctx['stale_plt'] == [350, 400, 450, 500, 550, 600]
    assert plan.post == (350, 400, 'full')
    assert any('Restarted from 300' in t for t in kinds(plan, 'flag'))


def test_a_plt_sent_after_the_restart_is_the_new_runs():
    s = restarted_snap(sent_at={'binary/riser.350.plt': START + 600})
    plan = decide(s, CONF, True, True)
    assert plan.post == (400, 400, 'full')
    assert 350 not in plan.ctx['stale_plt']


def test_a_new_plt_replaces_the_old_one_of_the_same_size():
    from src.core.plt_valid import PltCheck
    s = restarted_snap(binary={350: PltCheck(Path('b/riser.350.plt'), True, '', 424)}, binary_time={350: START + 900},
                       sent_at={})
    plan = decide(s, CONF, True, True)
    assert 'binary/riser.350.plt' in plan.uploads


def test_an_old_local_plt_from_before_the_restart_is_not_uploaded_or_trusted():
    from src.core.plt_valid import PltCheck
    s = restarted_snap(binary={350: PltCheck(Path('b/riser.350.plt'), True, '', 424)}, binary_time={350: START - 900})
    plan = decide(s, CONF, True, True)
    assert 'binary/riser.350.plt' not in plan.uploads
    assert 350 in range(plan.post[0], plan.post[1] + 1)


def test_sets_above_the_solver_are_the_earlier_runs_and_do_not_count():
    plan = decide(restarted_snap(), CONF, True, True)
    assert plan.ctx['stale_rst'] == [500, 550]
    assert plan.ctx['rst_newest_kept'] == [350, 400]
    assert not {500, 550} & set(plan.ctx['thin'])
    assert not any(k.split('.')[1].split('_')[0] in ('500', '550') for k in plan.uploads)


def test_without_a_restart_nothing_is_stale():
    s = restarted_snap(restart_tsid=None, live=(1, 450))
    plan = decide(s, CONF, True, True)
    assert not plan.ctx.get('stale_plt') and not plan.ctx.get('stale_rst')


# --- run main's note in .casestatus.md ----------------------------------------------------

def test_run_main_notes_what_simflow_config_tells_the_solver(tmp_path):
    from src.commands.run.main_impl.command import _restart_note
    (tmp_path / 'simflow.config').write_text("dir = ./RUN_1\nrestartTsId = 2750\nrestartFlag = 1\n")
    assert _restart_note(tmp_path) == 'restartTsId 2750'
    (tmp_path / 'simflow.config').write_text("dir = ./RUN_1\nrestartTsId = 2750\nrestartFlag = 0\n")
    assert _restart_note(tmp_path) == 'restartFlag off'


# --- history that is larger on the remote is never overwritten -------------------------------

def test_a_history_file_larger_on_the_remote_is_not_sent():
    s = snap(files={'othd_files/cleaned/riser1.othd': 100, 'othd_files/cleaned/riser2.othd': 100},
             cloud={'othd_files/cleaned/riser1.othd': 500})
    plan = decide(s, CONF, True, True)
    assert 'othd_files/cleaned/riser1.othd' not in plan.uploads
    assert 'othd_files/cleaned/riser2.othd' in plan.uploads
    assert any('smaller here than on local' in t and 'riser1.othd' in t
               for t in kinds(plan, 'needs'))


def test_a_larger_local_history_file_is_still_sent():
    s = snap(files={'othd_files/cleaned/riser1.othd': 500},
             cloud={'othd_files/cleaned/riser1.othd': 100})
    plan = decide(s, CONF, True, True)
    assert 'othd_files/cleaned/riser1.othd' in plan.uploads
    assert not plan.ctx['hist_shrink']


def test_stale_local_plt_is_reported():
    from src.core.plt_valid import PltCheck
    s = restarted_snap(binary={350: PltCheck(Path('b/riser.350.plt'), True, '', 424)},
                       binary_time={350: START - 900})
    assert decide(s, CONF, True, True).ctx['stale_local_plt'] == [350]


# --- the log of a job that ended badly ---------------------------------------------------

def log_section(s):
    from src.core.auto.report import build
    plan = decide(s, CONF, True, True)
    return [sec for sec in build(s, plan, CONF) if sec.key == 'log']


def test_the_tail_of_a_failed_jobs_log_is_in_the_report():
    failed = Job('7', 'maincase', 'FAILED', '', '/c/case', '2026-11-08T10:00:00')
    s = snap(ended=[failed], log_tails={'7': ['step 5', 'DUE TO TIME LIMIT']})
    [sec] = log_section(s)
    assert sec.rows[0] == ('Job', 'main 7 FAILED, ended 11-08 10:00')
    assert sec.rows[1] == ('File', 'slurm-7.out, last 2 lines')
    assert sec.rows[2:] == [('', 'step 5'), ('', 'DUE TO TIME LIMIT')]


def test_no_log_section_when_the_job_completed_or_a_newer_one_is_active():
    ok = Job('7', 'maincase', 'COMPLETED', '', '/c/case', '2026-11-08T10:00:00')
    assert not log_section(snap(ended=[ok]))
    failed = Job('7', 'maincase', 'TIMEOUT', '', '/c/case', '2026-11-08T10:00:00')
    s = snap(ended=[failed], log_tails={'7': ['x']}, jobs=[job('maincase', 'RUNNING', jobid='9')])
    assert not log_section(s)


def test_a_missing_log_file_is_said():
    failed = Job('7', 'postcase', 'FAILED', '', '/c/case', '2026-11-08T10:00:00')
    [sec] = log_section(snap(ended=[failed], log_tails={'7': None}))
    assert sec.rows[1] == ('File', 'slurm-7.out is not in the case folder')


def test_tail_reads_the_last_fifteen_lines(tmp_path):
    from src.core.auto.observe import _tail
    (tmp_path / 'slurm-5.out').write_text('\n'.join(f'line {i}' for i in range(40)) + '\n')
    got = _tail(tmp_path, '5')
    assert len(got) == 15 and got[0] == 'line 25' and got[-1] == 'line 39'
    assert _tail(tmp_path, '6') is None


# --- real case: a post job that was given fewer steps than the .out files there --------------

def test_a_step_beyond_what_the_post_job_made_is_not_a_failed_post():
    from src.core.plt_valid import PltCheck
    ended = _time.mktime(_time.strptime('2026-11-11 19:58:00', '%Y-%m-%d %H:%M:%S'))
    done = Job('7', 'postcase', 'COMPLETED', '', '/c/case', '2026-11-11T19:58:00', '2026-11-11T19:50:00')
    s = snap(ended=[done], cloud=cloud_with(*range(50, 401, 50)),
             binary={t: PltCheck(Path(f'b/riser.{t}.plt'), True, '', 424) for t in (450, 500, 550)},
             binary_time={t: ended - 60 for t in (450, 500, 550)},
             out_time={600: ended - 120})
    plan = decide(s, CONF, True, True)
    assert not plan.needs_you
    assert plan.post == (600, 600, 'full')


def test_the_plts_a_post_job_made_are_read_from_the_remote_when_binary_is_empty():
    # binary/ is emptied after the upload and the log has no "started: steps" line: the steps
    # the job made are the remote PLTs written while it ran; .out written meanwhile are new work
    ended = _time.mktime(_time.strptime('2026-11-11 19:58:00', '%Y-%m-%d %H:%M:%S'))
    done = Job('7', 'postcase', 'COMPLETED', '', '/c/case', '2026-11-11T19:58:00', '2026-11-11T19:50:00')
    s = snap(ended=[done], cloud=cloud_with(*range(50, 451, 50)),
             cloud_mtime={f'binary/riser.{t}.plt': ended - 60 for t in (400, 450)},
             out_time={500: ended - 120, 550: ended - 120, 600: ended + 3600})
    s.out = {t: [] for t in (500, 550, 600)}
    s.settled = [500, 550, 600]
    plan = decide(s, CONF, True, True)
    assert not plan.needs_you
    assert plan.post == (500, 600, 'full')


def test_without_a_made_plt_the_old_alarm_still_rings():
    done = Job('7', 'postcase', 'COMPLETED', '', '/c/case', '2026-11-11T19:58:00', '2026-11-11T19:50:00')
    ended = _time.mktime(_time.strptime('2026-11-11 19:58:00', '%Y-%m-%d %H:%M:%S'))
    s = snap(ended=[done], cloud=cloud_with(*range(50, 401, 50)), out_time={600: ended - 120})
    assert any('yet they have no whole PLT' in t for t in kinds(decide(s, CONF, True, True), 'needs'))


def test_the_upload_command_drops_missing_when_an_old_plt_must_be_replaced():
    from src.core.plt_valid import PltCheck
    from src.core.auto.report import build, commands
    s = restarted_snap(binary={350: PltCheck(Path('b/riser.350.plt'), True, '', 424)},
                       binary_time={350: START + 900}, sent_at={})
    plan = decide(s, CONF, True, True)
    cmds = [c for c in commands(build(s, plan, CONF)) if c.startswith('case upload plt')]
    assert cmds == ['case upload plt --case case --t1 350 --t2 350 --remote local']


# --- more real cases ---------------------------------------------------------------------

def test_a_timeout_or_cancel_is_not_a_failure_worth_a_log():
    from src.core.auto.observe import _tail  # noqa: F401  (the rule lives in observe_case)
    import inspect
    from src.core.auto import observe
    assert "'TIMEOUT'" in inspect.getsource(observe.observe_case)


def test_a_skipped_run_number_is_flagged():
    h = History(archive={1: Path('a/riser1.othd'), 3: Path('a/riser3.othd')},
                cleaned={1: Path('c/riser1.othd'), 3: Path('c/riser3.othd')})
    s = snap(history={'othd': h, 'oisd': History(archive={1: Path('a'), 3: Path('b')},
                                                 cleaned={1: Path('c'), 3: Path('d')})},
             cloud={'othd_files/archive/riser2.othd': 10})
    flags = kinds(decide(s, CONF, True, True), 'flag')
    assert any(t.startswith('othd_files has runs 1, 3 but not 2') and 'local has 2' in t
               for t in flags)


def test_a_cloud_plt_written_after_the_restart_job_started_is_the_new_runs():
    s = restarted_snap(cloud_mtime={f'binary/riser.{t}.plt': START + 600 for t in (350, 400)})
    assert decide(s, CONF, True, True).ctx['stale_plt'] == [450, 500, 550, 600]


def test_stale_plts_whose_out_is_gone_are_the_users_to_decide_not_holes():
    s = restarted_snap(out={}, settled=[], jobs=[])
    plan = decide(s, CONF, True, True)
    assert any('predates the restart from 300 and the new run\'s .out is gone' in t
               for t in kinds(plan, 'needs'))
    assert not any(t.startswith('Holes') for t in kinds(plan, 'needs'))


def test_a_local_cloud_listing_carries_mtimes(tmp_path):
    from src.core.transfer.cloud import LocalCloud
    (tmp_path / 'case' / 'binary').mkdir(parents=True)
    (tmp_path / 'case' / 'binary' / 'riser.50.plt').write_bytes(b'x' * 7)
    got = LocalCloud(tmp_path).listing('case')
    assert got == {'binary/riser.50.plt': 7}
    assert set(got.mtimes) == {'binary/riser.50.plt'} and got.mtimes['binary/riser.50.plt'] > 0


# --- the by-hand commands next to a deletion that apply cannot do yet ---------------------

def test_runs_apart_never_cover_a_file_that_is_not_in_the_list():
    from src.core.auto.decide import runs_apart as _runs_apart
    assert _runs_apart([5, 10, 20, 25], [15]) == [(5, 10), (20, 25)]
    assert _runs_apart([5, 10, 15], [3, 40]) == [(5, 15)]
    assert _runs_apart([], [1]) == []


def test_thinning_is_done_by_auto_apply_delete_and_says_it_has_no_copy():
    from src.core.auto.report import build
    s = restarted_snap(restart_tsid=None, live=(1, 450), jobs=[])
    s.rst = {t: 4 for t in (100, 200, 300, 400, 500, 550, 600)}
    s.rst_files = {t: {f"RUN_1/riser.{t}_{k}.rst": 100 for k in range(4)} for t in s.rst}
    plan = decide(s, CONF, True, True)
    acts = [a for sec in build(s, plan, CONF) for a in sec.actions if a.startswith('case organise rst')]
    assert acts and acts[0].startswith('case organise rst --case case --keep-freq 200 '
                                       '--keep-newest 2 --t1 100 --t2')


def test_a_restart_in_dot_restarts_that_no_history_part_starts_at_is_flagged():
    s = snap(run_starts=[1, 4951],
             restarts=[{'after': '900', 'first': '901', 'part': 'riser1.othd'},
                       {'after': '4950', 'first': '4951', 'part': 'riser3.othd'}])
    flags = kinds(decide(s, CONF, True, True), 'flag')
    [one] = [t for t in flags if t.startswith('.restarts records')]
    assert 'after step 900 (first step 901, riser1.othd)' in one and 'start at 1, 4951' in one
    assert 'after step 4950' not in one and 'by hand' in one


def test_all_the_odd_rows_are_one_flag():
    s = snap(run_starts=[1, 4501, 4901],
             restarts=[{'after': '2600', 'first': '2601', 'part': 'riser1.othd'},
                       {'after': '4100', 'first': '4101', 'part': 'riser1.othd'}])
    flags = [t for t in kinds(decide(s, CONF, True, True), 'flag') if t.startswith('.restarts')]
    assert len(flags) == 1 and '2 restart(s)' in flags[0]
    assert 'after step 2600' in flags[0] and 'after step 4100' in flags[0]


def test_restarts_inside_a_merged_part_are_not_odd():
    """CH4SG3U4P1: riser1 holds steps 1-5000 (older runs merged into one file), so the
    restarts recorded at 1151, 2601, 4001 and 4101 lie inside it."""
    s = snap(run_starts=[1, 4501, 4901], run_spans=[(1, 4500), (4501, 4900), (4901, 6445)],
             restarts=[{'after': str(a), 'first': str(a + 1), 'part': f'riser{n}.othd'}
                       for a, n in ((1150, 2), (2600, 3), (4000, 2), (4100, 4))])
    assert not [t for t in kinds(decide(s, CONF, True, True), 'flag') if t.startswith('.restarts')]


def test_a_restart_beyond_every_part_is_still_odd():
    s = snap(run_starts=[1], run_spans=[(1, 4500)],
             restarts=[{'after': '7000', 'first': '7001', 'part': 'riser1.othd'}])
    [flag] = [t for t in kinds(decide(s, CONF, True, True), 'flag') if t.startswith('.restarts')]
    assert 'after step 7000' in flag


def test_a_row_of_a_run_a_later_run_redid_in_full_is_not_odd():
    """cleaned/ has run 1 only: run 2 was rewritten by a later run, so no part starts at 901."""
    s = snap(run_starts=[1, 4951], restarts=[{'after': '900', 'first': '901', 'part': 'riser2.othd'}])
    assert not [t for t in kinds(decide(s, CONF, True, True), 'flag') if t.startswith('.restarts')]


def test_dot_restarts_that_agrees_with_the_history_says_nothing():
    s = snap(run_starts=[1, 4951], restarts=[{'after': '4950', 'first': '4951', 'part': 'x'}])
    assert not [t for t in kinds(decide(s, CONF, True, True), 'flag') if t.startswith('.restarts')]


def test_stopped_short_names_the_newest_complete_set_to_restart_from():
    # TIMEOUT at 600: sets 500 (complete), 550 (complete), 600 cut short by the stop
    s = snap(cloud=cloud_with(*range(50, 601, 50)), ended=[job('maincase', 'TIMEOUT')],
             rst={500: 4, 550: 4, 600: 2})
    plan = decide(s, CONF, True, True)
    assert 'run main restart --case case --time 550`' in kinds(plan, 'needs')[-1]
    assert plan.ctx['restart_from'] == 550


def test_stopped_short_without_a_complete_set_keeps_the_placeholder():
    s = snap(cloud=cloud_with(*range(50, 601, 50)), ended=[job('maincase', 'TIMEOUT')],
             rst={600: 1})
    text = kinds(decide(s, CONF, True, True), 'needs')[-1]
    assert 'run main restart --case case --time <tsId>' in text and 'no complete restart set' in text


def test_stopped_short_with_no_main_job_in_the_history_still_names_the_restart():
    # BR0SG0U5P0: sacct no longer lists the main job, the run is at 600 of 1000
    s = snap(cloud=cloud_with(*range(50, 601, 50)), rst={500: 4, 550: 4})
    plan = decide(s, CONF, True, True)
    text = kinds(plan, 'needs')[-1]
    assert 'no main job in the job history' in text and 'run main restart --case case --time 550`' in text


def test_a_failed_main_job_is_not_offered_a_restart():
    s = snap(cloud=cloud_with(*range(50, 601, 50)), ended=[job('maincase', 'FAILED')],
             rst={550: 4})
    assert not any(t.startswith('Stopped at') for t in kinds(decide(s, CONF, True, True), 'needs'))


def test_the_state_action_is_the_restart_command_with_the_case_name():
    from src.core.auto.report import build
    s = snap(cloud=cloud_with(*range(50, 601, 50)), rst={500: 4, 550: 4})
    state = [sec for sec in build(s, decide(s, CONF, True, True), CONF) if sec.key == 'state'][0]
    assert state.actions == ['run main restart --case case --time 550']


def test_no_job_history_and_no_restart_set_means_no_prompt():
    s = snap(cloud=cloud_with(*range(50, 601, 50)))
    assert not any(t.startswith('Stopped at') for t in kinds(decide(s, CONF, True, True), 'needs'))


# --- runs a later run rewrites from its first step on ---------------------------------

def _hist(arch, clean):
    return History(archive={n: Path(f'a/riser{n}.othd') for n in arch},
                   cleaned={n: Path(f'c/riser{n}.othd') for n in clean})


def test_a_run_rewritten_by_a_later_run_needs_no_cleaned_file():
    # BR0SG0U6P0: run 2 (1401-2413) is wiped out by run 3 (1401-2749): --clean writes
    # nothing for it, so "not yet: 2" is not a job for organise
    s = snap(history={'othd': _hist((1, 2, 3), (1, 3)), 'oisd': _hist((1, 2, 3), (1, 2, 3))},
             archive_firsts={1: 1, 2: 1401, 3: 1401})
    plan = decide(s, CONF, True, True)
    assert plan.ctx['redone_runs'] == [2]
    assert not plan.ctx.get('organise')


def test_an_uncleaned_run_that_nothing_rewrites_is_still_cleaned():
    s = snap(history={'othd': _hist((1, 2, 3), (1, 3)), 'oisd': _hist((1, 2, 3), (1, 2, 3))},
             archive_firsts={1: 1, 2: 1401, 3: 2701})
    assert decide(s, CONF, True, True).ctx['organise'] == ('clean', [2])


def test_othd_and_oisd_archives_with_different_run_numbers_are_flagged():
    s = snap(history={'othd': _hist((1, 2, 3), (1, 3)), 'oisd': _hist((1, 2), (1, 2))},
             archive_firsts={1: 1, 2: 1401, 3: 1401})
    assert any('OTHD and OISD archive runs are not the same' in t
               for t in kinds(decide(s, CONF, True, True), 'flag'))


def test_the_cleaned_row_says_why_a_run_has_no_file():
    from src.core.auto.report import build
    s = snap(history={'othd': _hist((1, 2, 3), (1, 3)), 'oisd': _hist((1, 2, 3), (1, 2, 3))},
             archive_firsts={1: 1, 2: 1401, 3: 1401})
    hist = [sec for sec in build(s, decide(s, CONF, True, True), CONF) if sec.key == 'history'][0]
    assert ('Cleaned', 'runs 1, 3 · none for 2 (rewritten by a later run)') in hist.rows


# --- the delete stage (auto.md 13.27) ---------------------------------

def deletable(binary_time=1000.0, out_time=900.0, ascii_time=900.0, remote_size=424, **kw):
    """case 'case': steps 450-600 settled, binary PLTs whole here and on the cloud."""
    steps = (450, 500, 550, 600)
    base = dict(archive_range=(450, 600),
                binary={t: PltCheck(Path(f'b/riser.{t}.plt'), True, '', 424, 424) for t in steps},
                binary_time={t: binary_time for t in steps},
                out_time={t: out_time for t in steps},
                ascii={450, 500}, ascii_time={450: ascii_time, 500: ascii_time},
                ascii_size={450: 10, 500: 10},
                cloud={f"binary/riser.{t}.plt": remote_size for t in steps})
    base.update(kw)
    return snap(**base)


def test_a_copy_on_the_remote_plans_the_three_delete_commands_and_allows_them():
    plan = decide(deletable(), CONF, True, True)
    assert plan.ctx['delete_allowed'] and not plan.ctx['delete_hold']
    assert [s.key for s in plan.steps if s.kind == 'delete'] == [
        'delete-ascii', 'delete-binary', 'delete-out']
    assert plan.steps_of('delete-out')[0].command == \
        'case organise out --case case --t1 450 --t2 600 --remote local'


def test_no_queue_read_allows_no_deletion():
    plan = decide(deletable(), CONF, True, False)
    assert not plan.ctx['delete_allowed']


def test_a_case_that_needs_you_over_its_data_deletes_nothing():
    s = deletable(binary={**deletable().binary, 550: PltCheck(Path('b/550'), False, 'cut short', 200)})
    plan = decide(s, CONF, True, True)
    assert plan.ctx['delete_hold'] and not plan.ctx['delete_allowed']


def test_nothing_is_a_candidate_when_the_queue_or_the_remote_is_unknown():
    assert 'delete' not in decide(deletable(), CONF, True, False).ctx
    assert 'delete' not in decide(deletable(), CONF, False, True).ctx


def test_a_running_post_job_blocks_every_candidate():
    plan = decide(deletable(jobs=[job('postcase', 'RUNNING')]), CONF, True, True)
    assert 'delete' not in plan.ctx


def test_two_running_main_jobs_need_the_user():
    plan = decide(snap(jobs=[job('maincase', 'RUNNING', jobid='11'),
                             job('maincase', 'RUNNING', jobid='12')]), CONF, True, True)
    text = next(t for t in kinds(plan, 'needs') if 'main jobs run in this case at once' in t)
    assert '11 (RUNNING)' in text and '12 (RUNNING)' in text and 'scancel' in text


def test_a_queued_main_job_beside_a_running_one_is_a_note():
    plan = decide(snap(jobs=[job('maincase', 'RUNNING', jobid='11'),
                             job('maincase', 'PENDING', jobid='12')]), CONF, True, True)
    assert any('--dependency' in t for t in kinds(plan, 'note'))
    assert not any('at once' in t for t in kinds(plan, 'needs'))


def test_one_main_job_says_nothing_about_two():
    plan = decide(snap(jobs=[job('maincase', 'RUNNING', jobid='11')]), CONF, True, True)
    assert not any('main jobs' in i.text for i in plan.items)



def reset_snap(**kw):
    """A run to step 600 was reset to the start (restartFlag off); the new job began at
    START, reached 350 and ended. Sets 500, 550 and PLTs 350-600 are the first run's:
    written before START. The live history is archived, so the solver's step is unknown."""
    old, new = START - 5000, START + 500
    base = dict(restart_flag=False, restart_tsid=None, live=None, archive_range=(1, 350),
                main_start=START, jobs=[],
                out={t: [] for t in (300, 350)}, settled=[300, 350],
                rst={300: 4, 350: 4, 500: 4, 550: 4},
                rst_time={300: new, 350: new, 500: old, 550: old},
                rst_files={t: {f"RUN_1/riser.{t}_{k}.rst": 100 for k in range(4)}
                           for t in (300, 350, 500, 550)},
                cloud=cloud_with(*range(50, 601, 50)),
                cloud_mtime={f"binary/riser.{t}.plt": (new if t <= 300 else old)
                             for t in range(50, 601, 50)})
    base.update(kw)
    return snap(**base)


def test_after_the_job_ends_old_sets_do_not_count_as_newest():
    plan = decide(reset_snap(), CONF, True, True)
    assert plan.ctx['stale_rst'] == [500, 550]
    assert plan.ctx['rst_newest_kept'] == [300, 350]


def test_cloud_plts_written_before_a_reset_are_posted_again():
    plan = decide(reset_snap(), CONF, True, True)
    assert plan.ctx['stale_plt'] == [350, 400, 450, 500, 550, 600]
    assert any('The run began at step 0' in t for t in kinds(plan, 'flag'))


def test_a_restart_without_a_step_is_not_judged():
    plan = decide(reset_snap(restart_flag=True), CONF, True, True)
    assert not plan.ctx.get('stale_rst') and not plan.ctx.get('stale_plt')


def stopped_with_sets(**kw):
    """Stopped at 600 after a restart from 300 (config still says 300); the run's own sets are
    350 and 400, and the earlier run's 500, 550 (written before the run began) are not its."""
    old, new = START - 5000, START + 500
    base = dict(restart_flag=True, restart_tsid=300, live=None, archive_range=(301, 600),
                main_start=START, ended=[job('maincase', 'TIMEOUT')],
                rst={300: 4, 350: 4, 400: 4, 500: 4, 550: 4},
                rst_time={300: new, 350: new, 400: new, 500: old, 550: old},
                cloud=cloud_with(*range(50, 601, 50)))
    base.update(kw)
    return snap(**base)


def test_the_restart_step_is_named_with_the_config_value():
    text = kinds(decide(stopped_with_sets(), CONF, True, True), 'needs')[-1]
    assert '--time 400' in text and 'restartTsId is 300 now' in text


def test_the_restart_step_is_named_while_a_post_job_runs():
    s = stopped_with_sets(jobs=[job('postcase', 'RUNNING')])
    plan = decide(s, CONF, True, True)
    assert plan.state == 'post running'
    text = kinds(plan, 'note')[-1]
    assert '--time 400' in text and 'submit it after that job ends' in text
    assert not any('Stopped at step' in t for t in kinds(plan, 'needs'))


def test_a_declared_reset_marks_files_below_the_restart_step_too():
    # restarted from 300 at START, but the whole case was computed again from 0 at START-1000:
    # the PLTs 50-300 written before that are the first run's, though they are below 300
    old, new = START - 5000, START - 500
    s = stopped_with_sets(since=START - 1000, restart_tsid=300,
                          cloud_mtime={f"binary/riser.{t}.plt": (old if t <= 100 else new)
                                       for t in range(50, 601, 50)})
    plan = decide(s, CONF, True, True)
    assert plan.ctx['stale_plt'][:2] == [50, 100]
    assert any('A reset to step 0 was declared' in t or 'declared' in t for t in kinds(plan, 'flag'))


def test_without_a_declaration_files_below_the_restart_step_are_trusted():
    old, new = START - 5000, START - 500
    s = stopped_with_sets(restart_tsid=300,
                          cloud_mtime={f"binary/riser.{t}.plt": (old if t <= 100 else new)
                                       for t in range(50, 601, 50)})
    plan = decide(s, CONF, True, True)
    assert 50 not in (plan.ctx.get('stale_plt') or [])


def earlier_run(**kw):
    """The newest run starts at 401; .out 150..300 of the run before it were never posted."""
    base = dict(live=(401, 600), archive_range=(1, 400), max_steps=600,
                ledger=recorded(*range(450, 601, 50)),
                settled=[150, 200, 250, 300, 450, 500, 550, 600],
                out={t: [] for t in (150, 200, 250, 300, 450, 500, 550, 600)},
                cloud=cloud_with(50, 100, *range(450, 601, 50)))
    base.update(kw)
    return snap(**base)


def test_unposted_steps_of_an_earlier_run_are_posted():
    plan = decide(earlier_run(), CONF, True, True)
    assert plan.post_jobs == [(150, 300, 50, 'full')] and not plan.needs_you
    assert plan.ctx['earlier_unposted'] == [150, 200, 250, 300]
    assert [s.command for s in plan.steps_of('post')] == [
        'run post full --case case --t1 150 --t2 300 --no-remote']


def test_earlier_runs_steps_are_posted_before_the_newest_runs():
    plan = decide(earlier_run(cloud=cloud_with(50, 100)), CONF, True, True)
    assert [j[:2] for j in plan.post_jobs] == [(150, 300), (450, 600)]
    assert [s.now for s in plan.steps_of('post')] == [True, False]


def test_an_earlier_step_a_post_job_was_given_and_did_not_make_needs_you():
    done = Job('7', 'postcase', 'COMPLETED', '', '/c/case', '2026-11-08T10:00:00')
    plan = decide(earlier_run(ended=[done], post_windows={'7': (150, 200)},
                              out_time={t: 1_000.0 for t in (150, 200, 250, 300)}),
                  CONF, True, True)
    assert plan.post_jobs == [(250, 300, 50, 'full')]
    assert kinds(plan, 'needs')[0].startswith('Post job 7 ended COMPLETED')
    assert '150, 200' in kinds(plan, 'needs')[0]


def test_step_zero_and_unfinished_out_of_an_earlier_run_are_not_posted():
    s = earlier_run(out={t: [] for t in (0, 150, 450, 500, 550, 600)},
                    settled=[0, 450, 500, 550, 600])
    assert not decide(s, CONF, True, True).post_jobs


def mismatched(steps, **kw):
    """Steps 450..600 on the cloud, their local PLTs whole, and the cloud copies marked as
    having another md5 than the local files."""
    binary = {t: PltCheck(Path(f'b/{t}'), True, '', 424, 424) for t in steps}
    ledger = recorded(*range(450, 601, 50))
    for t in steps:
        ledger[f"binary/riser.{t}.plt"]['mismatch'] = '2026-12-10 23:30:18'
    return snap(cloud=cloud_with(*range(50, 601, 50)), binary=binary, ledger=ledger, **kw)


def test_steps_with_another_md5_are_one_line_and_say_which_copy_is_older():
    s = mismatched((450, 500, 550, 600),
                   out_time={t: 2000.0 for t in (450, 500, 550, 600)},
                   binary_time={t: 3000.0 for t in (450, 500, 550, 600)},
                   cloud_mtime={f"binary/riser.{t}.plt": 1000.0 for t in (450, 500, 550, 600)})
    got = kinds(decide(s, CONF, True, True), 'needs')
    assert len(got) == 1
    assert got[0].startswith('Steps 450–600 every 50 (4 steps): the PLT on local has the size')
    assert 'the copy there is the older one' in got[0]
    assert '`case upload plt --case case --t1 450 --t2 600 --freq 50 --remote local`' in got[0]


def test_when_the_times_do_not_settle_it_no_command_to_send_is_given():
    # the copy on the remote came after the .out here: it may be the right one
    s = mismatched((450, 500),
                   out_time={450: 2000.0, 500: 2000.0}, binary_time={450: 3000.0, 500: 3000.0},
                   cloud_mtime={'binary/riser.450.plt': 2500.0, 'binary/riser.500.plt': 2500.0})
    got = kinds(decide(s, CONF, True, True), 'needs')
    assert len(got) == 1 and 'case upload plt' not in got[0]
    assert 'the times do not settle which is right' in got[0]


def test_a_short_stretch_is_sent_step_by_step():
    s = mismatched((450, 500), out_time={450: 2000.0, 500: 2000.0},
                   binary_time={450: 3000.0, 500: 3000.0},
                   cloud_mtime={'binary/riser.450.plt': 1000.0, 'binary/riser.500.plt': 1000.0})
    text = kinds(decide(s, CONF, True, True), 'needs')[0]
    assert '--t1 450 --t2 450 --remote local`, `case upload plt --case case --t1 500 --t2 500' in text
