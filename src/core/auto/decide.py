"""
The plan for one case, from its snapshot alone (docs/architecture/auto.md §13).
No I/O here: everything comes in through CaseSnapshot, so every rule can be
tried on a made-up case.

    plan = decide(snap, conf, cloud_ok=True, sacct_ok=True)
    plan.state, plan.items, plan.steps, plan.uploads, plan.post, plan.needs_you

decide() works out the state and then calls its parts in order, each a
function of its own (what they share for the case is a _Work):

    _flags, _folder_rule      things to know, and archive/ against cleaned/
    _history                  target history: organise, send
    _restart_view, _post      target plt: what a restart left, the post jobs
    _plt_upload               target plt: binary PLTs to send
    _rst_upload               target rst: restart sets to send
    _input_upload             target input: inputs and case files to send
    _deletions                what may go once its copy is checked
    _stopped_short            a run that stopped early with nothing queued

Item kinds, in the order a case shows them:
    flag     something to know (a job named for another case, a big run dir)
    history  organise the history (archive/clean/compile)
    post     submit a post job
    upload   files to send
    delete   what goes once its copy on the cloud is checked
    wait     nothing now (a job is busy with the case)
    needs    needs you: auto does nothing about it
    note     for information
"""

import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from .observe import CaseSnapshot, _parse_time
from .stale import declared_boundary, remote_times, run_boundary, stale_steps
from .stretches import gaps as stretch_gaps, stretches

RUNNING = ('RUNNING', 'COMPLETING', 'CONFIGURING')
BAD_END = ('FAILED', 'TIMEOUT', 'CANCELLED', 'NODE_FAIL', 'OUT_OF_MEMORY', 'PREEMPTED',
           'BOOT_FAIL', 'DEADLINE')


TOPIC_OF = {'needs': 'needs', 'flag': 'flag', 'history': 'history', 'post': 'post',
            'wait': 'post', 'upload': 'upload', 'delete': 'delete', 'note': 'other'}


@dataclass
class Item:
    kind: str
    text: str
    topic: str = 'other'        # the heading it is shown under: TOPIC_OF[kind] unless given


AUTO_ONLY = 'auto apply: '      # no action starts with this any more (every one is a command)

TARGETS = ('history', 'plt', 'output', 'rst', 'input')


@dataclass
class PlanStep:
    """One thing the plan has done for a case, as `auto show` lists it and
    `auto apply` runs it: show and apply both read plan.steps."""
    target: str                 # history | plt | output | rst | input
    kind: str                   # what carries it out: history | upload | post | check | delete
    key: str                    # which step of its target: organise, upload-history, live,
    #                             check-plt, post, upload-plt, delete-ascii, delete-binary,
    #                             delete-out, upload-rst, upload-rst-final, thin-rst,
    #                             upload-inputs
    command: str                # the command, as the user would type it
    files: Dict[str, int] = field(default_factory=dict)     # upload: relative path -> bytes
    note: str = ''              # why, or what it waits for
    now: bool = True            # False: only after the step before it has ended


@dataclass
class CasePlan:
    name: str
    state: str
    steps: List[PlanStep] = field(default_factory=list)
    facts: List[str] = field(default_factory=list)
    items: List[Item] = field(default_factory=list)
    uploads: Dict[str, int] = field(default_factory=dict)    # relative path -> bytes
    post: Optional[Tuple[int, int, str]] = None              # (first t1, last t2, 'full' | 'convert')
    post_jobs: List[Tuple[int, int, int, str]] = field(default_factory=list)   # (t1, t2, freq, mode)
    ctx: Dict[str, object] = field(default_factory=dict)     # what decide worked out, for report.py

    def add(self, kind, text, topic=None):
        self.items.append(Item(kind, text, topic or TOPIC_OF[kind]))

    def step(self, target, kind, key, command, **kw) -> PlanStep:
        self.steps.append(PlanStep(target, kind, key, command, **kw))
        return self.steps[-1]

    def steps_of(self, *keys, target=None, kind=None) -> List[PlanStep]:
        return [s for s in self.steps if (not keys or s.key in keys)
                and (target is None or s.target == target) and (kind is None or s.kind == kind)]

    def due(self, kind: str) -> List[PlanStep]:
        """The steps of this kind that `auto apply` carries out now."""
        return [s for s in self.steps if s.kind == kind and s.now]

    def to_send(self) -> Dict[str, int]:
        """The files of every upload step: relative path -> bytes."""
        return {rel: size for s in self.due('upload') for rel, size in s.files.items()}

    @property
    def needs_you(self) -> bool:
        return any(i.kind == 'needs' for i in self.items)


def steps_text(steps: List[int], freq: Optional[int] = None, limit: int = 8) -> str:
    """Steps as stretches of constant spacing, read from the steps themselves
    (stretches.py): '50–500 every 50 (10 steps), 505–5000 every 5 (900 steps)'.
    `freq` is kept for callers and no longer used: a case may change frequency."""
    from .stretches import text
    return text(steps, limit=limit)


def steps_phrase(steps: List[int], freq: Optional[int] = None) -> str:
    """'Step 750' or 'Steps 450–600 (4 steps)': the noun agrees with the count."""
    return f"{'Step' if len(steps) == 1 else 'Steps'} {steps_text(steps, freq)}"


def runs_text(runs) -> str:
    """Run numbers, consecutive ones joined: 1, 3, 5-7 (en dash)."""
    runs, out = sorted(set(runs)), []
    for n in runs:
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ', '.join(str(a) if a == b else f"{a}–{b}" for a, b in out)


def _size_text(n: int) -> str:
    for unit, div in (('GB', 1 << 30), ('MB', 1 << 20), ('KB', 1 << 10)):
        if n >= div:
            return f"{n / div:.1f} {unit}"
    return f"{n} B"


def _ended_at(job) -> Optional[float]:
    try:
        return datetime.strptime(job.end[:19], '%Y-%m-%dT%H:%M:%S').timestamp()
    except (ValueError, TypeError, AttributeError):
        return None


def runs_apart(steps, others):
    """`steps` split into runs (first, last) so that no step of `others` lies inside a run:
    a range command cannot touch a file that is not in the list."""
    steps, others = sorted(set(steps)), sorted(set(others) - set(steps))
    runs, start, prev = [], None, None
    for t in steps:
        if start is not None and any(prev < o < t for o in others):
            runs.append((start, prev))
            start = None
        if start is None:
            start = t
        prev = t
    if start is not None:
        runs.append((start, prev))
    return runs


def _post_jobs(todo: List[int], freq: int, ascii_steps) -> Tuple[List[Tuple[int, int, int, str]], List[int]]:
    """The `run post` jobs that convert these steps: ([(t1, t2, freq, mode)], steps
    that cannot be posted). One job per stretch of equal spacing, since one
    --freq cannot serve two schedules; steps too few to claim a spacing use
    outFreq and join a neighbouring job when contiguous at that spacing. A job
    must start and end on a multiple of its freq (run post rounds to it)."""
    pieces = []
    for r in stretches(todo):
        if r.solid:
            pieces.append((r.first, r.last, r.step))
        else:
            pieces += [(t, t, freq) for t in sorted({r.first, r.last})]
    jobs: List[List[int]] = []
    for a, b, d in pieces:
        if jobs and jobs[-1][2] == d and a - jobs[-1][1] == d:
            jobs[-1][1] = b
        else:
            jobs.append([a, b, d])
    out, off = [], []
    for a, b, d in jobs:
        steps = list(range(a, b + 1, d))
        if a % d or b % d:
            off += steps
            continue
        out.append((a, b, d, 'convert' if all(t in ascii_steps for t in steps) else 'full'))
    return out, off


