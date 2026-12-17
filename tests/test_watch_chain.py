"""The whole of mainFlex.sh, twice over: a job killed as at its walltime, and the
follow-on it had submitted. SLURM's commands, the solver and caspian are
stand-ins; the script is the template."""

import os
import signal
import subprocess
import time
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / 'src/templates/scripts/mainFlex.sh'

# writes 30 steps past where it starts, and rst sets every 50; the first job then
# waits to be killed, a later one runs to maxTimeSteps
SOLVER = r'''#!/bin/bash
from=$(sed -n 's/^restartTsId *= *//p' simflow.config)
from=${from:-0}
to=200
[ "$from" = 0 ] && to=130
for t in $(seq $((from + 1)) $to); do
    echo "tsId $t" >> RUN_1/riser.othd
    if [ $((t % 50)) = 0 ]; then
        printf 'xxxx' > RUN_1/riser.${t}_0.rst
        printf 'xxxx' > RUN_1/riser.${t}_1.rst
    fi
done
echo "$from" >> started_from
[ "$from" = 0 ] && { touch written; sleep 30; }
exit 0
'''


def _tool(bin_dir, name, body):
    (bin_dir / name).write_text(f'#!/bin/bash\n{body}\n')
    (bin_dir / name).chmod(0o755)


def _wait_for(check, what):
    for _ in range(200):
        if check():
            return
        time.sleep(0.05)
    raise AssertionError(f'timed out waiting for {what}')


def _case(tmp_path):
    case, tools = tmp_path / 'C1', tmp_path / 'bin'
    case.mkdir()
    tools.mkdir()
    (case / 'RUN_1').mkdir()
    (case / 'mainFlex.sh').write_text(TEMPLATE.read_text().replace('WATCH=0', 'WATCH=1', 1))
    (case / 'simflow.config').write_text('problem = riser\ndir = ./RUN_1\nnsg = 2\n'
                                         '#restartTsId = 1\n')
    (case / 'riser.def').write_text('maxTimeSteps = 200\n')
    _tool(tools, 'solver', SOLVER.split('\n', 1)[1])
    (case / 'simflow_env.sh').write_text(f'export MPISIMFLOW={tools}/solver\n')
    # sbatch keeps what the follow-on would be given
    _tool(tools, 'sbatch', f'n=$(( $(ls {tmp_path}/submitted.* 2>/dev/null | wc -l) + 1 ))\n'
                           f'printf "%s\\n" "$@" > {tmp_path}/submitted.$n\necho $((1000 + n))')
    _tool(tools, 'scontrol', 'true')
    _tool(tools, 'squeue', 'true')
    _tool(tools, 'lfs', 'true')
    # the first look comes before SLURM has recorded the end of the job
    _tool(tools, 'sacct', f'[ -f {tmp_path}/looked ] && echo TIMEOUT || echo RUNNING\n'
                          f'touch {tmp_path}/looked')
    _tool(tools, 'python', f'echo "${{CASPIAN_IGNORE_JOB:-}} $*" >> {tmp_path}/rounds')
    (tmp_path / 'main.py').write_text('')
    env = dict(os.environ, PATH=f"{tools}{os.pathsep}{os.environ['PATH']}",
               SLURM_SUBMIT_DIR=str(case), SLURM_NTASKS='2', FF_PYTHON=str(tools / 'python'),
               FF_MAIN=str(tmp_path / 'main.py'), WATCH_EVERY='0.2', SACCT_WAIT='0.1')
    return case, env


def _job(case, env, jobid, submitted=None):
    """Start the job script, with what the sbatch that queued it passed."""
    env = dict(env, SLURM_JOB_ID=jobid)
    if submitted:
        export = next(a for a in submitted.read_text().splitlines() if a.startswith('--export='))
        env.update(pair.split('=', 1) for pair in export.split('=', 1)[1].split(',')[1:])
    return subprocess.Popen(['bash', str(case / 'mainFlex.sh')], cwd=case, env=env, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            start_new_session=True)


def test_a_killed_job_is_resumed_by_the_one_it_submitted(tmp_path):
    case, env = _case(tmp_path)

    first = _job(case, env, '1000')
    _wait_for(lambda: (case / 'written').exists() and (tmp_path / 'rounds').exists(),
              'the first job and a watcher round')
    assert '--dependency=afterany:1000' in (tmp_path / 'submitted.1').read_text()
    os.killpg(first.pid, signal.SIGTERM)                  # walltime
    first.communicate(timeout=30)
    assert first.returncode != 0
    assert 'auto apply all --case C1 --remote cloud --yes' in (tmp_path / 'rounds').read_text()

    second = _job(case, env, '1001', tmp_path / 'submitted.1')
    out, _ = second.communicate(timeout=30)
    assert second.returncode == 0, out
    # 130 was reached; 100 is the newest set the solver had moved past
    assert 'resuming from step 100' in out
    assert (case / 'started_from').read_text().split() == ['0', '100']
    assert 'tsId 130' in (case / 'othd_files/archive/riser1.othd').read_text()
    assert 'state: done' in (case / '.casestatus.md').read_text()

    third = _job(case, env, '1002', tmp_path / 'submitted.2')
    out, _ = third.communicate(timeout=30)
    assert third.returncode == 0 and 'the run is done (200 of 200)' in out, out
    assert not (tmp_path / 'submitted.3').exists()
    assert '1002 ' in (tmp_path / 'rounds').read_text()      # one last round
    assert 'state: done' in (case / '.casestatus.md').read_text()
    assert (case / 'started_from').read_text().split() == ['0', '100']
