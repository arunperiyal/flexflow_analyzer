"""auto apply: carry out what `auto show` lists -- organise the history, upload
(checked), delete what has a checked copy (only when asked), submit a post job.

    auto apply <target> [--case NAME] --remote NAME [--delete] [--dry-run] [--yes]

    target: history | plt | output | input | rst | all. Each runs the steps
    `auto show` lists for that part of the case (plan.steps, filtered by
    their target), in the order below. With no target nothing is done and the
    targets are listed. The check and delete steps (`case check plt --remote`,
    `case organise ...`) are listed as not run by apply. --delete (or --only
    delete) adds the delete stage, after the upload: it runs the `case
    organise ...` commands of the plan (the ones `auto show` lists), which
    keep every file with nothing to stand in for it (auto.md 13.27); a dry
    run of each makes the question's totals.

For each case, in this order, with the plan made again from the files and the
queue right before each step (so a step runs on what is there now, not on what
was there when the run started):

    history   case organise history update clean compile
    upload    the files the plan lists, to <remote>/<case>/..., each checked
    delete    --delete or --only delete: the plan's `case organise ...` commands, run in
              order after the one question (auto.md 13.27)
    post      `run post` for the first stretch of steps with no PLT yet

A step that fails stops that case (the steps after it depend on it); the other
cases go on. Everything is written to <folder>/auto_logs/auto_<time>.log.
"""

from contextlib import ExitStack
from pathlib import Path

from rich.console import Console
from rich.markup import escape

from .show import _collect, _size_text_of

TARGETS = (('history', 'organise and upload the history'),
           ('plt', 'post jobs and binary PLT uploads'),
           ('output', '.out files'),
           ('input', 'inputs and case files'),
           ('rst', 'restart sets'),
           ('all', 'every target above, in `auto show` order'))
NOT_RUN = ('check', 'delete')       # step kinds `apply` does not run (delete: only with --delete)
DELETE_OF = {'plt': ('ascii', 'binary', 'vtu'), 'output': ('out',), 'rst': ('rst',)}   # target -> ctx['delete'] keys


def split_target(args):
    """(target, case): `auto apply plt [--case NAME]`. The target is the one word;
    the case is `--case NAME`, else the `use case:` one. A word that is not a target is
    refused (the old form took the case there). A --only with no target is the old way
    to say `all`."""
    names = [t for t, _ in TARGETS]
    target, case = getattr(args, 'target', None), getattr(args, 'case', None)
    if target is not None and target not in names:
        raise ValueError(f"'{target}' is not a target ({', '.join(names)}); the case is a "
                         f"flag now: --case {target}")
    if target is None and getattr(args, 'only', None):
        target = 'all'
    return target, case


def for_target(plan, target):
    """The plan with only the steps of this target (`all`: every step), and of the delete
    stage's files only those the target covers."""
    import dataclasses
    if target in (None, 'all'):
        return plan
    keys = DELETE_OF.get(target, ())
    ctx = dict(plan.ctx)
    ctx['delete'] = {k: v for k, v in (plan.ctx.get('delete') or {}).items() if k in keys}
    return dataclasses.replace(plan, steps=[s for s in plan.steps if s.target == target], ctx=ctx)
def run_files_only(plan):
    """The plan with the delete stage cut down to what a run writes: ASCII and binary
    PLTs and .out, each only once the step's binary PLT has a verified copy on the
    remote, and the thinned .rst. No .vtu is deleted (`--delete-run-files`)."""
    import dataclasses
    steps = []
    for step in plan.steps:
        if step.kind == 'delete' and step.key in ('delete-ascii', 'delete-out'):
            # binary needs the remote copy as it is; these two would take a local PLT
            step = dataclasses.replace(step, command=step.command + ' --on-remote')
        elif step.kind == 'delete' and step.key not in ('delete-binary', 'thin-rst'):
            continue
        steps.append(step)
    return dataclasses.replace(plan, steps=steps)


KINDS = ('history', 'upload', 'delete', 'post')
MARK = {'history': '↻', 'upload': '↑', 'delete': '✗', 'post': '▶', 'later': '·'}


def _kinds(args):
    from src.core.auto.conf import AutoConfError
    if getattr(args, 'delete_run_files', False):
        args.delete = True
    raw = getattr(args, 'only', None)
    if not raw:
        # deleting is never part of a plain apply: it is asked for
        return set(KINDS) if getattr(args, 'delete', False) else set(KINDS) - {'delete'}
    wanted = {w.strip().lower() for w in raw.split(',') if w.strip()}
    unknown = wanted - set(KINDS)
    if unknown:
        raise AutoConfError(f"--only for apply: unknown {', '.join(sorted(unknown))} "
                            f"(history, upload, delete, post)")
    if getattr(args, 'delete', False):
        wanted.add('delete')
    return wanted