def _emit_posts(plan, name: str, f: int, earlier_jobs, newest_jobs, already: str):
    """Add the post steps to the plan: earlier runs' steps first, then the newest run's.
    Only the first is submitted now. `already` is said of the newest run's first job."""
    jobs = earlier_jobs + newest_jobs
    if not jobs:
        return
    plan.post_jobs = jobs
    plan.post = (jobs[0][0], jobs[-1][1],
                 'convert' if all(j[3] == 'convert' for j in jobs) else 'full')
    for n, (a, b, d, mode) in enumerate(jobs):
        freq_part = f" --freq {d}" if (len(jobs) > 1 or d != f) else ''
        plan.step('plt', 'post', 'post',
                  f"run post {mode} --case {name} --t1 {a} --t2 {b}{freq_part} --no-remote",
                  now=(n == 0), note='' if n == 0 else 'after the post job before it has ended')
        count = len(range(a, b + 1, d))
        tail = already if n == len(earlier_jobs) else ''
        plan.add('post', f"Submit `run post {mode} --t1 {a} --t2 {b}{freq_part}`: "
                         f"{count} output step{'s' if count != 1 else ''} with no PLT yet{tail}")
    if len(jobs) > 1:
        why = ("The run changed its output frequency, so it takes" if not earlier_jobs
               else "These steps take")
        plan.add('note', f"{why} {len(jobs)} post jobs (one --t1/--t2/--freq each). Submit the "
                         f"next when the previous has ended.", 'post')


class _Work:
    """What the parts of decide() share for one case: the snapshot, the settings,
    the plan being written, and what earlier parts worked out for later ones."""

    def __init__(self, snap, conf, plan, sacct_ok):
        self.snap, self.conf, self.plan, self.sacct_ok = snap, conf, plan, sacct_ok
        self.covered: List[int] = []    # steps whose PLT is whole here or on the cloud


def _flags(w):
    """Things to know: job and script names, a big run directory, a failed job."""
    snap, conf, plan = w.snap, w.conf, w.plan
    name, running, last_main, main_now = w.name, w.running, w.last_main, w.main_now
    for job in snap.jobs:
        if job.kind != 'other' and not job.named_for(name):
            plan.add('flag', f"Job {job.jobid} is named {job.name}; for this case it should be "
                             f"{job.kind}{name}. Was its job script copied from another case?")
    for script, kind in (('mainFlex.sh', 'main'), ('postFlex.sh', 'post')):
        got = snap.script_names.get(script)
        if got and got != f"{kind}{name}":
            plan.add('flag', f"{script} names its jobs {got}; for this case it should be "
                             f"{kind}{name}.")
    if running and conf.disk_alert and snap.run_size > conf.disk_alert:
        plan.add('flag', f"The run directory holds {_size_text(snap.run_size)}, more than "
                         f"disk_alert ({_size_text(conf.disk_alert)}).")
    if last_main and last_main.state == 'FAILED' and not main_now:
        plan.add('needs', f"Main job {last_main.jobid} FAILED. Find the cause first "
                          f"(run list log, case check run).")


def _folder_rule(w):
    """archive/ and cleaned/ as they should be, here and on the remote."""
    snap, conf, plan = w.snap, w.conf, w.plan
    p, name, cloud = w.p, w.name, w.cloud
    broken_rule = []
    for ext, h in snap.history.items():
        if h.cleaned and not set(h.cleaned) <= set(h.archive):
            missing = sorted(set(h.cleaned) - set(h.archive))
            broken_rule.append(f"{ext}_files/archive/ lacks run(s) {', '.join(map(str, missing))} "
                               f"that cleaned/ has")
    plan.ctx['broken_rule'] = broken_rule
    # .restarts rows that no history part starts at
    othd_runs, oisd_runs = set(snap.history['othd'].archive), set(snap.history['oisd'].archive)
    if othd_runs and oisd_runs and othd_runs != oisd_runs:
        plan.add('flag', f"OTHD and OISD archive runs are not the same: othd_files/archive has "
                         f"runs {', '.join(map(str, sorted(othd_runs)))}, oisd_files/archive has "
                         f"{', '.join(map(str, sorted(oisd_runs)))}. Run N of one is then not run N "
                         f"of the other; check which file is missing and number them alike.")
    if snap.restarts and snap.run_starts:
        # `.restarts` only ever gains rows (a restart is not forgotten once the
        # archive is pruned), so rows from before the runs were renumbered stay.
        # A row whose run has no cleaned file was redone by a later run in
        # full: no part starts there, as expected. A restart inside a part
        # (an older history merged into one file, riser1 of 1-5000) is as
        # recorded, not odd.
        cleaned = set(snap.history['othd'].cleaned)
        odd = []
        for r in snap.restarts:
            if not r.get('first', '').isdigit() or int(r['first']) in snap.run_starts:
                continue
            if any(a < int(r['first']) <= b for a, b in snap.run_spans):
                continue
            m = re.search(r'(\d+)\.othd$', r.get('part', ''))
            if cleaned and m and int(m.group(1)) not in cleaned:
                continue
            odd.append(r)
        if odd:
            rows = ', '.join(f"after step {r['after']} (first step {r['first']}, {r.get('part', '?')})"
                             for r in odd)
            plan.add('flag', f".restarts records {len(odd)} restart(s) that no history part starts "
                             f"at and no part runs across: {rows}. The parts start at "
                             f"{', '.join(map(str, snap.run_starts))}: the history of those steps "
                             f"is gone or was renumbered since these were recorded. "
                             f"`case organise history clean` never removes a line, so a row that "
                             f"is wrong is deleted from .restarts by hand; check with "
                             f"`case check history`.")
    # run numbers that skip: history of a run that is in neither archive/ nor cleaned/
    for ext, h in snap.history.items():
        have_runs = set(h.archive) | set(h.cleaned)
        if len(have_runs) >= 2:
            skipped = sorted(set(range(min(have_runs), max(have_runs) + 1)) - have_runs)
            if skipped:
                there = [n for n in skipped if cloud is not None and any(
                    f"{ext}_files/{kind}/{p}{n}.{ext}" in cloud for kind in ('archive', 'cleaned'))]
                plan.add('flag', f"{ext}_files has runs {', '.join(map(str, sorted(have_runs)))} "
                                 f"but not {', '.join(map(str, skipped))}: that run's history is "
                                 f"in neither archive/ nor cleaned/ here"
                                 + (f"; {conf.remote} has {', '.join(map(str, there))}" if there
                                    else '') + ".")
    if broken_rule:
        lacking = sorted({(ext, n) for ext, h in snap.history.items()
                          for n in set(h.cleaned) - set(h.archive)})
        if cloud is None:
            how = (f"restore it with `case download history --case {name} --archive --remote {conf.remote}` "
                   f"if {conf.remote} has it (it could not be listed)")
        else:
            there = [(ext, n) for ext, n in lacking
                     if f"{ext}_files/archive/{p}{n}.{ext}" in cloud]
            if len(there) == len(lacking):
                how = (f"{conf.remote} has it: restore with "
                       f"`case download history --case {name} --archive --remote {conf.remote}`")
            elif there:
                how = (f"{conf.remote} has only some of it ("
                       f"{', '.join(f'{e} run {n}' for e, n in there)}): restore those with "
                       f"`case download history --case {name} --archive --remote {conf.remote}`")
            else:
                how = (f"{conf.remote} has no archive/ copy either, so it cannot be restored "
                       f"from there")
        plan.add('needs', "archive/ is pruned or missing: " + '; '.join(broken_rule) +
                 f". Every case keeps archive/ and cleaned/; {how}. No post decision until "
                 f"then.")

    # history parts the remote holds that this case does not have (here: neither in
    # archive/ nor in cleaned/ under that run number)
    remote_hist = {}
    if cloud is not None:
        hist_pat = re.compile(rf'^(othd|oisd)_files/(archive|cleaned)/{re.escape(p)}(\d+)\.(othd|oisd)$')
        for key in cloud:
            m = hist_pat.match(key)
            if m and m.group(1) == m.group(4):
                remote_hist.setdefault((m.group(1), m.group(2)), set()).add(int(m.group(3)))
    only_remote = {}
    for (ext, kind), runs in remote_hist.items():
        extra = sorted(runs - set(getattr(snap.history[ext], kind)))
        if extra:
            only_remote[(ext, kind)] = extra
    plan.ctx.update(hist_remote=remote_hist, hist_only_remote=only_remote)
    gone_archive = sorted(set(only_remote.get(('othd', 'archive'), []))
                          | set(only_remote.get(('oisd', 'archive'), [])))
    if gone_archive:
        have = sorted(set(snap.history['othd'].archive) | set(snap.history['oisd'].archive))
        plan.add('flag', f"{conf.remote} holds archive run{'s' if len(gone_archive) > 1 else ''} "
                         f"{runs_text(gone_archive)} that this case does not have (archive/ here: "
                         f"{runs_text(have) if have else 'empty'}), so "
                         f"{'they exist' if len(gone_archive) > 1 else 'it exists'} only on "
                         f"{conf.remote}. Bring "
                         f"{'them' if len(gone_archive) > 1 else 'it'} back with "
                         f"`case download history --case {name} --archive --remote {conf.remote}`.")

    w.broken_rule = broken_rule


