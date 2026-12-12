"""
FlexFlow's shell contexts: what `use case:C1 node:24 t1:50 ...` can set, and
how commands take them.

A parser asks for a context where it declares the argument:

    case_arg(show_parser)                       # positional case
    node_arg(table_parser, help='Node to read')  # --node
    time_window(organise_parser)                # --t1/--t2 from t1/t2 or time

and the value is filled in after parsing when the user left it out. There is
no table of which command takes what at which position to keep in step with
the parsers.

Code with no args to hand (helpers deep in a command) reads the shell state
through current_case() / current_dir() / current_rundir().
"""

import argparse
from pathlib import Path
from typing import Optional

from shellkit import ContextKey, add_context_arg, current_runtime, explicit


# ---------------------------------------------------------------------------
# Parsing `use` values
# ---------------------------------------------------------------------------

def _parse_case(raw, rt):
    """A case directory, made absolute against the shell's cwd; `*` for every case."""
    if raw == '*':
        return '*'
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = (rt.cwd if rt else Path.cwd()) / path
    path = path.resolve()
    if not path.exists():
        raise ValueError(f"case directory does not exist: {path}")
    return str(path)


def _parse_rundir(raw, rt):
    """A run directory inside the case. Without a case it is kept as typed."""
    case = rt.context.get('case') if rt else None
    if not case or case == '*':
        return raw
    path = Path(raw[2:] if raw.startswith('./') else raw)
    if not path.is_absolute():
        path = Path(case) / path
    return str(path.resolve())


def _non_negative_int(raw):
    value = int(raw)
    if value < 0:
        raise ValueError("must be non-negative")
    return value


def _positive_int(raw):
    value = int(raw)
    if value <= 0:
        raise ValueError("must be a positive integer")
    return value


def _parse_remote(raw):
    from src.utils.remote_config import RemoteConfig
    if not RemoteConfig().remote_exists(raw):
        raise ValueError(f"remote '{raw}' not found (`remote list` shows them)")
    return raw


def _complete_remotes(rt, prefix):
    try:
        from src.utils.remote_config import RemoteConfig
        return [(r['name'], f"{r.get('user')}@{r.get('ip')}")
                for r in RemoteConfig().get_all_remotes()]
    except Exception:
        return []


def _case_name(value):
    return '*' if value == '*' else Path(value).name


CONTEXTS = [
    ContextKey('case', parse=_parse_case, path=True, label='c', style='#00aaff bold',
               format=_case_name,
               description='Case directory (or * for every case in the .cases.yml registry)'),
    ContextKey('problem', label='p', style='#ffaa00', description='Problem name'),
    ContextKey('rundir', parse=_parse_rundir, path=True, label='r', style='#ff00ff',
               format=lambda v: Path(v).name,
               description='Run directory inside the case (e.g. RUN_1)'),
    ContextKey('node', parse=_non_negative_int, label='n',
               description='Node ID for data/plot commands'),
    # Two keys, not one `group`: othId numbers the time-history probe sets in
    # an othd, osgId the output surfaces in an oisd. The numberings are
    # unrelated, so one shared number would read othId 1 for an othd variable
    # and an unrelated osgId 1 for an oisd one.
    ContextKey('othid', parse=_non_negative_int, label='oth',
               description='othId: time-history probe set in an othd (data table/stats, plot)'),
    ContextKey('osgid', parse=_non_negative_int, label='osg',
               description='osgId: output surface group in an oisd (data table/stats)'),
    ContextKey('time', parse=float, clears=('t1', 't2'),
               description='A single timestep -- clears t1/t2, and they clear it'),
    ContextKey('t1', parse=float, clears=('time',),
               description='Start of a timestep range (clears time)'),
    ContextKey('t2', parse=float, clears=('time',),
               description='End of a timestep range (clears time)'),
    ContextKey('last', parse=_positive_int, style='#88ccff',
               description='The last N steps of the history (data table/stats, plot)'),
    ContextKey('remote', parse=_parse_remote, complete=_complete_remotes, label='rem',
               style='#ffaaee', description="Remote machine for 'case upload/download' and 'run post'"),
    ContextKey('var', style='#00ddaa',
               description='Variable(s) for field extract, data table/stats, plot'),
    ContextKey('zone', style='#dd88ff',
               description='Zone for field extract/compute/convert/render'),
    ContextKey('freq', parse=_positive_int, style='#ffcc00',
               description='PLT output frequency: field sweeps, run post, data stats, case check, missing'),
]