def _delete_words(files, size, sets, rst_size, remote, vtu=0, vtu_size=0):
    """'up to 12 files (1.2 GB) with a checked copy and 3 restart sets (2 KB) with none'."""
    parts = []
    if files:
        parts.append(f"{files} file{'s' if files != 1 else ''} ({_size_text_of({'x': size})}) "
                     f"whose copies{' on ' + remote if remote else ''} pass the md5 check")
    if sets:
        parts.append(f"{sets} restart set{'s' if sets != 1 else ''} "
                     f"({_size_text_of({'x': rst_size})}) that "
                     f"{'has' if sets == 1 else 'have'} no copy (off the keep_rst grid)")
    if vtu:
        parts.append(f"{vtu} .vtu file{'s' if vtu != 1 else ''} ({_size_text_of({'x': vtu_size})}) "
                     f"a render makes again")
    return 'up to ' + ' and '.join(parts) if files else ' and '.join(parts)


def delete_totals(plan):
    """What the plan would delete: (files with a copy, their bytes, restart sets, their bytes,
    .vtu files, their bytes)."""
    import re
    d = plan.ctx.get('delete') or {}
    copy = {**d.get('ascii', {}), **d.get('binary', {}), **d.get('out', {})}
    sets = {re.search(r'\.(\d+)_\d+\.rst$', r).group(1) for r in d.get('rst', {})}
    vtu = d.get('vtu', {})
    return len(copy), sum(copy.values()), len(sets), sum(d.get('rst', {}).values()), \
        len(vtu), sum(vtu.values())


def _delete_breakdown(plan):
    """What the dry runs of the delete commands listed, by kind of file."""
    import re
    from src.core.auto.decide import _size_text, steps_phrase
    d = plan.ctx.get('delete') or {}
    lines = []
    for key, label in (('ascii', 'ASCII PLTs'), ('binary', 'binary PLTs'), ('out', '.out files'),
                       ('vtu', '.vtu files'), ('rst', 'restart sets')):
        files = d.get(key)
        if not files:
            continue
        steps = sorted({int(m.group(1)) for rel in files
                        for m in [re.search(r'\.(\d+)(?:\.\w+)*?(?:_\d+)?\.(?:plt|out|rst|vtu)$', rel)] if m})
        where = f", {steps_phrase(steps).lower()}" if steps else ''
        tail = ": no copy, off the keep_rst grid" if key == 'rst' else ''
        n = len(files) if key != 'rst' else len(steps)
        what = f"{n} {'sets' if key == 'rst' else 'files'}"
        lines.append(f"{label}{where}: {what}, {_size_text(sum(files.values()))}{tail}")
    if plan.ctx.get('delete_hold'):
        lines.append("nothing is deleted while the case needs you (auto show)")
    return lines


def _upload_breakdown(plan):
    """The files of the plan's upload steps by what they are: [text], largest groups first."""
    import re
    from src.core.auto.decide import _size_text, steps_text
    groups = {}                                  # label -> [files, bytes]
    sets = {}                                    # restart step -> [files, bytes]
    live = {rel for step in plan.steps_of('live') for rel in step.files}
    sending = plan.to_send()
    for rel, size in sending.items():
        m = re.search(r'\.(\d+)_\d+\.rst$', rel)
        if m:
            entry = sets.setdefault(int(m.group(1)), [0, 0])
        else:
            if rel in live:
                label = 'live history copy'
            elif rel.startswith(('othd_files/', 'oisd_files/')):
                label = 'history files'
            elif rel.startswith('binary/'):
                label = 'binary PLTs'
            else:
                label = 'inputs and case files'
            entry = groups.setdefault(label, [0, 0])
        entry[0] += 1
        entry[1] += size
    lines = []
    if sets:
        why = plan.ctx.get('rst_why') or {}
        replaced = sorted(t for t, (_, differ, _) in why.items() if differ)
        lines.append((sum(v[1] for v in sets.values()),
                      f"restart sets {steps_text(sorted(sets))}: {sum(v[0] for v in sets.values())} "
                      f"files, {_size_text(sum(v[1] for v in sets.values()))}"
                      + (f"; set {', '.join(map(str, replaced))} replaces files on the remote that "
                         f"differ in size" if replaced else '')))
    old = set(plan.ctx.get('stale_plt') or [])
    replaced_plt = sorted({int(m.group(1)) for rel in sending
                           if rel.startswith('binary/') and (m := re.search(r'\.(\d+)\.plt$', rel))
                           and int(m.group(1)) in old})
    for label, (n, size) in groups.items():
        extra = ''
        if label == 'binary PLTs' and replaced_plt:
            extra = (f"; replaces {len(replaced_plt)} on the remote "
                     f"({steps_text(replaced_plt)}, from before the restart)")
        lines.append((size, f"{label}: {n} files, {_size_text(size)}{extra}"))
    return [text for _, text in sorted(lines, key=lambda x: -x[0])]