def _history(w):
    """Target history: organise the history, and send it."""
    snap, conf, plan = w.snap, w.conf, w.plan
    p, name, cloud, main_now, running, broken_rule = \
        w.p, w.name, w.cloud, w.main_now, w.running, w.broken_rule
    organising = False
    if snap.live:
        if main_now:
            plan.add('note', f"Left in {snap.run_rel}/ while main job {main_now[0].jobid} is "
                             f"{main_now[0].state.lower()}; it is archived after the job ends.",
                     'history')
            if running and cloud is not None:
                stale = {k: v for k, v in snap.live_files.items() if cloud.get(k) != v}
                plan.ctx['live_upload'] = stale
                if stale:
                    plan.uploads.update(stale)
                    plan.step('history', 'upload', 'live',
                              f"case upload history --case {name} --live --remote {conf.remote}",
                              files=stale,
                              note=f"a copy of the live {p}.othd/.oisd "
                                   f"({_size_text(sum(stale.values()))}), refreshed each run")
                    plan.add('upload', f"A copy of the live {p}.othd and {p}.oisd "
                                       f"({_size_text(sum(stale.values()))}), refreshed each run")
        elif not broken_rule:
            numbers = [n for h in snap.history.values() for n in (*h.archive, *h.cleaned)]
            n = max(numbers, default=0) + 1
            plan.ctx['organise'] = ('update', n)
            plan.step('history', 'history', 'organise',
                      f"case organise history update clean compile --case {name}")
            plan.add('history', f"Move {snap.run_rel}/{p}.othd and .oisd into archive/ as run "
                                f"{n}, then clean and compile "
                                f"(organise history update clean compile)")
            organising = True
    if not organising and not broken_rule:
        # a run that a later run rewrites from its first step on has nothing left to clean
        # (--clean writes no file for it and removes an old one)
        firsts = snap.archive_firsts
        redone = {n for n in firsts
                  if any(firsts[m] <= firsts[n] for m in firsts if m > n)}
        plan.ctx['redone_runs'] = sorted(redone)
        uncleaned = sorted(set(snap.history['othd'].archive) - set(snap.history['othd'].cleaned)
                           - redone)
        if uncleaned:
            plan.ctx['organise'] = ('clean', uncleaned)
            plan.step('history', 'history', 'organise',
                      f"case organise history clean compile --case {name}")
            plan.add('history', f"Clean and compile archive run(s) "
                                f"{', '.join(map(str, uncleaned))}, not yet in cleaned/ "
                                f"(organise history clean compile)")
            organising = True
    if cloud is not None:
        hist = {k: v for k, v in snap.files.items() if k.startswith(('othd_files/', 'oisd_files/'))
                and cloud.get(k) != v}
        # a file that is larger on the remote than here is not sent: it would shrink the
        # remote's copy (this folder may have lost part of its history, e.g. an empty archive/)
        shrink = {k: (v, cloud[k]) for k, v in hist.items() if cloud.get(k, 0) > v}
        hist = {k: v for k, v in hist.items() if k not in shrink}
        plan.ctx['hist_missing'] = hist
        plan.ctx['hist_shrink'] = shrink
        if shrink:
            plan.add('needs', "History files that are smaller here than on " + conf.remote +
                              " (not sent, it would shrink the copy there): " +
                              ', '.join(f"{k} ({_size_text(a)} here, {_size_text(b)} there)"
                                        for k, (a, b) in sorted(shrink.items())) +
                              ". Compare them (and restore archive/ if it is empty) first.")
        if organising or hist:
            # once organised, the plan made again lists the files to send
            plan.step('history', 'upload', 'upload-history',
                      f"case upload history --case {name} --remote {conf.remote}",
                      files={} if organising else hist,
                      note='once the history is organised' if organising else '')
        if organising:
            plan.add('upload', "The history files, once organised")
        elif hist:
            plan.uploads.update(hist)
            plan.add('upload', f"History files: {len(hist)} ({_size_text(sum(hist.values()))})")


