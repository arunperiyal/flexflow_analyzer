"""
Shared plumbing for `data show`, `data table` and `data stats`.

The three differ in what they print, not in what they read: the same case, the
same othd/oisd files, the same --var / --t1 / --t2 / --node selection. Keeping
that in one place is what lets `data table --var vel_y` and `data stats --var
vel_y` mean the same selection rather than two similar ones.
"""

import copy
import os
import re
import sys
from pathlib import Path

import numpy as np

from ...core.readers import series
from ...utils.colors import Colors

KINDS = ("othd", "oisd")

# Short names. A solver writes camelCase names that are precise and long, and
# `--var aveTurbYPSrf` is not a thing anyone wants to type twice.
#
# The known vocabulary is spelled out rather than derived, because the useful
# short name is not always the mechanical one: aleDisp is the body's motion and
# earns the single letter `d`, while `vel` is the fluid velocity and `aleVel`
# the body's, so the pair cannot both be `v`. Anything not listed falls back to
# camelCase initials, so a run that writes something new still gets one.
SHORT_NAMES = {
    # othd -- per-node history
    "aleDisp": "d", "aleVel": "v", "vel": "u", "pres": "p",
    "eddy": "ed", "orderPar": "op",
    # oisd -- surface output
    "totTrac": "tt", "totMoment": "tm", "totMomFlux": "tmf",
    "totMassFlux": "tmass", "totArea": "ta", "totPower": "tp",
    "aveVel": "av", "avePres": "ap", "aveEddy": "ae", "aveDens": "ad",
    "aveTotPres": "atp", "aveTurbYPSrf": "ay",
    "aveAleDisp": "aad", "aveAleVel": "aav",
}
COMPONENT_LETTERS = {"x": 0, "y": 1, "z": 2}

_CAMEL = re.compile(r"[A-Z]?[a-z0-9]+")


def _derive_short(name):
    """camelCase initials, for a variable not in the table above."""
    parts = _CAMEL.findall(name)
    return "".join(part[0].lower() for part in parts) if parts else None


def short_names(variables):
    """{short name: variable} for one group's variables.

    A short name is dropped rather than guessed at when it would collide with
    another variable's real name or with another short name: two things
    answering to `tmf` is worse than typing one of them out.
    """
    real = {name.lower() for name in variables}
    candidates = {}
    for name in variables:
        short = SHORT_NAMES.get(name) or _derive_short(name)
        if not short or short.lower() in real:
            continue
        candidates.setdefault(short.lower(), []).append(name)
    return {short: names[0] for short, names in candidates.items()
            if len(names) == 1}


def alias_of(name, info, shorts):
    """The short form of a variable's columns, for a listing."""
    for short, full in shorts.items():
        if full == name:
            if info.ncomp == 1:
                return short
            return ", ".join(short + letter for letter in COMPONENT_LETTERS)
    return None


def no_case(args, logger, print_help, considered):
    """Nothing to work on. Say why, when a case was clearly meant.

    Falling back to the help is right for someone typing the command bare, but
    it reads as "your flags were wrong" to someone who passed --var and simply
    has no case set -- which is the same screen for two different problems.
    """
    asked = [f for f in considered if getattr(args, f, None) not in (None, False)]
    if asked:
        logger.error("no case to read: name one, or set it with "
                     "`use case:NAME`.\n"
                     "        (--" + ", --".join(asked) + " was given, so the "
                     "case is the only thing missing.)")
        print()
    print_help()


def resolve_case(case_arg, logger):
    """The case directory, or exit with a sentence about why not."""
    if not case_arg:
        return None
    case_dir = Path(case_arg)
    if not case_dir.is_dir():
        logger.error(f"Case directory not found: {case_dir}")
        sys.exit(1)
    return case_dir


