"""run sq warns when one case has more than one main job."""

from src.commands.run.sq_impl import command as sq_cmd


def job(jobid, name='mainCS1', state='RUNNING', workdir='/c/CS1', dep='—'):
    return {'jobid': jobid, 'name': name, 'state': state, 'workdir': workdir, 'dependency': dep}


def test_two_main_jobs_of_a_case_are_found():
    found = sq_cmd.double_main_jobs([job('1'), job('2', state='PENDING')])
    assert [(d, [j['jobid'] for j in js]) for d, js in found] == [('/c/CS1', ['1', '2'])]
    text = sq_cmd.double_main_lines([job('1'), job('2', state='PENDING')])[0]
    assert 'CS1' in text and '1 (RUNNING)' in text and '2 (PENDING)' in text


def test_one_job_per_case_is_fine():
    assert not sq_cmd.double_main_jobs([job('1'), job('2', 'mainCS2', workdir='/c/CS2')])


def test_a_chained_job_waits_and_does_not_count():
    assert not sq_cmd.double_main_jobs([job('1'), job('2', state='PENDING', dep='1')])


def test_post_jobs_and_ended_jobs_do_not_count():
    assert not sq_cmd.double_main_jobs([job('1'), job('2', 'postCS1'), job('3', state='COMPLETED')])


def test_the_workdir_is_looked_up_only_for_main_jobs(monkeypatch):
    asked = []
    monkeypatch.setattr(sq_cmd, 'get_job_workdir', lambda i: asked.append(i) or '/c/CS1')
    sq_cmd.double_main_jobs([job('1', workdir=None), job('2', 'postCS1', workdir=None),
                             job('3', workdir=None)])
    assert asked == ['1', '3']


def test_the_queue_view_prints_the_warning(monkeypatch, capsys):
    monkeypatch.setattr(sq_cmd, 'get_job_workdir', lambda i: '/c/CS1')
    import argparse
    sq_cmd._print_jobs(argparse.Namespace(), [
        {**job('1'), 'time': '1:00', 'nodes': '1', 'partition': 'm', 'cpus': '1',
         'memory': '1G', 'submit': '', 'reason': '', 'memory_raw': '', 'submit_raw': ''},
        {**job('2'), 'time': '1:00', 'nodes': '1', 'partition': 'm', 'cpus': '1',
         'memory': '1G', 'submit': '', 'reason': '', 'memory_raw': '', 'submit_raw': ''},
    ])
    assert '2 main jobs in one case' in capsys.readouterr().out