def _restart_view(w):
    """What a restart makes of the files: which belong to the earlier run."""
    snap, conf, plan = w.snap, w.conf, w.plan
    p, f, cloud, pending = w.p, w.f, w.cloud, w.pending
    provisional = (lambda t: pending and snap.restart_tsid is not None and t > snap.restart_tsid)
    # A restart from T computes the steps above T again. Whatever of those steps is on the
    # remote from before the restart (PLTs, restart sets) is the earlier run's: it does not
    # count as the new run's, and the new files replace it. A copy is the new run's only if
    # auto sent it after the restart job started (the ledger).
    T = snap.restart_tsid
    restarted = (T is not None and not pending and bool(snap.live)
                 and 0 < snap.live[0] - T <= 5 and snap.main_start is not None)
    sent_new = (lambda rel: snap.sent_at.get(rel, 0) >= (snap.main_start or 0))
    def fresh_plt(t):
        # the new run's: auto sent it after the restart job started, or the remote says it
        # was written after that, for a step the new run has reached and not from an old
        # local file sent late
        rel = f"binary/{p}.{t}.plt"
        if sent_new(rel):
            return True
        when = snap.cloud_mtime.get(rel)
        return bool(when and when >= snap.main_start and t <= snap.live[1]
                    and not (t in snap.binary_time and snap.binary_time[t] < snap.main_start))
    # The run's own start (step and time) says which files are an earlier run's even when the
    # live history is gone (docs/architecture/stale_run.md); a queued restart has no start yet.
    boundary = None if pending else run_boundary(snap.restart_flag, snap.restart_tsid, snap.main_start)
    declared = declared_boundary(snap.since)
    marks = (boundary, declared)
    plt_path = re.compile(rf'^binary/{re.escape(p)}\.(\d+)\.plt$')
    earlier_plt = set(stale_steps(remote_times(snap.cloud_mtime, plt_path), *marks))
    earlier_here = set(stale_steps(snap.binary_time, *marks))
    earlier_rst = set(stale_steps(snap.rst_time, *marks))
    stale_plt = (lambda t: (restarted and t > T and not fresh_plt(t))
                 or (t in earlier_plt and not sent_new(f"binary/{p}.{t}.plt")))
    stale_rst = (lambda t: (T is not None and not pending and bool(snap.live)
                            and t > max(T, snap.live[1])) or t in earlier_rst)
    on_cloud = (lambda t: cloud is not None and cloud.get(f"binary/{p}.{t}.plt", 0) > 0
                and not stale_plt(t))
    local_ok = (lambda t: t in snap.binary and snap.binary[t].ok and t not in earlier_here
                and (not stale_plt(t) or snap.binary_time.get(t, 0) >= snap.main_start))
    if (restarted or boundary is not None or declared is not None) and cloud is not None:
        old_plt = sorted(int(m.group(1)) for k in cloud
                         for m in [re.match(rf'binary/{re.escape(p)}\.(\d+)\.plt$', k)]
                         if m and stale_plt(int(m.group(1))))
        old_rst = sorted(t for t in snap.rst if stale_rst(t))
        old_local = sorted(t for t in snap.binary
                           if (stale_plt(t) and snap.binary_time.get(t, 0) < snap.main_start)
                           or t in earlier_here)
        plan.ctx.update(stale_plt=old_plt, stale_rst=old_rst, stale_local_plt=old_local)
        if old_plt or old_rst:
            what = []
            if old_plt:
                what.append(f"PLTs on {conf.remote} for {steps_text(old_plt, f)} (from before the "
                            f"restart, so they are posted again from the new run and replaced)")
            if old_rst:
                what.append(f"restart sets {steps_text(old_rst)} here (of the earlier run; not "
                            f"counted as the newest, not sent, not deleted)")
            began = (f"Restarted from {T}" if restarted
                     else f"The run began at step {boundary.step}" if boundary
                     else "A reset to step 0 was declared")
            if declared is not None:
                began += (f" (declared: the case was computed again from step 0 at "
                          f"{datetime.fromtimestamp(declared.time):%Y-%m-%d %H:%M})")
            plan.add('flag', f"{began}: the earlier run's files above it are still "
                             f"around: " + '; '.join(what) + ".")
    w.provisional = provisional
    w.T = T
    w.restarted = restarted
    w.sent_new = sent_new
    w.stale_plt = stale_plt
    w.stale_rst = stale_rst
    w.on_cloud = on_cloud
    w.local_ok = local_ok