def for_each_case(args, logger, run_one):
    """Run `run_one(case_dir, args)` for args.case, or once per case in the
    .cases.yml registry when args.case is '*' -- as `field render *` and
    `case out *` do.

    `run_one` does the actual work for one case and reports its own failure by
    raising SystemExit, exactly as it would for a single case. In single-case
    mode that propagates unchanged; in wildcard mode it is caught so one bad
    case is reported and stepped over rather than stopping the batch, and a
    tally is printed at the end.

    A --output path is namespaced per case (stats.csv -> stats_CS4SG1U1.csv)
    so a batch does not have every case silently overwrite the last one's file
    -- `data show` has no --output and is unaffected.
    """
    from ..case_iteration import is_wildcard_case, load_cases_from_directory

    if not is_wildcard_case(getattr(args, "case", None)):
        run_one(resolve_case(args.case, logger), args)
        return

    cases = load_cases_from_directory(Path.cwd())
    if not cases:
        logger.error(f"`*` reads every case in the .cases.yml registry, and there "
                     f"is none in {Path.cwd()}.\n"
                     f"        Build one with `case add`, or name a case "
                     f"directly.")
        sys.exit(1)

    output = getattr(args, "output", None)
    done, skipped = [], []
    for i, entry in enumerate(cases, 1):
        name = entry.get("name", "?")
        path = Path(entry.get("path", ""))
        print(f"\n{'=' * 70}\n  [{i}/{len(cases)}] {name}\n{'=' * 70}", flush=True)
        if not path.is_dir():
            logger.warning(f"case directory not found: {path} -- skipping")
            skipped.append((name, "no such directory"))
            report = getattr(args, "_report", None)
            if report:
                report.case(path, error="no such directory")
            continue
        case_args = copy.copy(args)
        # A bare --output already lands in each case's own data_tables/.
        if isinstance(output, str):
            stem, ext = os.path.splitext(output)
            case_args.output = f"{stem}_{name}{ext}"
        try:
            run_one(path, case_args)
            done.append(name)
        except SystemExit:
            # The error is already on screen; the only decision left here is
            # to carry on to the next case.
            skipped.append((name, "see the error above"))

    print(f"\n{'=' * 70}")
    print(f"read {len(done)}/{len(cases)} case{'' if len(cases) == 1 else 's'}")
    for name, why in skipped:
        logger.warning(f"  skipped {name}: {why}")
    if not done:
        sys.exit(1)


_TRIMMED = []   # temporary copies of run-directory files, removed at exit


def _whole_steps(path, logger=None):
    """`path`, or when a job still writing it left the last step half written,
    a temporary copy without that step. ValueError if the file is broken or
    holds no whole step."""
    import tempfile
    from pathlib import Path
    from ..case.organise_impl.history import check_file, scan_blocks
    path = Path(path)
    check = check_file(path)
    if check['problems']:
        raise ValueError(f"{path.name}: {'; '.join(check['problems'])}")
    if not check['cut']:
        return path
    header, blocks = scan_blocks(path)
    if len(blocks) < 2:
        raise ValueError(f"{path.name} has no whole step yet")
    if logger is not None:
        logger.warning(f"{path.name}: the last step is still being written -- left out")
    tmp = tempfile.TemporaryDirectory(prefix='ff_run_')
    _TRIMMED.append(tmp)
    out = Path(tmp.name) / path.name
    with open(path, 'rb') as src, open(out, 'wb') as dst:
        dst.write(header)
        for _, start, end in blocks[:-1]:
            src.seek(start)
            dst.write(src.read(end - start))
    return out


def run_files(case_dir, kind, logger=None):
    """The `kind` (othd/oisd) files in the case's run directory (`dir:` of
    simflow.config), the file a job is writing now, in name order. A last step
    still being written is left out. ValueError if there is no run directory."""
    from ...core.simflow_config import SimflowConfig
    run_dir = SimflowConfig.find(case_dir).run_dir(case_dir)
    if run_dir is None or not run_dir.is_dir():
        raise ValueError(f"no run directory for {case_dir} (`dir:` in simflow.config)")
    return [_whole_steps(p, logger) for p in sorted(run_dir.glob(f'*.{kind}'))]


def find_files(case_dir, kind, archive=None, run=False, logger=None):
    """The othd or oisd files of a case's history, in run order (riser2 before
    riser10): the compiled file while it is up to date, else every run in
    archive/ and cleaned/ (core/history.py, as the other readers take them).
    `archive` ('all', or '1,3-4' as `plot --archive` takes it) reads those
    archive/ runs instead; ValueError if archive/ lacks one. `run` reads the
    run directory's files instead (what a job is writing now)."""
    from ...core import history
    if run:
        return [str(p) for p in run_files(case_dir, kind, logger)]
    if archive is not None:
        numbers = None if str(archive).strip().lower() == 'all' else history.parse_runs(archive)
        return [str(p) for p in history.pick_archived(
            case_dir, kind, history.problem_of(case_dir), numbers)]
    return [str(p) for p in history.read_files(case_dir, kind)]


