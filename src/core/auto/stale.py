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
                 main_start: Optional[float],
                 since: Optional[float] = None) -> Optional[Boundary]:
    """Where the current run began, or None when it cannot be said.

    `since` is a time the user declared for a reset nobody recorded; it wins
    over the start of the newest main job. A restart with no restartTsId
    (the solver takes the last written set) has no known step: None.
    """
    when = since if since is not None else main_start
    if when is None:
        return None
    if not restart_flag:
        return Boundary(0, when)
    if restart_tsid is None:
        return None
    return Boundary(int(restart_tsid), when)


def stale_steps(times: Dict[int, float], boundary: Optional[Boundary]) -> List[int]:
    """The steps of `times` ({step: when written}) that are of an earlier run."""
    if boundary is None:
        return []
    return sorted(t for t, when in times.items()
                  if t > boundary.step and when < boundary.time)


def remote_times(mtimes: Dict[str, float], pattern: "re.Pattern") -> Dict[int, float]:
    """{step: when written} for the remote paths `pattern` matches (group 1 is
    the step), from a remote listing's {path: mtime}."""
    out = {}
    for path, when in mtimes.items():
        m = pattern.match(path)
        if m:
            out[int(m.group(1))] = when
    return out