def _intended(plan, only):
    """What the plan's steps have apply do, in order: [(kind, text)]; a 'detail'
    line belongs to the one before it. The same steps `auto show` lists
    (plan.steps): the history step, the upload steps as one transfer, the
    first post step."""
    out = []
    if 'history' in only:
        for step in plan.due('history'):
            out.append(('history', step.command.replace(" --case " + plan.name, "", 1)
                                                .replace("case organise history ",
                                                         "organise history ", 1)))
    sending = plan.to_send()
    if 'upload' in only and sending:
        out.append(('upload', f"{len(sending)} files, {_size_text_of(sending)}"))
        out += [('detail', line) for line in _upload_breakdown(plan)]
    if 'delete' in only:
        n, size, sets, rst_size, vtu, vtu_size = delete_totals(plan)
        if n or sets or vtu:
            out.append(('delete', _delete_words(n, size, sets, rst_size, '', vtu, vtu_size)))
            out += [('detail', line) for line in _delete_breakdown(plan)]
        elif plan.ctx.get('delete_hold'):
            out.append(('detail', "delete: held back, the case needs you (auto show)"))
    if 'post' in only and plan.due('post'):
        a, b, d, mode = plan.post_jobs[0]
        waiting = len(plan.steps_of('post')) - 1
        more = f" (+{waiting} more after it)" if waiting else ''
        out.append(('post', f"run post {mode} --t1 {a} --t2 {b} --freq {d}{more}"))
    for step in plan.steps:
        if step.kind in NOT_RUN and {'history', 'upload', 'post'} <= set(only) \
                and not (step.kind == 'delete' and 'delete' in only):
            out.append(('later', f"{step.command}   (not run by apply"
                                 f"{'; add --delete' if step.kind == 'delete' else ''})"))
    return out


def _delete_by_commands(plan, folder, say):
    """The delete stage: the plan's `case organise ...` commands, run in order (auto.md 13.27)."""
    from src.core.auto import organise_run
    from src.core.auto.executor import Step
    ran = organise_run.run_all(plan_for_delete(plan), folder, say)
    kinds = {}
    freed = 0
    for one, step in zip(ran, organise_run.delete_steps(plan)):
        kinds[organise_run.KIND_OF[step.key]] = kinds.get(organise_run.KIND_OF[step.key], 0) + len(one.files)
        freed += sum(one.files.values())
    import re
    sets = {m.group(1) for one, step in zip(ran, organise_run.delete_steps(plan))
            if organise_run.KIND_OF[step.key] == 'rst'
            for rel in one.files for m in [re.search(r'\.(\d+)_\d+\.rst$', rel)] if m}
    kinds['rst'] = len(sets)
    words = {'ascii': 'ASCII PLT', 'binary': 'binary PLT', 'out': '.out', 'rst': 'restart set',
             'vtu': '.vtu'}
    parts = [f"{n} {words[k]}" + ('s' if n != 1 and k == 'rst' else '')
             for k, n in kinds.items() if n]
    text = f"deleted {', '.join(parts) if parts else 'nothing'}; {_size_text_of({'x': freed})} freed"
    bad = [o for o in ran if not o.ok]
    if bad:
        return Step('delete', False, text + f"; {bad[0].command} did not finish",
                    '\n'.join(bad[0].output.strip().splitlines()[-6:]))
    return Step('delete', True, text)


def plan_for_delete(plan):
    return plan