def out_freq(case_dir):
    """The plt output frequency from simflow.config, or None."""
    try:
        from ...core.simflow_config import SimflowConfig
        return SimflowConfig.find(case_dir).out_freq
    except Exception:
        return None


def scan_kinds(case_dir, kinds, logger, archive=None, run=False):
    """Scan the requested kinds. Returns {kind: SeriesMeta} for those present.
    With `archive` (see find_files) only those archive/ runs are read, with
    `run` the run directory's files; a kind lacking them is left out, and is
    an error only when no kind has them."""
    metas = {}
    refused = []
    for kind in kinds:
        try:
            paths = find_files(case_dir, kind, archive, run, logger)
        except ValueError as exc:
            refused.append(str(exc))
            continue
        if not paths:
            continue
        try:
            metas[kind] = series.scan(paths)
        except Exception as exc:
            logger.error(f"Could not read the {kind} files: {exc}")
            sys.exit(1)
    if not metas and refused:
        logger.error(refused[0])
        sys.exit(1)
    if not metas and run:
        logger.error(f"no {' or '.join(kinds)} files in the run directory of {case_dir}")
        sys.exit(1)
    return metas


def which_kinds(args):
    """--othd / --oisd -> the kinds to work on. Neither flag means both."""
    othd = bool(getattr(args, "othd", False))
    oisd = bool(getattr(args, "oisd", False))
    if othd and not oisd:
        return ("othd",)
    if oisd and not othd:
        return ("oisd",)
    return KINDS


def split_vars(raw):
    """--var accepts repeats and commas: ['vel,pres', 'eddy'] -> 3 names."""
    names = []
    for item in raw or []:
        names.extend(part.strip() for part in str(item).split(",") if part.strip())
    return names


def resolve_columns(meta, requested, logger, group=None):
    """Requested names -> [(variable, component index, column label)].

    A bare `vel` means all of its components; `vel_y` means that one. Both are
    worth accepting: one is what you ask for when exploring, the other when you
    know which way the flow goes. Short forms (`dy`, `vx`) resolve last, so a
    solver that writes a variable literally called `dy` keeps it.
    """
    variables = meta.variables_of(group)
    lookup = {}
    for name, info in variables.items():
        lookup[name.lower()] = (name, None)
        for idx, col in enumerate(info.columns):
            if info.ncomp > 1:
                lookup[col.lower()] = (name, idx)

    # Short names fill in only where nothing real answers to that spelling.
    for short, full in short_names(variables).items():
        info = variables[full]
        lookup.setdefault(short, (full, None))
        if info.ncomp > 1:
            for letter, idx in COMPONENT_LETTERS.items():
                if idx < info.ncomp:
                    lookup.setdefault(short + letter, (full, idx))

    chosen = []
    for want in requested:
        hit = lookup.get(want.lower())
        if hit is None:
            available = ", ".join(sorted(variables))
            logger.error(f"'{want}' is not in the {meta.kind} files. "
                         f"Available: {available}\n"
                         f"\n        A component can be named too (vel_y), and "
                         f"every variable has a short name -- `data show` lists "
                         f"them.")
            sys.exit(1)
        name, comp = hit
        info = variables[name]
        if comp is None:
            for idx, col in enumerate(info.columns):
                chosen.append((name, idx, col))
        else:
            chosen.append((name, comp, info.columns[comp]))
    # De-duplicate, keeping the order asked for.
    seen, unique = set(), []
    for item in chosen:
        if item[2] not in seen:
            seen.add(item[2])
            unique.append(item)
    return unique


def known_name(meta, name, group=None):
    """Is `name` a variable, a component, or a short name of this group's?

    The mirror of resolve_columns, used to work out which file kind a --var
    belongs to before committing to one.
    """
    variables = meta.variables_of(group)
    low = name.lower()
    for var, info in variables.items():
        if low == var.lower():
            return True
        if info.ncomp > 1 and low in {c.lower() for c in info.columns}:
            return True
    for short, full in short_names(variables).items():
        if low == short:
            return True
        info = variables[full]
        if info.ncomp > 1 and low in {short + letter
                                      for letter in COMPONENT_LETTERS}:
            return True
    return False