# ---------------------------------------------------------------------------
# Arguments that fall back to a context
# ---------------------------------------------------------------------------

def values_used(args, dests):
    """The values a command will use, each tagged where it came from, for the line
    a deleting command prints before it asks (.claude/rules/command-design.md, rule 8):
    `case CS1 (use) · t1 9850 (typed)`. A value equal to the one in `use` is tagged
    use; a flag typed with the same value as `use` reads the same either way."""
    rt = current_runtime()
    store = rt.context if rt is not None else None
    parts = []
    for dest in dests:
        value = getattr(args, dest, None)
        if value is None or value is False or value == '':
            continue
        entry = store.entry(dest) if store is not None else None
        from_use = entry is not None and (str(entry.value) == str(value)
                                          or entry.raw == str(value))
        if dest == 'case':
            shown = '*' if value == '*' else Path(str(value)).name
        elif isinstance(value, float) and value == int(value):
            shown = str(int(value))
        else:
            shown = str(value)
        parts.append(f"{dest.replace('_', '-')} {shown} ({'use' if from_use else 'typed'})")
    return ' · '.join(parts)


def no_words(parser, flag='--case'):
    """A hidden catch-all for words a command does not take. The command refuses one
    (often the old positional value) saying which flag it is now: BaseCommand.run does it."""
    parser.add_argument('words', nargs='*', help=argparse.SUPPRESS)
    parser.set_defaults(word_flag=flag)


def case_arg(parser, dest='case', help='Case directory path', **kwargs):
    """The positional case, filled from `use case:` when omitted."""
    flags = () if dest == 'case' else (dest,)
    return add_context_arg(parser, 'case', *flags, required=False, help=help, **kwargs)


def case_flag(parser, *flags, dest=None, help='The case directory (default: use case:); * for every case'):
    """`--case NAME`: the case a command works on, filled from `use case:` when left
    out; a typed one overrides it. Never a word (`.claude/rules/command-design.md`)."""
    extra = {'dest': dest} if dest else {}
    return add_context_arg(parser, 'case', *(flags or ('--case',)), required=False,
                           metavar='NAME', type=str, help=help, **extra)


def context_flag(parser, key, *flags, **kwargs):
    """A flag filled from the `key` context when omitted."""
    return add_context_arg(parser, key, *flags, required=False, **kwargs)


def node_arg(parser, **kwargs):
    kwargs.setdefault('type', int)
    return context_flag(parser, 'node', '--node', **kwargs)


def othid_arg(parser, **kwargs):
    kwargs.setdefault('type', int)
    kwargs.setdefault('metavar', 'ID')
    return context_flag(parser, 'othid', '--othid', **kwargs)


def osgid_arg(parser, **kwargs):
    kwargs.setdefault('type', int)
    kwargs.setdefault('metavar', 'ID')
    return context_flag(parser, 'osgid', '--osgid', **kwargs)


def freq_arg(parser, **kwargs):
    kwargs.setdefault('type', int)
    return context_flag(parser, 'freq', '--freq', **kwargs)


# Which typed flags displace which `use` values, and which typed flags cannot be typed
# together (.claude/rules/command-design.md, rule 6). Written once, here: a flag typed on
# the line makes the `use` value of the keys beside it ignored, and says so. `--last` displaces
# nothing: typed with a `use t1:`/`t2:` it cuts that window.
DISPLACED_BY = {'last': ('t1', 't2'),         # use last:N is ignored when --t1 or --t2 is typed
                'time': ('t1', 't2')}         # use time:S fills no end when either is typed
# typed together, the flag and the ones it displaces contradict each other
CANNOT_BE_TYPED_WITH = {'t1': ('last',), 't2': ('last',), 'last': ('t1', 't2')}


class _Exclusive(argparse._StoreAction):
    """A flag that refuses to be typed with the flags it contradicts."""

    def __call__(self, parser, namespace, values, option_string=None):
        for dest in CANNOT_BE_TYPED_WITH.get(self.dest, ()):
            if hasattr(namespace, dest) and explicit(namespace, dest):
                parser.error(f"--{self.dest} and --{dest} cannot both be typed: one already "
                             f"says which steps are wanted. Type one; the other can come "
                             f"from `use`.")
        super().__call__(parser, namespace, values, option_string)


def displaced_by(ns, key):
    """The flags typed on this line that displace the `use` value of `key`."""
    return ['--' + dest for dest in DISPLACED_BY.get(key, ()) if explicit(ns, dest)]


