"""The commands `auto show` suggests are ones that run."""

from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def test_auto_apply_is_never_suggested_without_a_target():
    for rel in ('src/commands/auto/show.py', 'src/core/auto/report.py'):
        assert 'auto apply --' not in (REPO / rel).read_text(), rel