def _post(w):
    """Target plt: which steps have a PLT, and the post jobs for the rest."""
    snap, conf, plan = w.snap, w.conf, w.plan
    p, f, name, cloud, pending, running, post_now, broken_rule, has_history, last_main, last_post, sacct_ok, T, stale_plt, on_cloud, local_ok, provisional = \
        w.p, w.f, w.name, w.cloud, w.pending, w.running, w.post_now, w.broken_rule, w.has_history, w.last_main, w.last_post, w.sacct_ok, w.T, w.stale_plt, w.on_cloud, w.local_ok, w.provisional
    window = snap.live or snap.archive_range
    covered: List[int] = []                 # steps whose PLT is whole here or on the cloud
    if post_now:
        plan.add('wait', f"Post job {post_now[0].jobid} is {post_now[0].state.lower()}: nothing "
                         f"is posted or uploaded for this case until it ends.")
    elif broken_rule:
        pass
    elif window is None:
        if not has_history and not last_main:
            plan.add('note', "No run yet.")
    elif cloud is None:
        plan.add('note', "Not decided: the remote could not be listed.", 'post')
    elif not sacct_ok:
        plan.add('note', "Not decided: sacct could not be read, so how the last post job "
                         "ended is unknown.", 'post')
    else:
        lo, hi_run = window
        hi = min(hi_run, snap.max_steps) if snap.max_steps else hi_run
        if running:
            done = [t for t in snap.settled if t <= hi]
            hi = max(done) if done else lo - 1
        if pending and snap.restart_tsid is not None:
            hi = min(hi, snap.restart_tsid)

        # The run's output steps, from what the files show -- .out and ASCII PLTs
        # here, binary PLTs here and on the remote -- not from one outFreq: a run
        # may write every 50 steps and then every 5 (stretches.py).
        remote_plt = set()
        for key in cloud:
            m = re.match(rf'binary/{re.escape(p)}\.(\d+)\.plt$', key)
            if m:
                remote_plt.add(int(m.group(1)))
        seen = set(snap.out) | snap.ascii | set(snap.binary) | remote_plt
        E = sorted(t for t in seen if lo <= t <= hi)
        have = [t for t in E if on_cloud(t) or local_ok(t)]
        # earlier runs' steps (below this run's window) count too, so their .out and
        # PLT files are listed for deletion once they are on the cloud
        covered = sorted(set(have) | {t for t in seen if t < lo and (on_cloud(t) or local_ok(t))})
        missing = [t for t in E if t not in have]
        # a PLT on the remote from before the restart whose .out is gone (and no new PLT
        # here): it cannot be made again, so it is the user's to decide, not a hole
        orphans = [t for t in missing if t in remote_plt and stale_plt(t)
                   and t not in snap.out and t not in snap.ascii]
        missing = [t for t in missing if t not in orphans]
        plan.ctx['stale_orphans'] = orphans
        if orphans:
            plan.add('needs', f"{steps_phrase(orphans, f)}: the PLT on {conf.remote} predates the "
                              f"restart from {T} and the new run's .out is gone, so "
                              f"{'it' if len(orphans) == 1 else 'they'} cannot be posted again. "
                              f"Keep the old PLT, or run those steps again.")
        # steps the stretches say should be there, with no file anywhere
        lost = stretch_gaps(E, lo, hi, f)

        # which run, and what its output steps are
        src = (f"{snap.run_rel}/{p}.othd" if snap.live
               else f"archive/{p}{max(snap.history['othd'].archive)}.othd")
        if running:
            cut = ", up to the last step the running job has finished."
        elif pending and snap.restart_tsid is not None and hi < hi_run:
            cut = f"; it stops there because the queued job restarts from {snap.restart_tsid}."
        else:
            cut = '.'
        if E:
            plan.add('note', f"The newest run is {src} (steps {lo}–{hi_run}). Its output steps: "
                             f"{steps_text(E)}{cut}", 'post')
        plan.ctx.update(window=window, src=src, t1=E[0] if E else lo, t2=E[-1] if E else hi,
                        grid=E, have=have, missing=missing, lost=lost,
                        cut=('running' if running else 'restart' if cut.startswith(';') else None))
        n_cloud = sum(1 for t in E if on_cloud(t))
        n_here = sum(1 for t in E if local_ok(t) and not on_cloud(t))
        where = f"{n_cloud} on {conf.remote}" + (f", {n_here} only in binary/ (not uploaded yet)"
                                                 if n_here else '')
        bad_post = last_post if last_post and last_post.state in BAD_END else None
        # a post job that ended after these steps' .out were written should have
        # made their PLTs: if it did not, something is wrong -- do not repost blindly
        ended_at = _ended_at(last_post) if last_post else None
        given = snap.post_windows.get(last_post.jobid) if last_post else None
        if given is None and last_post and ended_at:
            # no "post job N started: steps a..b" line: the steps it made are the PLTs
            # written while it ran, here in binary/ or (once binary/ is emptied after the
            # upload) on the remote, so a later step was not given to it
            began = _parse_time(last_post.start)
            times = dict(snap.binary_time)
            for key, when in snap.cloud_mtime.items():
                m = re.match(rf'binary/{re.escape(p)}\.(\d+)\.plt$', key)
                if m:
                    times.setdefault(int(m.group(1)), when)
            made = [t for t, when in times.items()
                    if began is not None and began - 60 <= when <= ended_at + 120]
            if made:
                given = (min(made), max(made))
        missed = [t for t in missing if ended_at and t in snap.out_time
                  and snap.out_time[t] < ended_at
                  and (given is None or given[0] <= t <= given[1])]
        # Steps of earlier runs with .out (or ASCII PLT) here and no PLT anywhere. A restart
        # moves the window past them, so they are looked for on their own, or nothing would
        # ever post them.
        earlier = sorted(t for t in set(snap.settled) | snap.ascii
                         if 0 < t < lo and (t in snap.out or t in snap.ascii)
                         and not on_cloud(t) and not local_ok(t))
        plan.ctx['earlier_unposted'] = earlier
        earlier_jobs, newest_jobs, already = [], [], ''
        if earlier:
            tried = [t for t in earlier if ended_at and t in snap.out_time
                     and snap.out_time[t] < ended_at
                     and (given is None or given[0] <= t <= given[1])]
            if tried:
                plan.add('needs', f"Post job {last_post.jobid} ended {last_post.state} after the "
                                  f".out of steps {steps_text(tried)} (an earlier run) were "
                                  f"written, yet they have no whole PLT here or on the remote. "
                                  f"Check its log (run list log) before posting them again.")
            rest = [t for t in earlier if t not in tried]
            earlier_jobs, off = _post_jobs(rest, f, snap.ascii)
            plan.add('note', f"Earlier runs: {steps_phrase(earlier, f).lower()} "
                             f"{'has' if len(earlier) == 1 else 'have'} no PLT on {conf.remote} "
                             f"or here.", 'post')
            if off:
                plan.add('flag', f"{steps_phrase(off, f)} of an earlier run {'is' if len(off) == 1 else 'are'} "
                                 f"not on a multiple of the spacing around "
                                 f"{'it' if len(off) == 1 else 'them'}; `run post` only converts "
                                 f"multiples of its --freq. Post {'it' if len(off) == 1 else 'them'} "
                                 f"by hand.")
        if lost:
            plan.add('needs', f"{steps_phrase(lost, f)} {'has' if len(lost) == 1 else 'have'} no PLT "
                              f"and no .out anywhere ({conf.remote} or here): lost, or never "
                              f"written. {'It falls' if len(lost) == 1 else 'They fall'} inside "
                              f"the run's regular output steps"
                              + (f" ({steps_text(E)})" if E else '') + ".")
        if not E:
            if not lost:
                plan.add('note', "No post job yet: no step of the run is finished.", 'post')
        elif not missing:
            plan.add('note', f"No post job needed: all {len(E)} output steps have a PLT "
                             f"({where}). Matched by file name and size; the md5 is checked "
                             f"before anything is deleted.", 'post')
        elif missed and not bad_post:
            plan.add('needs', f"Post job {last_post.jobid} ended {last_post.state} after the .out "
                              f"of steps {steps_text(missed)} were written, yet they have no "
                              f"whole PLT here or on the remote. Check its log (run list log) "
                              f"before posting them again.")
        elif bad_post:
            broken = [t for t in E if t in snap.binary and not snap.binary[t].ok]
            detail = f" (broken: {steps_text(broken)})" if broken else ''
            plan.add('needs', f"Post job {bad_post.jobid} ended {bad_post.state}: steps "
                              f"{steps_text(missing)} have no whole PLT{detail}. Post them again "
                              f"by hand once the cause is known.")
        else:
            have_all = sorted(set(have) | set(orphans))
            prefix = E[:len(have_all)] == have_all
            if have_all and not prefix:
                plan.add('needs', f"Holes on the remote: steps {steps_text(missing)} have no PLT, "
                                  f"while later steps have one. Find out why before posting.")
            else:
                todo = [t for t in E if t >= missing[0]]
                no_input = [t for t in todo if t not in snap.settled and t not in snap.ascii]
                if no_input:
                    plan.add('needs', f"{steps_phrase(no_input, f)} {'has' if len(no_input) == 1 else 'have'} "
                                      f"no PLT on the remote and no .out here to make "
                                      f"{'one' if len(no_input) == 1 else 'them'} from.")
                else:
                    jobs, off = _post_jobs(todo, f, snap.ascii)
                    if off:
                        plan.add('needs', f"{steps_phrase(off, f)} {'is' if len(off) == 1 else 'are'} "
                                          f"not on a multiple of the spacing around "
                                          f"{'it' if len(off) == 1 else 'them'}; `run post` only "
                                          f"converts multiples of its --freq. Post "
                                          f"{'it' if len(off) == 1 else 'them'} by hand.")
                    newest_jobs = jobs
                    already = (f"; the {len(have)} before {todo[0]} have one ({where})"
                               if have else '')

        _emit_posts(plan, name, f, earlier_jobs, newest_jobs, already)
        later = [t for t in snap.out if pending and provisional(t)]
        plan.ctx['later'] = sorted(later)
        if later:
            plan.add('note', f"{steps_phrase(sorted(later), f)} "
                             f"{'is' if len(later) == 1 else 'are'} left alone: the queued job "
                             f"restarts from {snap.restart_tsid} and computes "
                             f"{'it' if len(later) == 1 else 'them'} again.",
                     'post')

    w.covered = covered


def _plt_upload(w):
    """Target plt: the binary PLTs to send."""
    snap, conf, plan = w.snap, w.conf, w.plan
    p, f, name, cloud, post_now, provisional, local_ok, stale_plt = \
        w.p, w.f, w.name, w.cloud, w.post_now, w.provisional, w.local_ok, w.stale_plt
    if cloud is None or post_now:
        return
    plts = {f"binary/{p}.{t}.plt": c.size for t, c in sorted(snap.binary.items())
            if c.ok and not provisional(t) and local_ok(t)
            and (cloud.get(f"binary/{p}.{t}.plt") != c.size or stale_plt(t))}
    plan.ctx['plt_upload'] = sorted(int(k.split('.')[-2]) for k in plts)
    if plts:
        plan.uploads.update(plts)
        up = plan.ctx['plt_upload']
        # --missing skips a file the remote holds at the same size, which would leave
        # an earlier run's PLT in place after a restart
        flag = '' if set(up) & set(plan.ctx.get('stale_plt') or []) else ' --missing'
        plan.step('plt', 'upload', 'upload-plt',
                  f"case upload plt --case {name} --t1 {up[0]} --t2 {up[-1]}{flag} "
                  f"--remote {conf.remote}", files=plts)
        plan.add('upload', f"Binary PLTs, {steps_phrase([int(k.split('.')[1]) for k in plts], f).lower()}: "
                           f"{_size_text(sum(plts.values()))}")