def say_ignored(key, store, typed):
    """The line that says a `use` value was left out, and why."""
    rt = current_runtime()
    if rt is None:
        return
    rt.console.print(f"[dim]{key}: {store.get(key)} (use) ignored: "
                     f"{' and '.join(typed)} typed[/dim]")


def last_arg(parser, **kwargs):
    """
    --last N: the last N steps of the history, filled from `use last:N`.

    A typed --last cuts the --t1/--t2 window to its last N steps. The `last`
    context does not: a typed --t1 or --t2 says which steps are wanted, and
    `use last:1000` left over from earlier would quietly overrule it.
    """
    kwargs.setdefault('type', int)
    kwargs.setdefault('metavar', 'N')

    def resolve(store, ns):
        typed = displaced_by(ns, 'last')
        if typed:
            if store.is_set('last'):
                say_ignored('last', store, typed)
            return None
        return store.get('last') if store.is_set('last') else None
    return context_flag(parser, 'last', '--last', resolve=resolve, action=_Exclusive, **kwargs)


def time_window(parser, t1_flag='--t1', t2_flag='--t2', when=None,
                t1_kwargs=None, t2_kwargs=None):
    """
    A --t1/--t2 pair filled from the t1/t2 contexts, or from a single `time`
    as the window [time, time] -- but only when neither end was typed, so a
    typed --t1 is never paired with an end the user did not ask for.

    Parameters:
        t1_flag, t2_flag: The flags as this command spells them, or a tuple
                          of spellings, the first naming the dest
        when: namespace -> bool; the contexts apply only when it is true
              (case upload/download: only with binary or rst)
    """
    t1_flags = (t1_flag,) if isinstance(t1_flag, str) else tuple(t1_flag)
    t2_flags = (t2_flag,) if isinstance(t2_flag, str) else tuple(t2_flag)
    t1_dest = t1_flags[0].lstrip('-').replace('-', '_')
    t2_dest = t2_flags[0].lstrip('-').replace('-', '_')

    def end(key, other_dest):
        def resolve(store, ns):
            if when is not None and not when(ns):
                return None
            # --time with a list of steps (case download plt) takes the window's place
            if getattr(ns, 'time', None) is not None:
                if store.is_set(key):
                    say_ignored(key, store, ['--time'])
                return None
            if store.is_set(key):
                return store.get(key)
            if store.is_set('time'):
                typed = displaced_by(ns, 'time')
                if typed:
                    say_ignored('time', store, typed)
                    return None
                return store.get('time')
            return None
        return resolve

    for key, flags, other, kw in (('t1', t1_flags, t2_dest, t1_kwargs),
                                  ('t2', t2_flags, t1_dest, t2_kwargs)):
        kw = dict(kw or {})
        kw.setdefault('type', float)
        kw.setdefault('action', _Exclusive)
        context_flag(parser, key, *flags, resolve=end(key, other), **kw)


def timestep_arg(parser, from_t1=False, **kwargs):
    """
    --timestep filled from `time` (as a whole step). With from_t1, a t1
    context stands in when no time is set -- `field convert` takes one step,
    so the start of a range is the step it gets.
    """
    def resolve(store, ns):
        if store.is_set('time'):
            return int(store.get('time'))
        if from_t1 and store.is_set('t1'):
            return int(store.get('t1'))
        return None

    kwargs.setdefault('type', int)
    return context_flag(parser, 'time', '--timestep', resolve=resolve, **kwargs)


# ---------------------------------------------------------------------------
# Shell state for code without args to hand
# ---------------------------------------------------------------------------

def current_case() -> Optional[str]:
    """The `use case:` value (an absolute path, or '*'), or None."""
    rt = current_runtime()
    return rt.get('case') if rt else None


def typed(args, dest: str, key: str) -> bool:
    """
    Whether args.<dest> was typed rather than filled from the `key` context.

    Contexts are filled in before the command runs, so this compares with the
    context: a value equal to it is taken as filled (typing the context's own
    value changes nothing anyway). Outside the shell there are no contexts, so
    any value was typed.
    """
    value = getattr(args, dest, None)
    if value is None:
        return False
    rt = current_runtime()
    return not (rt and rt.get(key) == value)


def current_rundir() -> Optional[str]:
    rt = current_runtime()
    return rt.get('rundir') if rt else None


def current_dir() -> Path:
    """The shell's working directory (the process cwd outside the shell)."""
    rt = current_runtime()
    return rt.cwd if rt else Path.cwd()