def _run_case(case_dir, remote, only, target, clouds, ledgers, log, console,
              narrow=lambda plan: plan):
    """The steps taken for one case: [Step]."""
    from src.commands.auto.show import gather
    from src.core.auto import executor, organise_run
    steps = []
    name = Path(case_dir).name
    for kind in KINDS:
        if kind not in only:
            continue
        results, confs, problems = gather([case_dir], remote, clouds)
        if not results:
            for problem in problems:
                log.line(name, 'problem', problem)
            console.print(f"  [bold red]![/bold red] {escape(problems[0] if problems else 'nothing read')}")
            break
        snap, plan = results[0]
        plan = narrow(for_target(plan, target))
        conf = confs[Path(case_dir).parent]
        if kind == 'history' and plan.due('history'):
            step = executor.do_history(snap, plan)
        elif kind == 'upload' and plan.to_send():
            cloud = clouds.get((conf.remote, conf.path))
            if cloud is None:
                continue
            step = executor.do_upload(snap, plan, conf, cloud, ledgers[Path(case_dir).parent],
                                      lambda text: (log.line(name, 'upload', text),
                                                    console.print(f"    [dim]{escape(text)}[/dim]")))
        elif kind == 'delete' and organise_run.delete_steps(plan):
            step = _delete_by_commands(plan, Path(case_dir).parent,
                                       lambda text: (log.line(name, 'delete', text),
                                                     console.print(f"    [dim]{escape(text)}[/dim]")))
        elif kind == 'post' and plan.due('post'):
            step = executor.do_post(snap, plan, conf)
        else:
            continue
        steps.append(step)
        log.line(name, step.kind, ('ok: ' if step.ok else 'FAILED: ') + step.text)
        if step.detail:
            log.line(name, step.kind, step.detail)
        if step.ok:
            console.print(f"  [green]{MARK[step.kind]}[/green] {escape(step.text)}")
        else:
            console.print(f"  [bold red]✗ {step.kind}:[/bold red] {escape(step.text)}")
            for line in step.detail.splitlines()[:6]:
                console.print(f"      [red]{escape(line)}[/red]")
            break
    return steps


def report_watched(results, confs, clouds, failed, console, log=None):
    """status_report.txt of each watched case, in the case and on the remote. It is a
    report: whatever goes wrong is said and nothing else is affected."""
    from src.core.auto import status_report
    for snap, plan in results:
        if not status_report.is_watched(snap.dir):
            continue
        try:
            path = status_report.write(
                snap.dir, status_report.build(snap, plan, failed.get(snap.name, [])))
            conf = confs[Path(snap.dir).parent]
            cloud = clouds.get((conf.remote, conf.path))
            if cloud is None:
                why = "no remote"
            else:
                got = cloud.put(path, snap.name, path.name)
                why = None if got.ok else got.detail
        except Exception as e:
            why = f"{type(e).__name__}: {e}"
        text = f"{path.name} written" if why is None else f"status report not sent: {why}"
        console.print(f"  [dim]{escape(snap.name)}: {escape(text)}[/dim]")
        if log:
            log.line(snap.name, 'report', text)


