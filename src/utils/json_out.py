"""`--json`: one JSON document on stdout, everything else on stderr.

{"command": ..., "ok": ..., "cases": [...]}, one entry per case. The exit code
is what it is without the flag.
"""

import contextlib
import json
import os
import sys


class Report:
    def __init__(self, command):
        self.command = command
        self.cases = []

    def case(self, path, **fields):
        """A new entry, failed until the command says otherwise."""
        path = os.path.abspath(path)
        entry = {"case": os.path.basename(os.path.realpath(path)), "path": path,
                 "ok": False, **fields}
        self.cases.append(entry)
        return entry

    def text(self, failed):
        # A value that is only known at the end is given as a function
        cases = [{k: v() if callable(v) else v for k, v in c.items()} for c in self.cases]
        ok = not failed and bool(cases) and all(c["ok"] for c in cases)
        return json.dumps({"command": self.command, "ok": ok, "cases": cases}, indent=2)


@contextlib.contextmanager
def _stdout_to_stderr():
    """Also at the file descriptor: VTK and worker processes write there."""
    sys.stdout.flush()
    saved = os.dup(1)
    try:
        os.dup2(2, 1)
        with contextlib.redirect_stdout(sys.stderr):
            yield
    finally:
        sys.__stdout__.flush()
        os.dup2(saved, 1)
        os.close(saved)


@contextlib.contextmanager
def reporting(args, command):
    """Run a command under its --json flag. Yields the Report, also set as
    args._report, or None without the flag. The document is printed however
    the command ends."""
    if not getattr(args, "json", False):
        yield None
        return
    report = Report(command)
    args._report = report
    failed = True
    try:
        with _stdout_to_stderr():
            yield report
        failed = False
    except SystemExit as e:
        failed = bool(e.code)
        raise
    finally:
        print(report.text(failed), flush=True)