def _rst_upload(w):
    """Target rst: the restart sets to send."""
    snap, conf, plan = w.snap, w.conf, w.plan
    name, cloud, post_now, running, state, provisional, stale_rst, restarted, T, sent_new, rst_remote = \
        w.name, w.cloud, w.post_now, w.running, w.state, w.provisional, w.stale_rst, w.restarted, w.T, w.sent_new, w.rst_remote
    if cloud is None or post_now:
        return
    # Restart sets: the local ones (keep_rst) are insurance against a failed run; the
    # ones uploaded (upload_rst) are to resume the run in the future, so they are the
    # steps on that grid, plus the final set of a finished run. A set a queued
    # restart will compute again, or one still being written, waits.
    sets = [t for t, n in snap.rst.items() if snap.nsg and n == snap.nsg and not provisional(t)
            and not stale_rst(t) and not (running and snap.live and t >= snap.live[1])]
    due, final = [], None
    if conf.upload_rst:
        due = sorted(t for t in sets if t % conf.upload_rst == 0)
        if state == 'done' and sets and max(sets) % conf.upload_rst:
            final = max(sets)
            due.append(final)
    todo_rst, why = {}, {}
    for t in due:
        stale = {k: v for k, v in snap.rst_files.get(t, {}).items()
                 if cloud.get(k) != v or (restarted and t > T and not sent_new(k))}
        if stale:
            todo_rst[t] = stale
            total = len(snap.rst_files.get(t, {}))
            absent = sum(1 for k in stale if k not in cloud)
            why[t] = (absent, len(stale) - absent, total)       # not there, differ, of
    plan.ctx.update(rst_due=due, rst_final=final, rst_todo=todo_rst, rst_why=why)
    for t, (absent, differ, total) in sorted(why.items()):
        if differ:
            plan.add('flag', f"Restart set {t}: {differ} of {total} files on {conf.remote} differ "
                             f"in size from here, so they were probably written by an earlier "
                             f"run (before a restart computed this step again). Sending the set "
                             f"replaces them.")
    if todo_rst:
        files = {k: v for stale in todo_rst.values() for k, v in stale.items()}
        plan.uploads.update(files)
        grid_due = [t for t in sorted(todo_rst) if t != final]
        if grid_due:
            plan.step('rst', 'upload', 'upload-rst',
                      f"case upload rst --case {name} --t1 {grid_due[0]} --t2 {grid_due[-1]} "
                      f"--freq {conf.upload_rst} --missing --remote {conf.remote}",
                      files={k: v for t in grid_due for k, v in todo_rst[t].items()})
        if final in todo_rst:
            plan.step('rst', 'upload', 'upload-rst-final',
                      f"case upload rst --case {name} --t1 {final} --t2 {final} --missing "
                      f"--remote {conf.remote}", files=dict(todo_rst[final]))
        note = f", {'including' if len(todo_rst) > 1 else 'the'} final set of the finished run" \
            if final in todo_rst else ''
        plan.add('upload', f"Restart sets, {steps_phrase(sorted(todo_rst)).lower()}: "
                           f"{len(files)} files, {_size_text(sum(files.values()))}{note}")
    elif not conf.upload_rst and snap.rst:
        plan.add('note', "Restart sets are not uploaded: auto.upload_rst is not set "
                         "(auto init --upload-rst N).", 'upload')
    # a set on the upload grid that exists neither here nor on the remote
    if conf.upload_rst:
        known = sorted(set(snap.rst) | set(rst_remote))
        if len(known) >= 3:
            lost_sets = [g for g in stretch_gaps(known, known[0], known[-1], conf.upload_rst)
                         if g % conf.upload_rst == 0]
            plan.ctx['rst_lost'] = lost_sets
            if lost_sets:
                plan.add('flag', f"Restart {steps_phrase(lost_sets).lower()} "
                                 f"{'is' if len(lost_sets) == 1 else 'are'} on the upload grid "
                                 f"(every {conf.upload_rst}) but "
                                 f"{'exists' if len(lost_sets) == 1 else 'exist'} neither here "
                                 f"nor on {conf.remote}.")


def _input_upload(w):
    """Target input: the inputs and case files to send."""
    snap, conf, plan = w.snap, w.conf, w.plan
    name, cloud, post_now = w.name, w.cloud, w.post_now
    if cloud is None or post_now:
        return
    inputs = {k: v for k, v in snap.files.items()
              if not k.startswith(('othd_files/', 'oisd_files/'))
              and (cloud.get(k) != v or k in snap.content_differs)}
    plan.ctx['inputs_missing'] = inputs
    if inputs:
        plan.uploads.update(inputs)
        plan.step('input', 'upload', 'upload-inputs',
                  f"case upload --case {name} --files '{','.join(sorted(inputs))}' "
                  f"--remote {conf.remote}", files=inputs)
        plan.add('upload', f"Inputs and case files: {len(inputs)} files "
                           f"({', '.join(sorted(inputs)[:4])}{', ...' if len(inputs) > 4 else ''})")


def _broken_plts(w):
    """A binary PLT that is not whole is worth a look."""
    snap, conf, plan = w.snap, w.conf, w.plan
    p = w.p
    for t, c in sorted(snap.binary.items()):
        if not c.ok:
            plan.add('flag', f"binary/{p}.{t}.plt is broken: {c.reason}.")


def _unrecorded_copy(w, t) -> bool:
    """Step t has no PLT here and its PLT on the remote is not recorded as checked
    (no ledger entry verified by md5 or adopted)."""
    snap = w.snap
    if t in snap.binary or t in snap.ascii:
        return False
    rel = f"binary/{w.p}.{t}.plt"
    if not w.cloud or not w.cloud.get(rel):
        return False
    e = snap.ledger.get(rel)
    return not (e and e.get('verified') in ('md5', 'adopted') and e.get('md5'))


def _md5_mismatches(w):
    """A PLT whose copy on the remote has the same size and another md5: one line for all the
    steps, with which copy is the older one and the command that sends the local one again."""
    snap, conf, plan, p = w.snap, w.conf, w.plan, w.p
    steps, when = [], ''
    for rel, e in sorted(snap.ledger.items()):
        if not e.get('mismatch'):
            continue
        m = re.match(rf'binary/{re.escape(p)}\.(\d+)\.plt$', rel)
        if not m:
            plan.add('needs', f"{rel}: the copy on {conf.remote} had another md5 than this file "
                              f"when a deletion was tried ({e['mismatch']}). Find out which is "
                              f"right, then send it again.")
            continue
        steps.append(int(m.group(1)))
        when = max(when, e['mismatch'])
    steps.sort()
    if not steps:
        return
    # the copy there is the older one when it reached the remote before the .out here were
    # written (a restart wrote the step again) and the local PLT was made after them
    older, unclear = [], []
    for t in steps:
        out, there = snap.out_time.get(t), snap.cloud_mtime.get(f"binary/{p}.{t}.plt")
        here = snap.binary_time.get(t)
        (older if out and there and here and there < out <= here else unclear).append(t)
    text = (f"{steps_phrase(steps)}: the PLT on {conf.remote} has the size of the one here and "
            f"another md5 (found when a deletion was tried, {when}), so nothing is deleted on "
            f"its strength.")
    if older:
        sends = []
        for r in stretches(older):          # a short stretch is sent step by step: a range
            pieces = ([(r.first, r.last, f" --freq {r.step}")] if r.solid     # would send more
                      else [(t, t, '') for t in sorted({r.first, r.last})])
            sends += [f"case upload plt --case {snap.name} --t1 {a} --t2 {b}{fr} "
                      f"--remote {conf.remote}" for a, b, fr in pieces]
        text += (f" For {steps_text(older)} the copy on {conf.remote} reached it before the .out "
                 f"here were written and the PLT here was made after them: the copy there is the "
                 f"older one (a restart may have written the step again). To replace it, which "
                 f"cannot be undone: `{'`, `'.join(sends)}`.")
    if unclear:
        text += (f" For {steps_text(unclear)} the times do not settle which is right "
                 f"(`case check plt --case {snap.name} --remote {conf.remote}` shows them): find "
                 f"out before sending.")
    plan.add('needs', text)