def step_mask(meta, t1, t2, logger, last=None):
    """Rows inside the --t1/--t2 tsId window. Both None means every row.
    With `last` (--last N), only the N highest tsIds of those.

    tsId rather than physical time, so that t1/t2 pick out the same steps here
    as they do in `field extract` and `field render`, and so the answer to
    "where does the maximum happen" is already in the units of a PLT filename.

    Open-ended, unlike `field`'s reading of the same two flags: there, a lone
    --t1 names the single step to render, because a render is of one step. Here
    a window is being cut out of a series, and `--t1 3000` on a run that is
    still settling means "from 3000 on", not "step 3000 alone" -- an rms of one
    sample is not a statistic. The window that was used is printed either way.
    """
    lo = int(t1) if t1 is not None else int(meta.tsids.min())
    hi = int(t2) if t2 is not None else int(meta.tsids.max())
    if lo > hi:
        lo, hi = hi, lo
    if t1 is None and t2 is None:
        mask = np.ones(len(meta.tsids), dtype=bool)
    else:
        mask = (meta.tsids >= lo) & (meta.tsids <= hi)
    if not mask.any():
        logger.error(f"No timesteps in tsId range {lo}..{hi}. "
                     f"The {meta.kind} files hold {meta.tsids.min()}..{meta.tsids.max()}.")
        sys.exit(1)
    return last_steps(meta.tsids, mask, last, logger)


def last_steps(tsids, mask, last, logger):
    """The mask cut to its `last` highest tsIds; unchanged without `last`."""
    if last is None:
        return mask
    if last < 1:
        logger.error(f"--last must be 1 or more, got {last}")
        sys.exit(1)
    rows = np.flatnonzero(mask)
    if last >= len(rows):
        return mask
    keep = rows[np.argsort(tsids[rows], kind="stable")[-last:]]
    cut = np.zeros(len(tsids), dtype=bool)
    cut[keep] = True
    return cut


GROUP_FLAG = {'othd': 'othid', 'oisd': 'osgid'}


def requested_group(args, kind, logger):
    """
    The group id asked for, for files of `kind`: --othid for othd, --osgid for
    oisd (typed or from `use othid:`/`use osgid:`), or a typed --group.

    The other kind's id is ignored when it came from context -- `use osgid:1`
    has nothing to say about an othd -- but typing it is a mistake worth
    naming, since the variables chose the file kind, not the flag.
    """
    from src.cli.context import typed
    own = GROUP_FLAG[kind]
    other_kind = 'oisd' if kind == 'othd' else 'othd'
    other = GROUP_FLAG[other_kind]
    if typed(args, other, other):
        logger.error(f"--{other} picks a group in the {other_kind} files, but these "
                     f"variables are in the {kind} files -- use --{own}.")
        sys.exit(1)

    group = getattr(args, 'group', None)
    own_value = getattr(args, own, None)
    if group is not None and own_value is not None and group != own_value \
            and typed(args, own, own):
        logger.error(f"--group {group} and --{own} {own_value} disagree; give one.")
        sys.exit(1)
    return group if group is not None else own_value


def resolve_group(meta, args, logger):
    """Which output group to read. One group means there is nothing to choose."""
    group = requested_group(args, meta.kind, logger)
    if group is None:
        if len(meta.groups) > 1:
            logger.warning(f"these {meta.kind} files hold {len(meta.groups)} "
                           f"{meta.group_label}s ({', '.join(str(g) for g in meta.groups)}); "
                           f"reading {meta.groups[0]}. --{GROUP_FLAG[meta.kind]} N picks another.")
        return meta.default_group
    if group not in meta.by_group:
        logger.error(f"No {meta.group_label} {group} in the {meta.kind} files. "
                     f"Present: {', '.join(str(g) for g in meta.groups)}")
        sys.exit(1)
    return group


def resolve_node(meta, node, logger, group=None):
    """The node index to read, checked against how many this group writes."""
    count = meta.nodes_of(group)
    if node is None:
        return 0
    if count == 1 and node != 0:
        # One node is one node, whether that is a surface integral or a single
        # probe point. Either way there is nothing else to ask for.
        logger.warning(f"this {meta.kind} group writes one node, so --node "
                       f"{node} is ignored")
        return 0
    if node < 0 or node >= count:
        logger.error(f"Node {node} does not exist. This {meta.kind} group holds "
                     f"nodes 0..{count - 1}.")
        sys.exit(1)
    return node


