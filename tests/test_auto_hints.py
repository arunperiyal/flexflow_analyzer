"""The commands `auto show` suggests are ones that run."""

from dataclasses import replace
from pathlib import Path

from src.core.auto.decide import decide
from src.core.auto.report import build
from src.core.slurm import Job
from tests.test_auto_decide import CONF, snap

REPO = Path(__file__).resolve().parent.parent


def test_auto_apply_is_never_suggested_without_a_target():
    for rel in ('src/commands/auto/show.py', 'src/core/auto/report.py'):
        assert 'auto apply --' not in (REPO / rel).read_text(), rel


def test_restart_uploads_are_not_called_up_to_date_while_a_post_job_runs():
    """With a post job in the queue nothing is worked out, so nothing may be claimed."""
    job = Job('7', 'postcase', 'RUNNING', 'medium', '/c/case')
    s = snap(jobs=[job], rst={t: 4 for t in (200, 400)})
    conf = replace(CONF, upload_rst=200)
    rst = next(x for x in build(s, decide(s, conf, True, True), conf) if x.key == 'rst')
    upload = dict(rst.rows)['Upload']
    assert 'up to date' not in upload and 'post job 7 is running' in upload