def execute_apply(args) -> int:
    from src.commands.auto.show import gather
    from src.core.auto import status_report
    from src.core.auto.conf import AutoConfError
    from src.core.transfer.ledger import Ledger
    from src.core.auto.runlog import AutoLockError, FolderLock, RunLog

    console = Console()
    try:
        only = _kinds(args)
        target, case = split_target(args)
    except (AutoConfError, ValueError) as e:
        console.print(f"[red]Error:[/red] {escape(str(e))}")
        return 2
    if target is None:
        console.print("[bold]auto apply[/bold] needs a target; nothing was done.")
        for name, what in TARGETS:
            console.print(f"  [cyan]{name:<8}[/cyan] {what}")
        console.print("[dim]e.g. `auto apply plt --case BR0SG0U1P0 --dry-run`; `auto show` lists the steps.[/dim]")
        return 0
    args.case = case
    narrow = run_files_only if getattr(args, 'delete_run_files', False) else (lambda plan: plan)
    got = _collect(args)
    if isinstance(got, int):
        return got
    first, confs, problems = got
    remote = getattr(args, 'remote', None)
    case_dirs = [snap.dir for snap, _ in first]
    for problem in problems:
        console.print(f"[bold red]![/bold red] {escape(problem)}")
    if not first:
        console.print("[red]Nothing was done.[/red]")
        return 1

    # what would be done. What would be deleted is what the plan's delete commands report
    # on a dry run of each (auto.md 13.27): the commands decide, apply does not decide again
    if 'delete' in only:
        from src.core.auto import organise_run
        for snap, plan in first:
            plan.ctx['delete'] = organise_run.listed(narrow(for_target(plan, target)),
                                                      Path(snap.dir).parent)
    todo = [(snap, plan, _intended(narrow(for_target(plan, target)), only))
            for snap, plan in first]
    todo = [t for t in todo if any(kind not in ('detail', 'later') for kind, _ in t[2])]
    console.print()
    console.rule(f"[bold]auto apply {target}[/bold]  [dim]{escape(remote or '')}[/dim]", style='cyan')
    if not todo:
        console.print("  [green]✓[/green] nothing to do"
                      + (f" ({sum(p.needs_you for _, p in first)} need you: `auto show`)"
                         if any(p.needs_you for _, p in first) else ''))
        watched = [d for d in case_dirs if status_report.is_watched(d)]
        if watched and not getattr(args, 'dry_run', False):
            clouds = {}
            try:
                results, found, _ = gather(watched, remote, clouds)
                report_watched(results, found, clouds, {}, console)
            finally:
                for cloud in clouds.values():
                    if cloud is not None:
                        cloud.close()
        console.rule(style='cyan')
        return 0
    for snap, plan, items in todo:
        console.print(f"  [bold cyan]{escape(snap.name)}[/bold cyan]")
        for kind, text in items:
            if kind == 'detail':
                console.print(f"        [dim]{escape(text)}[/dim]")
            else:
                console.print(f"    {MARK[kind]} {escape(text)}")
    if getattr(args, 'dry_run', False):
        console.print("[dim]--dry-run: nothing was done."
                      + (" What would be deleted is what a dry run of each `case organise` "
                         "command lists." if 'delete' in only else '') + "[/dim]")
        console.rule(style='cyan')
        return 0
    if not getattr(args, 'yes', False):
        question = f"Do this for {len(todo)} case(s)? Nothing is deleted. [y/N] "
        if 'delete' in only:
            files = size = sets = rst_size = vtu = vtu_size = 0
            for _, plan, _ in todo:
                a, b, c, d, e, f = delete_totals(plan)
                files, size, sets, rst_size = files + a, size + b, sets + c, rst_size + d
                vtu, vtu_size = vtu + e, vtu_size + f
            if files or sets or vtu:
                question = (f"Do this for {len(todo)} case(s)? This DELETES "
                            f"{_delete_words(files, size, sets, rst_size, remote, vtu, vtu_size)}. [y/N] ")
        try:
            answer = input(question)
        except EOFError:
            answer = ''
        if answer.strip().lower() not in ('y', 'yes'):
            console.print("[yellow]Cancelled; nothing was done.[/yellow]")
            return 1

    folders = sorted({Path(d).parent for d in case_dirs})
    clouds, failures, failed = {}, 0, {}
    with ExitStack() as stack:
        try:
            for folder in folders:
                stack.enter_context(FolderLock(folder))
        except AutoLockError as e:
            console.print(f"[red]Error:[/red] {escape(str(e))}")
            return 1
        log = RunLog(folders[0])
        stack.callback(log.close)
        ledgers = {folder: Ledger(folder) for folder in folders}
        log.line('', 'start', f"auto apply {target} --remote {remote} --only {','.join(sorted(only))} "
                              f"for {len(todo)} case(s)")
        try:
            for snap, _, _ in todo:
                console.print()
                console.rule(f"[bold cyan]{escape(snap.name)}[/bold cyan]", align='left',
                             style='grey50')
                steps = _run_case(snap.dir, remote, only, target, clouds, ledgers, log, console,
                                  narrow)
                failed[snap.name] = [f"{s.kind}: {s.text}" for s in steps if not s.ok]
                failures += len(failed[snap.name])
            # what is left
            results, confs, _ = gather(case_dirs, remote, clouds)
            report_watched(results, confs, clouds, failed, console, log)
        finally:
            for cloud in clouds.values():
                if cloud is not None:
                    cloud.close()
        left = sum(plan.needs_you for _, plan in results)
        log.line('', 'end', f"{failures} step(s) failed; {left} case(s) need you")
        console.print()
        console.rule("[bold]done[/bold]", style='cyan')
        console.print((f"[bold red]{failures} step(s) failed[/bold red] · " if failures
                       else "[green]no step failed[/green] · ")
                      + (f"[bold red]{left} case(s) need you[/bold red] (`auto show`)" if left
                         else "[green]none needs you[/green]"))
        console.print(f"[dim]Log: {escape(str(log.path))}[/dim]")
        console.rule(style='cyan')
        console.print()
    return 1 if failures else 0
