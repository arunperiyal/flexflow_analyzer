"""Files of an earlier run, told apart from the current run's by their time.

A run starts at some step S at some time T: a restart from restartTsId S, or a
fresh start (S = 0). Every step above S is computed again from T on, so a file
for a step above S that was written before T belongs to an earlier run. This
holds with or without the live history, so it also holds after the job ends
(docs/architecture/stale_run.md).
"""

import re
from typing import Dict, List, NamedTuple, Optional


class Boundary(NamedTuple):
    step: int           # the step the run started from
    time: float         # when it started


def run_boundary(restart_flag: bool, restart_tsid: Optional[int],
                 main_start: Optional[float]) -> Optional[Boundary]:
    """Where the current run began, or None when it cannot be said.

    A restart with no restartTsId (the solver takes the last written set) has
    no known step: None.
    """
    if main_start is None:
        return None
    if not restart_flag:
        return Boundary(0, main_start)
    if restart_tsid is None:
        return None
    return Boundary(int(restart_tsid), main_start)


def declared_boundary(since: Optional[float]) -> Optional[Boundary]:
    """A reset the user declared (`case status update --since`): the case was
    computed again from step 0 at that time. A run's own start, the later
    restarts, is kept besides it; a file is old when any boundary says so."""
    return None if since is None else Boundary(0, since)


def stale_steps(times: Dict[int, float], *boundaries: Optional[Boundary]) -> List[int]:
    """The steps of `times` ({step: when written}) that are of an earlier run,
    by any of the boundaries (None ones are left out)."""
    marks = [b for b in boundaries if b is not None]
    return sorted(t for t, when in times.items()
                  if any(t > b.step and when < b.time for b in marks))


def remote_times(mtimes: Dict[str, float], pattern: "re.Pattern") -> Dict[int, float]:
    """{step: when written} for the remote paths `pattern` matches (group 1 is
    the step), from a remote listing's {path: mtime}."""
    out = {}
    for path, when in mtimes.items():
        m = pattern.match(path)
        if m:
            out[int(m.group(1))] = when
    return out