def gather(meta, columns, node, mask, group=None):
    """(times, tsids, {label: values}) for the chosen columns, node and rows."""
    names = sorted({name for name, _, _ in columns})
    data = series.load(meta.files, names, meta, group)
    times = meta.times[mask]
    tsids = meta.tsids[mask]
    out = {}
    for name, comp, label in columns:
        out[label] = data[name][mask, node, comp]
    return times, tsids, out


class Selection:
    """What a --var selection read: the file kind, its scan, the group and
    node, and the rows (times, tsids) with {column label: values}."""

    def __init__(self, kind, meta, group, node, columns, times, tsids, values):
        self.kind, self.meta, self.group, self.node = kind, meta, group, node
        self.columns, self.times, self.tsids, self.values = columns, times, tsids, values


def select(case_dir, args, logger, requested):
    """The --var selection of one case, as `data table` and `plot` read it:
    the kind is whichever declares the names (--othd/--oisd narrow the
    search), then the group (--othid/--osgid/--group), the node, and the
    --t1/--t2/--last window. Exits with a sentence on anything wrong."""
    kinds = which_kinds(args)
    metas = scan_kinds(case_dir, kinds, logger, getattr(args, "archive", None),
                       bool(getattr(args, "run", False)))
    if not metas:
        logger.error(f"No othd/oisd data found under {case_dir}")
        sys.exit(1)

    # A name belongs to whichever kind declares it, so the kind need not be
    # given: `--var vel` is othd, `--var totTrac` is oisd, and asking for both
    # at once is refused rather than silently answered from one of them.
    owners = {kind: [r for r in requested
                     if known_name(metas[kind], r)] for kind in metas}
    matched = {k: v for k, v in owners.items() if v}
    if not matched:
        available = ", ".join(sorted(
            name for meta in metas.values() for name in meta.variables))
        logger.error(f"None of {', '.join(requested)} is in this case's data.\n"
                     f"        Available: {available}")
        sys.exit(1)
    if len(matched) > 1:
        logger.error("those variables live in different files "
                     + "; ".join(f"{k}: {', '.join(v)}" for k, v in matched.items())
                     + ".\n        They are sampled differently, so take one "
                       "kind at a time.")
        sys.exit(1)

    kind = next(iter(matched))
    meta = metas[kind]
    missing = [r for r in requested if r not in matched[kind]]
    if missing:
        logger.error(f"not in the {kind} files: {', '.join(missing)}")
        sys.exit(1)

    group = resolve_group(meta, args, logger)
    columns = resolve_columns(meta, requested, logger, group)
    node = resolve_node(meta, getattr(args, "node", None), logger, group)
    mask = step_mask(meta, getattr(args, "t1", None),
                     getattr(args, "t2", None), logger, getattr(args, "last", None))

    logger.info(f"reading {len(columns)} column(s) from {len(meta.files)} "
                f"{kind} file(s)")
    times, tsids, values = gather(meta, columns, node, mask, group)
    return Selection(kind, meta, group, node, columns, times, tsids, values)


def write_csv(path, times, tsids, values, logger):
    """Write the table to a .csv, creating the directory if it is missing."""
    directory = os.path.dirname(str(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    labels = list(values)
    rows = np.column_stack([tsids, times] + [values[l] for l in labels])
    header = ",".join(["tsId", "time"] + labels)
    np.savetxt(str(path), rows, delimiter=",", header=header, comments="",
               fmt=["%d"] + ["%.12g"] * (rows.shape[1] - 1))
    logger.success(f"wrote {rows.shape[0]} rows -> {path}")


def slice_rows(count, head, tail, has_output):
    """Which row indices to print: --head N, --tail N, or the first 10.

    A file gets everything; the terminal gets a look at it. Ten rows is enough
    to see the shape of a column and short enough not to bury the header.
    """
    if has_output:
        return None                       # everything goes to the file
    if head:
        return slice(0, min(head, count))
    if tail:
        return slice(max(0, count - tail), count)
    return slice(0, min(10, count))