def _deletions(w):
    """What may go once its copy on the cloud is checked (not carried out yet)."""
    snap, conf, plan = w.snap, w.conf, w.plan
    p, f, cloud, post_now, running, covered, provisional, local_ok, stale_rst, stale_plt, sacct_ok = \
        w.p, w.f, w.cloud, w.post_now, w.running, w.covered, w.provisional, w.local_ok, \
        w.stale_rst, w.stale_plt, w.sacct_ok
    state, reached = w.state, w.reached
    _md5_mismatches(w)

    # -- deletions, once the copies on the cloud are checked ----------------------
    # The commands and rows `auto show` prints (ascii, binary, outs, thin) are the hand
    # commands, which check every file along the chain when they run; `auto apply --delete`
    # runs the same commands (auto.md 13.27), held back as a whole while the case needs you.
    if cloud is not None and not post_now:
        gone = [t for t in covered if not provisional(t)]
        outs = [t for t in gone if t in snap.out and (not running or t in snap.settled)]
        # A PLT that is only on the remote and has no record of a check cannot stand in for a
        # .out: `case organise out` keeps it (core/chain.py). Plan no deletion on it; say how
        # to make it count. Adopting is the user's act, so auto only names the command.
        unrecorded = [t for t in outs if _unrecorded_copy(w, t)]
        if unrecorded:
            outs = [t for t in outs if t not in unrecorded]
            lo, hi = min(unrecorded), max(unrecorded)
            plan.add('needs', f".out of {steps_phrase(unrecorded, f).lower()} stay: their PLTs are "
                              f"on {conf.remote}, but nothing records that they were checked "
                              f"(put there by hand?). To make them count, without downloading: "
                              f"`case check plt --case {snap.name} --remote {conf.remote} "
                              f"--adopt --t1 {lo} --t2 {hi} --freq {f}`, then plan again.",
                     'adopt')
        ascii = [t for t in gone if t in snap.ascii]
        binary = [t for t in gone if local_ok(t)]
        hold = [i.text for i in plan.items if i.kind == 'needs'
                and not i.text.startswith('Main job')]
        hold += [f"binary/{p}.{t}.plt is broken: {c.reason}" for t, c in sorted(snap.binary.items())
                 if not c.ok]
        plan.ctx['delete_hold'] = hold
        # what `auto apply --delete` may run: the delete commands below, only when the queue
        # was read and the case does not need you
        plan.ctx['delete_allowed'] = bool(sacct_ok and not hold)
        parts = []
        if ascii:
            parts.append(f"ASCII PLTs, {steps_phrase(ascii, f).lower()}")
        if binary:
            parts.append(f"Binary PLTs, {steps_phrase(binary, f).lower()}")
        if outs:
            parts.append(f".out files, {steps_phrase(outs, f).lower()}")
        thin = []
        if conf.keep_rst and snap.rst:
            keep = set()
            if snap.restart_tsid is not None:
                keep.add(snap.restart_tsid)
            # sets above a queued restart point are the earlier run's, which the queued job
            # computes again: they are not among the newest, and not what is kept as newest
            complete = sorted(t for t, n in snap.rst.items() if snap.nsg and n == snap.nsg
                              and not stale_rst(t) and not provisional(t))
            newest_sets = complete[-conf.keep_newest_rst:]
            keep.update(newest_sets)
            plan.ctx['rst_newest_kept'] = newest_sets
            current = [t for t in snap.rst if not provisional(t)]
            if current:
                keep.add(max(current))
            if state == 'stopped' and reached:       # the set a restart would start from
                back = [t for t in complete if t <= reached]
                if back:
                    keep.add(back[-1])
            thin = [t for t in snap.rst if t % conf.keep_rst and t not in keep
                    and not provisional(t) and not stale_rst(t) and not (running and snap.live and t >= snap.live[1])]
        plan.ctx.update(del_ascii=ascii, del_binary=binary, del_out=outs, thin=thin)
        # The commands that delete, each along the chain (core/chain.py): it checks again
        # when it runs and keeps what has nothing to stand in for it. A range never spans a
        # file that is not meant to go.
        name, remote = snap.name, conf.remote
        if binary or plan.steps_of('upload-plt'):
            plan.step('plt', 'check', 'check-plt', f"case check plt --case {name} --remote {remote}",
                      note="the binary PLTs here against their copies on the remote, by md5")
        for a, b in runs_apart(ascii, []):
            plan.step('plt', 'delete', 'delete-ascii',
                      f"case organise plt ascii --case {name} --t1 {a} --t2 {b} --remote {remote}")
        for a, b in runs_apart(binary, set(snap.binary) - set(binary)):
            plan.step('plt', 'delete', 'delete-binary',
                      f"case organise plt binary --case {name} --t1 {a} --t2 {b} --remote {remote}")
        for a, b in runs_apart(outs, set(snap.out) - set(outs)):
            plan.step('output', 'delete', 'delete-out',
                      f"case organise out --case {name} --t1 {a} --t2 {b} --remote {remote}")
        if conf.keep_rst and snap.rst and thin:
            plan.step('rst', 'delete', 'thin-rst',
                      f"case organise rst --case {name} --keep-freq {conf.keep_rst} "
                      f"--keep-newest {conf.keep_newest_rst} --t1 {min(thin)} --t2 {max(thin)}")
        for part in parts:
            plan.add('delete', part)
        if conf.keep_rst and snap.rst and thin:
            plan.add('delete', f"{steps_phrase(thin, f)}: not a multiple of {conf.keep_rst}. "
                               f"The restart point and the newest set stay.", 'thin')
        if snap.rst and not conf.keep_rst:
            plan.add('note', "Not thinned: auto.keep_rst is not set (auto init --keep-rst N).",
                     'thin')


LEFTOVER_AGE = 24 * 3600        # a .partial/.deriving younger than this may be being written


def _vtu(w):
    """The .vtu files `field render` leaves in binary/ (docs/architecture/auto.md, 13.17).
    Leftovers of a killed render (.partial, .deriving) go once a day old; a cache whose
    PLT is here is rebuilt by the next render, so it goes only with auto.vtu_cache:
    delete; one whose PLT is gone cannot be rebuilt and is only reported."""
    snap, conf, plan = w.snap, w.conf, w.plan
    if not snap.vtu:
        return
    leftovers = [v for v in snap.vtu if v.leftover and v.age >= LEFTOVER_AGE]
    fresh = [v for v in snap.vtu if v.leftover and v.age < LEFTOVER_AGE]
    caches = [v for v in snap.vtu if not v.leftover and v.plt]
    orphans = [v for v in snap.vtu if not v.leftover and not v.plt]
    go = leftovers + (caches if conf.vtu_cache == 'delete' else [])
    size = lambda vs: _size_text(sum(v.size for v in vs))
    plan.ctx['vtu'] = dict(leftovers=leftovers, fresh=fresh, caches=caches, orphans=orphans)
    if go:
        plan.ctx['vtu_go'] = {v.rel: v.size for v in go}
        what = []
        if leftovers:
            what.append(f"{len(leftovers)} leftover{'s' if len(leftovers) != 1 else ''} of a "
                        f"killed render ({size(leftovers)})")
        if conf.vtu_cache == 'delete' and caches:
            what.append(f"{len(caches)} cache{'s' if len(caches) != 1 else ''} ({size(caches)})")
        plan.add('delete', f".vtu: {' and '.join(what)}; the next render converts the PLT "
                           f"again.", 'delete')
        flags = (' --age-hours 24' if conf.vtu_cache == 'delete'
                 else ' --leftovers --age-hours 24')
        plan.step('plt', 'delete', 'delete-vtu', f"case organise vtu --case {snap.name}{flags}",
                  note="leftovers a day old" + (", caches with a PLT here"
                                                if conf.vtu_cache == 'delete' else ''))
    if caches and conf.vtu_cache != 'delete':
        plan.add('note', f".vtu: {len(caches)} cache{'s' if len(caches) != 1 else ''} "
                         f"({size(caches)}) kept. Set auto.vtu_cache: delete "
                         f"(auto init --vtu-cache delete) to clear them; a render rebuilds them.",
                 'delete')
    if orphans:
        plan.add('note', f".vtu: {len(orphans)} with no PLT in binary/ ({size(orphans)}); "
                         f"they cannot be rebuilt, so they are kept.", 'delete')
    if fresh:
        plan.add('note', f".vtu: {len(fresh)} leftover{'s' if len(fresh) != 1 else ''} "
                         f"younger than a day are left: a render may be writing them.", 'delete')


