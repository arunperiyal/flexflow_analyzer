"""`run main --watch`: the case's main script gets the watcher and the follow-on job.

A case's mainFlex.sh is a copy made when the case was created, so it is rebuilt
from the template: the case's own #SBATCH lines, then the template's script with
WATCH=1. The old script is kept beside it.
"""

import re
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[3] / 'templates' / 'scripts' / 'mainFlex.sh'
_SHOWN = 20
# lines of earlier templates: replaced by the rebuild, so nothing to ask about
RETIRED = TEMPLATE.with_name('mainFlex.retired')


def split_lost(lost: list) -> tuple:
    """(lines an older template had, lines only this case's script has)."""
    retired = {l.strip() for l in RETIRED.read_text().splitlines()
               if l.strip() and not l.startswith('#')}
    return [l for l in lost if l in retired], [l for l in lost if l not in retired]


def _split(text: str):
    """(before the first #SBATCH line, the #SBATCH lines, the rest); the lines
    are those above the first command, the only ones SLURM reads."""
    lines = text.splitlines(keepends=True)
    top = next((i for i, l in enumerate(lines) if l.strip() and not l.startswith('#')), len(lines))
    at = [i for i in range(top) if lines[i].startswith('#SBATCH')]
    if not at:
        return text, [], ''
    return ''.join(lines[:at[0]]), [lines[i] for i in at], ''.join(lines[at[-1] + 1:])


def watched(script_text: str, template_text: str) -> str:
    """The template's script under this script's #SBATCH lines, with WATCH=1.
    ValueError when the script has no #SBATCH line to keep."""
    _, header, _ = _split(script_text)
    if not header:
        raise ValueError("it has no #SBATCH line to keep")
    before, _, rest = _split(template_text)
    return before + ''.join(header) + re.sub(r'^WATCH=[01]', 'WATCH=1', rest, flags=re.M)


def lost_lines(old: str, new: str) -> list:
    """Commands of the old script that the new one does not have."""
    def commands(text):
        return [l.strip() for l in text.splitlines()
                if l.strip() and not l.strip().startswith('#')]
    have = set(commands(new))
    return [l for l in commands(old) if l not in have and not re.match(r'WATCH(_DELETE)?=[01]', l)]


def _backup(script: Path) -> Path:
    path, n = script.with_name(script.name + '.bak'), 1
    while path.exists():
        n += 1
        path = script.with_name(f"{script.name}.bak{n}")
    return path


def set_watch(script: Path, args, console, dry: bool = False) -> bool:
    """Put the watcher in `script`. Lists the commands of the old script that
    no template ever had and would go, and asks first (--yes skips the question). False when nothing was
    changed and the job must not be submitted."""
    old = script.read_text()
    delete = bool(getattr(args, 'watch_delete', False))
    try:
        new = watched(old, TEMPLATE.read_text())
        if delete:
            new = re.sub(r'^WATCH_DELETE=0', 'WATCH_DELETE=1', new, flags=re.M)
    except ValueError as e:
        console.print(f"[red]{script.name} is left as it is:[/red] {e}")
        return False
    if delete:
        console.print("[yellow]--watch-delete:[/yellow] while the job runs, with no question "
                      "asked, the PLTs and .out of steps whose binary PLT is verified on the "
                      "remote are deleted and .rst sets are thinned (keep_rst)")
    if new == old:
        return True
    replaced, lost = split_lost(lost_lines(old, new))
    console.print(f"[bold]--watch:[/bold] {script.name} is rebuilt from the template "
                  f"(its #SBATCH lines are kept)")
    if replaced:
        console.print(f"  replaced: {len(replaced)} command line(s) of an older template; "
                      f"history now goes to othd_files/archive/ and oisd_files/archive/")
    if lost:
        console.print(f"  [yellow]{len(lost)} command line(s) of the present script are not "
                      f"in the new one:[/yellow]")
        for line in lost[:_SHOWN]:
            console.print(f"    {line}", markup=False, highlight=False)
        if len(lost) > _SHOWN:
            console.print(f"    ... and {len(lost) - _SHOWN} more")
    if dry:
        console.print("  [dim]--dry-run: the script is not changed.[/dim]")
        return True
    if lost and not getattr(args, 'yes', False):
        try:
            answer = input("Replace it? [y/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            answer = ''
        if answer not in ('y', 'yes'):
            console.print("[yellow]Nothing changed, nothing submitted.[/yellow]")
            return False
    backup = _backup(script)
    backup.write_text(old)
    script.write_text(new)
    console.print(f"  [dim]the old script is in {backup.name}[/dim]")
    return True


def unset_watch(script: Path):
    """A submit without --watch: WATCH=0, so no watcher and no follow-on job."""
    text = script.read_text()
    new = re.sub(r'^WATCH(_DELETE)?=1\b', r'WATCH\1=0', text, flags=re.M)
    if new != text:
        script.write_text(new)