def _stopped_short(w):
    """A run that stopped before its last step, with nothing queued."""
    snap, conf, plan = w.snap, w.conf, w.plan
    state, reached, last_main, stale_rst = w.state, w.reached, w.last_main, w.stale_rst
    if state in ('stopped', 'post running') and reached and snap.max_steps \
            and reached < snap.max_steps and not (last_main and last_main.state == 'FAILED'):
        sets = sorted(t for t, n in snap.rst.items() if snap.nsg and n == snap.nsg
                      and t <= reached and not stale_rst(t))
        plan.ctx['restart_from'] = sets[-1] if sets else None
        if not last_main and not sets:
            return                      # nothing known: no job history, no set to name
        ask = (f"run main restart --case {snap.name} --time {sets[-1]}" if sets
               else f"run main restart --case {snap.name} --time <tsId>")
        why = (f" (the newest complete restart set; a set cut short by the stop is not used)"
               if sets else " (no complete restart set found)")
        how = (f"main job {last_main.jobid} ended {last_main.state}" if last_main
               else "no main job in the job history")
        config = (f" restartTsId is {snap.restart_tsid} now; the command sets it."
                  if sets and snap.restart_tsid is not None and snap.restart_tsid != sets[-1] else '')
        later = (f" A post job is running: submit it after that job ends, since the main job "
                 f"archives the run directory's output first." if state == 'post running' else '')
        # while a post job runs the run is being worked on: say what to do next, do not ask
        plan.add('note' if later else 'needs',
                 f"Stopped at step {reached} of {snap.max_steps} with nothing queued "
                 f"({how}). Queue a restart with `{ask}`?{why}{config}{later}")


def _steady(w):
    """A case that reached maxTimeSteps and has nothing queued: has it settled?
    (auto.md 13.24). Only when auto.steady_var is set. Never queues anything."""
    snap, conf, plan = w.snap, w.conf, w.plan
    if not conf.steady_var or w.state != 'done':
        return
    from .steady import judge
    got = judge(snap.dir, conf.steady_var, conf.steady_last, tol=conf.steady_tol,
                mean_tol=conf.steady_mean_tol, min_cycles=conf.steady_min_cycles, blocks=4)
    var, span = conf.steady_var, f"the last {conf.steady_last} steps"
    if got.verdict == 'steady':
        plan.add('note', f"{var} is steady over {span} (steps {got.first} to {got.last_step}, "
                         f"{got.cycles} cycles).", 'steady')
        return
    if not got.verdict:
        plan.add('needs', f"The steady check of {var} could not be made: "
                          f"{'; '.join(got.reasons)}.", 'steady')
        return
    sets = sorted(t for t, n in snap.rst.items() if snap.nsg and n == snap.nsg
                  and t <= (w.reached or 0) and not w.stale_rst(t))
    more = (snap.max_steps or 0) + conf.steady_last
    restart = f"run main restart --case {snap.name} --time {sets[-1] if sets else '<tsId>'}"
    why = '; '.join(got.reasons) or got.verdict
    plan.add('needs', f"{var} is {got.verdict} over {span} ({why}). To run longer: "
                      f"`def time maxTime --case {snap.name} --value {more}`, then `{restart}`.",
             'steady')


def _double_main(plan, main_now):
    """Two main jobs of one case write the same history and restart files. Two
    running is certain; a queued one beside a running one may be chained with
    --dependency (the queue read here does not show it), so that is a note.
    auto never submits a main job, so this only tells the user."""
    if len(main_now) < 2:
        return
    ids = ', '.join(f"{j.jobid} ({j.state})" for j in main_now)
    running = [j for j in main_now if j.state in RUNNING]
    if len(running) >= 2:
        plan.add('needs', f"{len(running)} main jobs run in this case at once: {ids}. They write the "
                          f"same .othd/.oisd, restart and PLT files and mix them. Cancel one with "
                          f"`scancel <id>`, then check the history with "
                          f"`case organise history clean --case {plan.name} --dry-run`.")
    else:
        plan.add('note', f"{len(main_now)} main jobs of this case are in the queue: {ids}. If the "
                         f"later one is not chained with --dependency, cancel it (`scancel <id>`): "
                         f"two jobs mix the history files.")


def decide(snap: CaseSnapshot, conf, cloud_ok: bool, sacct_ok: bool) -> CasePlan:
    if snap.error:
        plan = CasePlan(snap.name, 'skipped')
        plan.add('needs', f"Skipped: {snap.error}.")
        return plan

    p, f, name = snap.problem, snap.out_freq, snap.name
    main_now = snap.active('main')
    post_now = snap.active('post')
    running = any(j.state in RUNNING for j in main_now)
    pending = bool(main_now) and not running
    last_main, last_post = snap.last_ended('main'), snap.last_ended('post')
    reached = max([r[1] for r in (snap.live, snap.archive_range) if r] or [0]) or None
    if any(j.state in RUNNING for j in snap.active('main')) and snap.live:
        reached = snap.live[1]          # a running job is at its own .othd, not at an earlier run's end
    has_history = bool(snap.live) or any(h.any for h in snap.history.values())

    state = ('running' if running else 'queued' if pending else 'post running' if post_now
             else 'done' if reached and snap.max_steps and reached >= snap.max_steps
             else 'stopped' if has_history or last_main else 'new')
    plan = CasePlan(name, state)
    if reached:
        of = (f" of {snap.max_steps} ({100 * reached // snap.max_steps}%)"
              if snap.max_steps else '')
        plan.facts.append(f"reached step {reached}{of}")
    for job in main_now + post_now:
        resume = (f", restarts from {snap.restart_tsid}"
                  if job.kind == 'main' and job.pending and snap.restart_tsid is not None else '')
        plan.facts.append(f"{job.kind} job {job.jobid} {job.state.lower()}{resume}")
    _double_main(plan, main_now)
    cloud = snap.cloud if cloud_ok else None
    rst_remote = {}                              # restart set step -> parts on the remote
    if cloud is not None:
        rst_pat = re.compile(rf'^{re.escape(snap.run_rel)}/{re.escape(snap.problem)}'
                             rf'\.(\d+)_\d+\.rst$')
        for key in cloud:
            m = rst_pat.match(key)
            if m:
                rst_remote[int(m.group(1))] = rst_remote.get(int(m.group(1)), 0) + 1
    plan.ctx['rst_remote'] = rst_remote
    plan.ctx.update(running=running, pending=pending, main_now=main_now, post_now=post_now,
                    last_main=last_main, last_post=last_post, reached=reached,
                    cloud=cloud, remote=conf.remote)

    w = _Work(snap, conf, plan, sacct_ok)
    w.p, w.f, w.name, w.state, w.reached = p, f, name, state, reached
    w.main_now, w.post_now, w.running, w.pending = main_now, post_now, running, pending
    w.last_main, w.last_post, w.has_history = last_main, last_post, has_history
    w.cloud, w.rst_remote = cloud, rst_remote
    for part in (_flags, _folder_rule, _history, _restart_view, _post, _plt_upload,
                 _rst_upload, _input_upload, _broken_plts, _deletions, _vtu, _stopped_short, _steady):
        part(w)
    return plan

