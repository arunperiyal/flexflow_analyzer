"""
Case organization logic

Handles cleaning and organizing case directories.
"""

import os
import time
import re
import shutil
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Tuple, Optional, Set

from .history import HistoryMixin
from rich.table import Table
from rich.panel import Panel
from rich import box


class CaseOrganizer(HistoryMixin):
    """Organizes and cleans up case directories."""

    what = None            # 'out' or 'rst' while an `organise out|rst` runs

    def __init__(self, case, args, logger, console):
        """
        Initialize case organizer.

        Parameters:
        -----------
        case : FlexFlowCase
            Case to organize
        args : Namespace
            Command arguments
        logger : Logger
            Logger instance
        console : Console
            Rich console instance
        """
        self.case = case
        self.args = args
        self.logger = logger
        self.console = console
        self.case_dir = Path(case.case_directory)

        # Statistics
        self.stats = {
            'archived_othd': 0,
            'archived_oisd': 0,
            'archived_rcv': 0,
            'out_deleted': 0,
            'rst_deleted': 0,
            'plt_deleted': 0,
            'output_space_freed': 0,
            'plt_clean_deleted': 0,
            'plt_clean_space_freed': 0,
            'plt_binary_deleted': 0,
            'plt_binary_space_freed': 0,
            'vtu_deleted': 0,
            'vtu_space_freed': 0,
            'migrated': 0,   # history: parts moved from the old flat layout
            'cleaned': 0,
            'compiled': [],  # one line per compiled file, for the final summary
            'verify_ok': True,
            'verify_lost': 0,
            'pruned': 0,
            'pruned_space_freed': 0,
        }

        # Files to delete/rename
        self.files_to_delete: List[Path] = []
        self.files_to_rename: List[Tuple[Path, Path]] = []  # (old, new)
        self.deleted: List[Tuple[Path, int]] = []           # what _perform_deletions removed

        # Log file
        self.log_file = None
        if args.log:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            self.log_file = self.case_dir / f'organise_log_{timestamp}.txt'

    def _get_run_dir_path(self) -> Optional[Path]:
        """Resolve the run directory path from simflow.config."""
        if 'dir' not in self.case.config:
            return None
        output_dir_str = self.case.config['dir']
        if not os.path.isabs(output_dir_str):
            output_dir_path = self.case_dir / output_dir_str
        else:
            output_dir_path = Path(output_dir_str)
        return output_dir_path if output_dir_path.exists() else None

    def _chain(self, freq: Optional[int] = None):
        """core/chain.py for this case: what stands in for a file, so that it
        may go. The remote (--remote) is asked only when a file needs it."""
        if getattr(self, '_chain_obj', None) is None:
            from ....core.chain import Chain, remote_copies
            t1, t2 = self._t1_t2()
            window = None if t1 is None and t2 is None else (t1, t2)
            run_dir = self._get_run_dir_path()
            problem = self.case.problem_name
            self._chain_obj = Chain(
                self.case_dir, problem, run_dir,
                remote=remote_copies(self.case_dir, problem, getattr(self.args, 'remote', None),
                                     window=window, freq=freq, run_dir=run_dir))
        return self._chain_obj

    def _t1_t2(self) -> Tuple[Optional[float], Optional[float]]:
        """Read --t1/--t2 from args."""
        return getattr(self.args, 't1', None), getattr(self.args, 't2', None)

    @staticmethod
    def _step_in_bounds(step: float, t1: Optional[float], t2: Optional[float]) -> bool:
        """Whether a single timestep falls inside the [t1, t2] window (either bound optional)."""
        if t1 is not None and step < t1:
            return False
        if t2 is not None and step > t2:
            return False
        return True

    @staticmethod
    def _range_overlaps_bounds(start: float, end: float, t1: Optional[float],
                               t2: Optional[float]) -> bool:
        """Whether a file's [start, end] timestep range overlaps the [t1, t2] window."""
        if t1 is not None and end < t1:
            return False
        if t2 is not None and start > t2:
            return False
        return True

    def _filter_by_range(self, files: List[Path], reader_class,
                         t1: Optional[float], t2: Optional[float]) -> List[Path]:
        """Keep only files whose timestep range (from their reader) overlaps [t1, t2].
        A file that fails to read is kept, so filtering never silently drops it."""
        kept = []
        for f in files:
            try:
                reader = reader_class(str(f), range_only=True)
                if len(reader.tsIds) == 0:
                    kept.append(f)
                    continue
                start, end = min(reader.tsIds), max(reader.tsIds)
            except Exception:
                kept.append(f)
                continue
            if self._range_overlaps_bounds(start, end, t1, t2):
                kept.append(f)
        return kept

    def organize(self, subcommand: str):
        """
        Main organization workflow for one subcommand.

        Parameters:
        -----------
        subcommand : str
            'history', 'out', 'rst', 'plt' or 'vtu'
        """
        self.subcommand = subcommand
        t1, t2 = self._t1_t2()

        self.console.print()
        self.console.print(Panel(
            f"[bold cyan]Organizing Case:[/bold cyan] {self.case_dir.name}\n"
            f"[dim]Path: {self.case_dir}[/dim]",
            border_style="cyan",
            box=box.ROUNDED
        ))
        self.console.print()

        # --- HISTORY --- (its own flow, see history.py)
        if subcommand == 'history':
            self._organize_history(t1, t2)
            return

        # --- OUT / RST ---
        if subcommand in ('out', 'rst'):
            self.what = subcommand
            self.console.print(f"[bold]Step: {'.out' if subcommand == 'out' else '.rst'} "
                               f"files of the run directory[/bold]")
            self._analyze_output_directory(t1, t2)
            self.console.print()

        # --- PLT ---
        elif subcommand == 'plt':
            delete_ascii = getattr(self.args, 'delete_ascii', False)
            delete_binary = getattr(self.args, 'delete_binary', False)
            if not delete_ascii and not delete_binary:
                self.console.print(
                    "[yellow]Nothing to do — name ascii and/or "
                    "binary[/yellow]"
                )
                return
            if delete_ascii:
                self.console.print("[bold]Step: Delete ASCII PLT files from run directory[/bold]")
                self._analyze_clean_plt(t1, t2)
                self.console.print()
            if delete_binary:
                self.console.print("[bold]Step: Delete PLT files from binary/[/bold]")
                self._analyze_delete_binary_plt(t1, t2)
                self.console.print()

        # --- VTU ---
        elif subcommand == 'vtu':
            self.console.print("[bold]Step: .vtu caches in binary/[/bold]")
            self._analyze_vtu(t1, t2)
            self.console.print()

        has_deletions = len(self.files_to_delete) > 0
        dry_run = getattr(self.args, 'dry_run', False)

        # Show summary before asking confirmation
        self._show_summary()

        if dry_run:
            self.console.print(
                f"[bold cyan]Dry run:[/bold cyan] {len(self.files_to_delete)} files "
                f"would be deleted. No changes made."
            )
            self._write_result(dry_run=True)
            return

        if has_deletions and not self.args.yes:
            if not self._confirm_deletion():
                self.console.print("[yellow]Operation cancelled[/yellow]")
                return

        if has_deletions:
            self._perform_deletions()
        self._write_result(dry_run=False)

        # Final summary
        self._show_final_summary(subcommand)

    def _analyze_delete_binary_plt(self, t1: Optional[float] = None, t2: Optional[float] = None):
        """
        plt binary: delete the PLT files of binary/ within --t1/--t2
        (--freq: the steps divisible by N) that have a copy on the remote with
        the same size and md5, both read now. A file with no such copy is
        listed and left; when the remote cannot be asked, nothing is deleted.
        """
        binary_dir = self.case_dir / 'binary'
        if not binary_dir.exists():
            self.console.print("  [dim]—[/dim]  binary/ directory not found — nothing to delete")
            return

        problem = self.case.problem_name
        if not problem:
            self.console.print("  [yellow]⚠[/yellow]  'problem' not set — cannot determine PLT file names")
            return

        pattern = re.compile(rf'^{re.escape(problem)}\.(\d+)\.plt$')

        freq = getattr(self.args, 'freq', None)
        keep_freq = getattr(self.args, 'keep_freq', None)

        picked = []
        kept = 0
        for binary_plt in sorted(binary_dir.glob(f'{problem}.*.plt'),
                                 key=lambda p: self._extract_plt_step(p.name, problem) or 0):
            match = pattern.match(binary_plt.name)
            if not match:
                continue
            step = int(match.group(1))
            if not self._step_in_bounds(step, t1, t2):
                continue
            if freq and step % freq:
                continue
            if keep_freq and step % keep_freq == 0:
                kept += 1
                continue
            picked.append((step, binary_plt))

        if keep_freq:
            self.console.print(f"  [green]✓[/green]  Keeping {kept} file(s) at steps divisible by {keep_freq}")

        if not picked:
            self.console.print(f"  [dim]No {problem}.*.plt files to delete in binary/ for the given range[/dim]")
            return

        chain = self._chain(freq)
        waived = getattr(self.args, 'no_verify', False)
        if waived:
            self.console.print(f"  [yellow]--no-verify:[/yellow] the remote is not asked; "
                               f"{len(picked)} file(s) are judged by what is here only")
            verdicts = [(step, f, chain.for_binary_unverified(step)) for step, f in picked]
        else:
            self.console.print(f"  Comparing {len(picked)} file(s) with their copies on the "
                               f"remote (size and md5) ...")
            verdicts = [(step, f, chain.for_binary(step)) for step, f in picked]
        if not waived and chain.remote.problem:
            self.console.print(f"  [red]✗[/red]  The remote could not be asked, so nothing in "
                               f"binary/ is deleted: {chain.remote.problem}  "
                               f"[dim](--no-verify deletes without asking the remote)[/dim]")
            return

        from rich.table import Table as _Table
        tbl = _Table(box=box.SIMPLE, show_header=True, header_style="bold")
        tbl.add_column("", width=2)
        tbl.add_column("File", style="cyan")
        tbl.add_column("Action")
        left = 0
        for step, f, verdict in verdicts:
            if verdict.ok:
                tbl.add_row("[green]✓[/green]", f.name, f"will delete  ({verdict.why})")
            else:
                left += 1
                tbl.add_row("[yellow]⚠[/yellow]", f.name, f"[yellow]keep — {verdict.why}[/yellow]")
        self.console.print(tbl)
        if waived:
            self.console.print(f"  [yellow]Copies on the remote were not checked "
                               f"(--no-verify): a file deleted now may have no copy there."
                               f"[/yellow]")
        elif left:
            self.console.print(f"  [yellow]Keeping {left} file(s) with no verified copy on the "
                               f"remote.[/yellow] [dim]`case check plt --remote` says what is "
                               f"wrong with each; `case upload plt --missing` sends what is "
                               f"not there.[/dim]")

        for step, f, verdict in verdicts:
            if verdict.ok:
                self.files_to_delete.append(f)
                self.stats['plt_binary_deleted'] += 1
                self.stats['plt_binary_space_freed'] += f.stat().st_size

    def _analyze_vtu(self, t1: Optional[float] = None, t2: Optional[float] = None):
        """
        vtu: the .vtu files `field render` (and `field convert`) leave beside
        each PLT in binary/ -- {problem}.{step}.vtu, .z{N}.vtu for a zone, and
        the .partial/.deriving leftovers of a run killed mid-write. They are
        a cache: the next render converts the PLT again, so deleting them
        loses nothing but that time. Only these names are touched; another
        .vtu in binary/ is someone's own file. A cache whose .plt is gone
        cannot be rebuilt and stays, unless --orphans.
        """
        binary_dir = self.case_dir / 'binary'
        if not binary_dir.exists():
            self.console.print("  [dim]—[/dim]  binary/ directory not found — nothing to do")
            return
        problem = self.case.problem_name
        if not problem:
            self.console.print("  [yellow]⚠[/yellow]  'problem' not set — cannot tell the .vtu caches by name")
            return

        pattern = re.compile(rf'^{re.escape(problem)}\.(\d+)(\.z\d+)?(\.partial|\.deriving)?\.vtu$')
        found, orphans, young = [], [], []
        for path in binary_dir.glob(f'{problem}.*.vtu'):
            match = pattern.match(path.name)
            if not match or not self._step_in_bounds(int(match.group(1)), t1, t2):
                continue
            if getattr(self.args, 'leftovers', False) and not match.group(3):
                continue                # only what a killed render left
            age = getattr(self.args, 'age_hours', None)
            if age is not None and time.time() - path.stat().st_mtime < age * 3600:
                young.append(path)      # a render may be writing it
                continue
            if not match.group(3) and not getattr(self.args, 'orphans', False) \
                    and not (binary_dir / f'{problem}.{match.group(1)}.plt').exists():
                orphans.append(path)        # a cache that cannot be rebuilt stays
                continue
            found.append((int(match.group(1)), path, match))
        if young:
            self.console.print(f"  [dim]Leaving {len(young)} .vtu modified in the last "
                               f"{self.args.age_hours:g} h: a render may be writing "
                               f"{'it' if len(young) == 1 else 'them'}[/dim]")
        if orphans:
            self.console.print(f"  [yellow]Keeping {len(orphans)} .vtu with no .plt "
                               f"(they cannot be rebuilt):[/yellow] "
                               f"{', '.join(sorted(p.name for p in orphans)[:5])}"
                               f"{', ...' if len(orphans) > 5 else ''}  "
                               f"[dim](--orphans deletes them too)[/dim]")
        if not found:
            self.console.print(f"  [dim]No .vtu caches in binary/"
                               f"{' for the given range' if t1 is not None or t2 is not None else ''}[/dim]")
            return

        found.sort(key=lambda f: (f[0], f[1].name))
        tbl = Table(box=box.SIMPLE, show_header=True, header_style="bold")
        tbl.add_column("", width=2)
        tbl.add_column("File", style="cyan")
        tbl.add_column("Size", justify="right")
        tbl.add_column("Note", style="dim")
        total = 0
        for step, path, match in found:
            size = path.stat().st_size
            total += size
            plt = binary_dir / f'{problem}.{step}.plt'
            note = ("left by an interrupted run" if match.group(3)
                    else f"zone {match.group(2)[2:]}" if match.group(2) else "")
            if not plt.exists():
                note = (note + "; " if note else "") + "no .plt: not rebuildable"
            tbl.add_row("[red]✗[/red]", path.name, self._format_size(size), note)
            self.files_to_delete.append(path)
            self.stats['vtu_deleted'] += 1
            self.stats['vtu_space_freed'] += size
        self.console.print(tbl)
        self.console.print(f"  {len(found)} file(s), {self._format_size(total)}")

    def _analyze_clean_plt(self, t1: Optional[float] = None, t2: Optional[float] = None):
        """
        plt ascii: delete the ASCII PLT files of the run directory
        within --t1/--t2 (--freq: the steps divisible by N) whose binary PLT
        stands in for them (core/chain.py): binary/ holds it whole and
        written after the ASCII file or, when binary/ no longer holds it, the
        remote holds its verified copy. The others are listed and left.
        """
        run_dir = self._get_run_dir_path()
        if not run_dir:
            self.console.print("  [yellow]⚠[/yellow]  No run directory found in simflow.config")
            return

        problem = self.case.problem_name
        if not problem:
            self.console.print("  [yellow]⚠[/yellow]  'problem' not set — cannot determine PLT file names")
            return

        pattern = re.compile(rf'^{re.escape(problem)}\.(\d+)\.plt$')
        freq = getattr(self.args, 'freq', None)
        chain = self._chain(freq)

        verdicts = []
        for run_plt in sorted(run_dir.glob(f'{problem}.*.plt'),
                              key=lambda p: self._extract_plt_step(p.name, problem) or 0):
            match = pattern.match(run_plt.name)
            if not match:
                continue
            step = int(match.group(1))
            if not self._step_in_bounds(step, t1, t2):
                continue
            if freq and step % freq:
                continue
            verdicts.append((run_plt, chain.for_ascii(
                step, on_remote=getattr(self.args, 'on_remote', False))))

        if not verdicts:
            self.console.print(f"  [dim]No {problem}.*.plt files found in {run_dir.name}/[/dim]")
            return

        from rich.table import Table as _Table
        tbl = _Table(box=box.SIMPLE, show_header=True, header_style="bold")
        tbl.add_column("", width=2)
        tbl.add_column("File", style="cyan")
        tbl.add_column("Action")
        left = 0
        for f, verdict in verdicts:
            if verdict.ok:
                tbl.add_row("[green]✓[/green]", f.name, f"will delete  ({verdict.why})")
            else:
                left += 1
                mark = "[yellow]⚠[/yellow]" if verdict.found else "[dim]—[/dim]"
                tbl.add_row(mark, f.name, f"[yellow]keep — {verdict.why}[/yellow]")
        self.console.print(tbl)
        if left:
            self.console.print(f"  [yellow]Keeping {left} ASCII PLT file(s) with no verified "
                               f"binary PLT.[/yellow] [dim]Convert them first "
                               f"(run post convert --t1 .. --t2 ..).[/dim]")

        for f, verdict in verdicts:
            if verdict.ok:
                self.files_to_delete.append(f)
                self.stats['plt_clean_deleted'] += 1
                self.stats['plt_clean_space_freed'] += f.stat().st_size

    def _analyze_output_directory(self, t1: Optional[float] = None, t2: Optional[float] = None):
        """Analyze output directory and find files to delete."""
        # Keep the steps divisible by --keep-freq, by default 10 * freq
        freq = None
        keep_interval = getattr(self.args, 'keep_freq', None)
        if self.what == 'out':
            keep_interval = 1                  # unused: no .rst is looked at
        elif keep_interval is None:
            freq = self._get_frequency()
            if freq is None:
                self.logger.warning("Could not determine frequency, skipping output directory "
                                    "cleanup (give --keep-freq N)")
                return
            keep_interval = freq * 10
            self.logger.info(f"Using freq={freq}, keep_interval={keep_interval}")
        if self.what == 'rst':
            self.console.print(f"  Keeping .rst at steps divisible by {keep_interval}")
        else:
            self.console.print("  Every .out in range is looked at, and goes once a .plt "
                               "stands in for it")

        if t1 is not None or t2 is not None:
            self.logger.info(f"Limiting cleanup to timesteps in [{t1}, {t2}]")

        # Find output directories
        output_dirs = self._find_output_directories()
        if not output_dirs:
            self.logger.warning("No output directories found")
            return

        # Get problem name
        problem = self.case.problem_name

        # Analyze each directory
        for output_dir in output_dirs:
            self._analyze_single_output_dir(output_dir, problem, freq, keep_interval, t1, t2)

    def _restart_points(self, rst_files: List[Path], problem: str) -> Dict[int, str]:
        """The .rst steps that stay whatever --keep-freq says, with why.

        - restartTsId in simflow.config: the step the next (or a queued) run
          resumes from -- `run main restart` writes it before submitting.
          Deleting its set makes that restart fail, and it is seldom on the
          keep grid (resume from 8250 with --keep-freq 500).
        - the newest N complete sets (all nsg parts; --keep-newest, default 2):
          the only way to resume if the current run dies, and the one before
          the newest is the way back if the newest was cut short when the job
          was killed while writing it.
        - the newest step, when it is not complete: the solver may still be
          writing it.
        Steps are kept even outside --t1/--t2.
        """
        keep: Dict[int, str] = {}
        cfg = self.case.config
        try:
            restart = int(str(cfg.get('restartTsId', '')).strip())
            keep[restart] = "restartTsId in simflow.config (where a restart resumes)"
        except ValueError:
            pass
        parts: Dict[int, int] = {}
        for f in rst_files:
            step = self._extract_step_from_filename(f.name, problem)
            if step is not None:
                parts[step] = parts.get(step, 0) + 1
        if parts:
            try:
                nsg = int(str(cfg.get('nsg', '')).strip())
            except ValueError:
                nsg = None
            complete = sorted(t for t, n in parts.items() if nsg is None or n == nsg)
            count = max(1, int(getattr(self.args, 'keep_newest', None) or 2))
            for rank, step in enumerate(reversed(complete[-count:]), 1):
                keep.setdefault(step, "newest complete restart set" if rank == 1 else
                                f"{'2nd' if rank == 2 else f'{rank}th'} newest complete "
                                f"restart set")
            newest = max(parts)
            if newest not in complete:
                keep.setdefault(newest, f"newest step, {parts[newest]} of {nsg} parts "
                                        f"(may still be being written)")
        return keep

    def _find_output_directories(self) -> List[Path]:
        """Find output directories from simflow.config."""
        run_dir = self._get_run_dir_path()
        if run_dir is None:
            return []
        return [run_dir]

    def _analyze_single_output_dir(self, output_dir: Path, problem: str, freq: int,
                                   keep_interval: int, t1: Optional[float] = None,
                                   t2: Optional[float] = None):
        """Analyze a single output directory.

        .rst files are restart points, so the steps divisible by keep_interval
        stay. .out files are not read by a restart -- only by the conversion
        that writes {problem}.T.plt -- so any step's .out can go, but only
        once the next file in the chain can stand in for them
        (src/core/chain.py): the step's ASCII PLT, whole and written after
        every .out part of the step; else its binary PLT, whole and written
        after them; else, when binary/ no longer holds it, its verified copy
        on the remote. Without that the step's field data would be gone for
        good: an empty or cut-short PLT is left by a post job killed at the
        walltime, and a PLT older than the .out was made from a run that a
        restart has since computed again. A step with nothing to stand in is
        kept and reported; the others go.
        """
        # Find out and rst files (plt files are handled by `plt ascii`/`binary`, not `output`)
        out_pattern = f'{problem}.*_*.out'
        rst_pattern = f'{problem}.*_*.rst'

        # `rst` does not look at the .out; `out` does not look at the .rst
        out_files = [] if self.what == 'rst' else list(output_dir.glob(out_pattern))
        rst_files = [] if self.what == 'out' else list(output_dir.glob(rst_pattern))

        self.logger.info(f"Found {len(out_files)} .out files, {len(rst_files)} .rst files "
                        f"in {output_dir.name}")

        chain = self._chain()

        # Why each step's .out must stay (None: a later file stands in for them)
        out_by_step: Dict[int, List[Path]] = {}
        for f in out_files:
            s = self._extract_step_from_filename(f.name, problem)
            if s is not None:
                out_by_step.setdefault(s, []).append(f)
        verdict: Dict[int, Optional[Tuple[str, str]]] = {}

        waived = self.what == 'out' and getattr(self.args, 'no_verify', False)
        unbacked: List[int] = []        # --no-verify: steps with no PLT file here

        def keep_out_because(step: int) -> Optional[Tuple[str, str]]:
            """(kind, detail) when the step's .out must stay; kind is 'none'
            (no PLT of the step anywhere) or 'bad' (one is there, not good).
            --no-verify: never, whatever the PLTs are; steps with no PLT file
            here at all are counted for the notice."""
            if waived:
                ascii_plt = chain.ascii_path(step)
                if not ((ascii_plt is not None and ascii_plt.is_file())
                        or chain.binary_path(step).is_file()):
                    unbacked.append(step)
                stood[step] = 'PLT not checked (--no-verify)'
                return None
            if step not in verdict:
                stand_in = chain.for_out(step, out_by_step.get(step, []),
                                         on_remote=getattr(self.args, 'on_remote', False))
                if stand_in.ok:
                    verdict[step] = None
                    stood[step] = stand_in.why
                else:
                    verdict[step] = ('bad' if stand_in.found else 'none', stand_in.why)
            return verdict[step]

        stood: Dict[int, str] = {}
        kept_out: Dict[str, Dict[int, str]] = {}   # kind -> {step: detail}
        protected = self._restart_points(rst_files, problem)
        for step, why in sorted(protected.items()):
            if any(self._extract_step_from_filename(f.name, problem) == step for f in rst_files):
                self.console.print(f"  Keeping .rst of step {step}: {why}")

        for file in out_files + rst_files:
            step = self._extract_step_from_filename(file.name, problem)
            if step is None:
                continue

            # Skip files outside --t1/--t2 (leave them untouched)
            if not self._step_in_bounds(step, t1, t2):
                continue

            if file.suffix == '.out':
                why = keep_out_because(step)
                # no .out goes with nothing to stand in for it
                delete = why is None
                if not delete:
                    kept_out.setdefault(why[0], {})[step] = why[1]
                reason = f"step {step}: {stood.get(step, '')}"
            elif step in protected:
                delete = False
            else:
                delete = step % keep_interval != 0
                reason = f"step {step} not multiple of {keep_interval}"

            if delete:
                self.files_to_delete.append(file)
                size = file.stat().st_size

                if file.suffix == '.out':
                    self.stats['out_deleted'] += 1
                else:
                    self.stats['rst_deleted'] += 1

                self.stats['output_space_freed'] += size

                if self.args.verbose:
                    self.logger.info(f"  Delete: {file.name} ({reason})")

        def listed(steps):
            steps = sorted(steps)
            return ', '.join(map(str, steps[:10])) + (', ...' if len(steps) > 10 else '')

        if waived:
            self.console.print("  [yellow]--no-verify:[/yellow] no PLT was asked for; every "
                               ".out in range goes")
            if unbacked:
                self.console.print(f"  [yellow]{len(set(unbacked))} step(s) have no PLT here, so "
                                   f"their field data is lost:[/yellow] {listed(set(unbacked))}")
        if 'bad' in kept_out:
            bad = kept_out['bad']
            self.console.print(f"  [red]Keeping .out of {len(bad)} step(s) whose PLT "
                               f"cannot stand in for them:[/red]")
            for step in sorted(bad)[:10]:
                self.console.print(f"    {step}: {bad[step]}")
            if len(bad) > 10:
                self.console.print(f"    ... and {len(bad) - 10} more")
            unrecorded = [st for st in sorted(bad) if 'not recorded' in bad[st]]
            if unrecorded:
                self.console.print(
                    f"  [dim]{len(unrecorded)} of them are on the remote with no record. To "
                    f"make them count, without downloading: case check plt --case "
                    f"{self.case_dir.name} --remote --adopt --t1 .. --t2 .. (reads each "
                    f"header there, checks it is newer than its .out, records it).[/dim]")
            if len(unrecorded) < len(bad):
                self.console.print("  [dim]The others: post those steps again (run post full "
                                   "--t1 .. --t2 ..), then run this again.[/dim]")
        if 'none' in kept_out:
            steps = kept_out['none']
            self.console.print(f"  [yellow]Keeping .out of {len(steps)} step(s) with no "
                               f"{problem}.<step>.plt yet:[/yellow] {listed(steps)}")
            asked = chain.remote.problem
            if asked:
                self.console.print(f"  [dim]The remote was not asked: {asked}[/dim]")
            self.console.print("  [dim]Convert them first (run post full --t1 .. --t2 ..), "
                               "then run this again.[/dim]")

        # PLT files are handled exclusively by `plt ascii`/`binary`, not `output`

    def _analyze_plt_files(self, plt_files: List[Path], problem: str):
        """
        Analyze PLT files and mark for deletion if binary version exists.

        Parameters:
        -----------
        plt_files : List[Path]
            List of PLT file paths in output directory
        problem : str
            Problem name for constructing binary paths
        """
        binary_dir = self.case_dir / 'binary'

        if not binary_dir.exists():
            self.logger.info("No binary directory found, skipping PLT cleanup")
            return

        for plt_file in plt_files:
            # Extract timestep from filename: {problem}.{timestep}.plt
            step = self._extract_plt_step(plt_file.name, problem)
            if step is None:
                continue

            # Check if binary version exists
            binary_plt = binary_dir / f'{problem}.{step}.plt'

            if binary_plt.exists():
                # Binary version exists, mark ASCII version for deletion
                self.files_to_delete.append(plt_file)
                size = plt_file.stat().st_size

                self.stats['plt_deleted'] += 1
                self.stats['output_space_freed'] += size

                if self.args.verbose:
                    self.logger.info(f"  Delete: {plt_file.name} (binary version exists)")

    def _extract_plt_step(self, filename: str, problem: str) -> Optional[int]:
        """Extract time step from PLT filename."""
        # Pattern: {problem}.{step}.plt
        pattern = rf'{re.escape(problem)}\.(\d+)\.plt'
        match = re.match(pattern, filename)
        if match:
            return int(match.group(1))
        return None

    def _get_frequency(self) -> Optional[int]:
        """Get output frequency from config or auto-detect."""
        # Try simflow.config
        if 'outFreq' in self.case.config:
            try:
                return int(self.case.config['outFreq'])
            except ValueError:
                pass

        # Auto-detect from output directory
        return self._auto_detect_frequency()

    def _auto_detect_frequency(self) -> Optional[int]:
        """Auto-detect frequency from output file time steps."""
        output_dirs = list(self.case_dir.glob('RUN_*'))
        if not output_dirs:
            return None

        problem = self.case.problem_name
        out_pattern = f'{problem}.*_*.out'

        steps = []
        for output_dir in output_dirs:
            for file in output_dir.glob(out_pattern):
                step = self._extract_step_from_filename(file.name, problem)
                if step is not None:
                    steps.append(step)

        if len(steps) < 2:
            return None

        steps.sort()

        # Find smallest gap
        min_gap = min(steps[i+1] - steps[i] for i in range(len(steps) - 1))

        self.logger.info(f"Auto-detected frequency: {min_gap}")
        return min_gap

    def _extract_step_from_filename(self, filename: str, problem: str) -> Optional[int]:
        """Extract time step from filename."""
        # Pattern: {problem}.{step}_*.out or {problem}.{step}_*.rst
        pattern = rf'{re.escape(problem)}\.(\d+)_.*\.(?:out|rst)'
        match = re.match(pattern, filename)
        if match:
            return int(match.group(1))
        return None

    def _show_summary(self):
        """Show summary before deletion."""
        table = Table(title="Cleanup Summary", box=box.ROUNDED, show_header=True)
        table.add_column("Category", style="cyan")
        table.add_column("Count", justify="right", style="yellow")
        table.add_column("Space", justify="right", style="green")

        if self.stats['out_deleted'] > 0:
            table.add_row(
                "OUT files to delete",
                str(self.stats['out_deleted']),
                ""
            )

        if self.stats['rst_deleted'] > 0:
            table.add_row(
                "RST files to delete",
                str(self.stats['rst_deleted']),
                ""
            )

        if self.stats['plt_deleted'] > 0:
            table.add_row(
                "PLT files to delete",
                str(self.stats['plt_deleted']),
                ""
            )

        if self.stats['plt_clean_deleted'] > 0:
            table.add_row(
                "PLT files to clean (run dir)",
                str(self.stats['plt_clean_deleted']),
                self._format_size(self.stats['plt_clean_space_freed'])
            )

        if self.stats['plt_binary_deleted'] > 0:
            table.add_row(
                "PLT files to delete (binary/)",
                str(self.stats['plt_binary_deleted']),
                self._format_size(self.stats['plt_binary_space_freed'])
            )

        if self.stats['vtu_deleted'] > 0:
            table.add_row(
                ".vtu caches to delete (binary/)",
                str(self.stats['vtu_deleted']),
                self._format_size(self.stats['vtu_space_freed'])
            )

        if self.stats['output_space_freed'] > 0:
            table.add_row(
                "Output space to free",
                "",
                self._format_size(self.stats['output_space_freed'])
            )

        total_space = self._total_space_freed()

        table.add_row(
            "[bold]Total space to free[/bold]",
            "",
            f"[bold]{self._format_size(total_space)}[/bold]"
        )

        self.console.print()
        self.console.print(table)
        self.console.print()

    def _total_space_freed(self) -> int:
        return (self.stats['output_space_freed'] +
                self.stats['plt_clean_space_freed'] +
                self.stats['plt_binary_space_freed'] +
                self.stats['vtu_space_freed'])

    def _confirm_deletion(self) -> bool:
        """Ask user to confirm deletion."""
        total_files = len(self.files_to_delete)
        total_space = self._total_space_freed()

        self.console.print(
            f"[bold yellow]Delete {total_files} files "
            f"({self._format_size(total_space)})?[/bold yellow] \\[y/N]: ",
            end=""
        )

        response = input().strip().lower()
        return response in ['y', 'yes']

    def _perform_deletions(self):
        """Perform actual file deletions and renames."""
        if not self.files_to_delete and not self.files_to_rename:
            self.console.print("[green]No files to delete[/green]")
            return

        if not self.files_to_delete:
            # Nothing to delete, fall through to renames below
            pass

        self.logger.info(f"Deleting {len(self.files_to_delete)} files...")

        # Open log file if requested
        log_handle = None
        if self.log_file:
            log_handle = open(self.log_file, 'a')
            log_handle.write(f"FlexFlow Case Organise Log\n")
            log_handle.write(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            log_handle.write(f"Case: {self.case_dir}\n\n")

        for file_path in self.files_to_delete:
            try:
                size = file_path.stat().st_size
                mtime = datetime.fromtimestamp(file_path.stat().st_mtime)

                # Log before deletion
                if log_handle:
                    log_handle.write(f"Deleted: {file_path}\n")
                    log_handle.write(f"  Size: {self._format_size(size)}\n")
                    log_handle.write(f"  Modified: {mtime}\n")
                    log_handle.write(f"  Reason: Redundant/intermediate file\n\n")

                file_path.unlink()
                self.deleted.append((file_path, size))

                if self.args.verbose:
                    self.logger.info(f"  Deleted: {file_path.name}")

            except Exception as e:
                self.logger.error(f"Failed to delete {file_path}: {e}")

        # Rename files — two-phase to avoid collisions when numbering shifts
        # Phase 1: rename every file to a temp name
        temp_map: List[Tuple[Path, Path]] = []
        for old_path, new_path in self.files_to_rename:
            try:
                tmp_path = old_path.with_name(old_path.name + '.__tmp__')
                old_path.rename(tmp_path)
                temp_map.append((tmp_path, new_path))
            except Exception as e:
                self.logger.error(f"Failed to stage rename {old_path}: {e}")

        # Phase 2: rename each temp file to its final name
        for tmp_path, new_path in temp_map:
            try:
                if log_handle:
                    log_handle.write(f"Renamed: {new_path.with_name(tmp_path.name)} → {new_path.name}\n")

                tmp_path.rename(new_path)

                if self.args.verbose:
                    self.logger.info(f"  Renamed: → {new_path.name}")

            except Exception as e:
                self.logger.error(f"Failed to finalise rename {tmp_path} → {new_path}: {e}")

        if log_handle:
            log_handle.close()
            self.console.print(f"\n[dim]Log saved to: {self.log_file}[/dim]")
        self._record_deletions()

    def _write_result(self, dry_run: bool):
        """--result FILE (for `auto apply`, which runs this command and reads what it did):
        the files listed for deletion (dry run) or deleted, with their sizes, and how many
        could not be deleted. A file that cannot be written is not an error of the run."""
        path = getattr(self.args, 'result', None)
        if not path:
            return
        import json

        def rel(p):
            try:
                return Path(p).relative_to(self.case_dir).as_posix()
            except ValueError:
                return str(p)
        if dry_run:
            files = []
            for f in self.files_to_delete:
                try:
                    files.append([rel(f), f.stat().st_size])
                except OSError:
                    pass
            failed = 0
        else:
            files = [[rel(f), size] for f, size in self.deleted]
            failed = len(self.files_to_delete) - len(self.deleted)
        try:
            Path(path).write_text(json.dumps({'dry_run': dry_run, 'files': files, 'failed': failed}))
        except OSError as e:
            self.logger.warning(f"could not write {path}: {e}")

    def _record_deletions(self):
        """What went, written down where it is looked for later: the ledger learns that a
        binary PLT is gone here (its copy on the remote then stands in for it), and the
        case's .casestatus.md gets one line. Neither is ever fatal."""
        if not self.deleted:
            return
        counts, rst_sets, freed = {}, set(), 0
        for path, size in self.deleted:
            freed += size
            if path.suffix == '.plt':
                what = 'binary PLT' if path.parent.name == 'binary' else 'ASCII PLT'
            else:
                what = path.suffix or 'file'
            counts[what] = counts.get(what, 0) + 1
            if path.suffix == '.rst':
                rst_sets.add(path.name.rsplit('_', 1)[0])
        if '.rst' in counts:
            counts['restart set' if len(rst_sets) == 1 else 'restart sets'] = len(rst_sets)
            del counts['.rst']
        try:
            self._ledger_deleted([p for p, _ in self.deleted
                                  if p.suffix == '.plt' and p.parent.name == 'binary'])
        except Exception as e:                                  # a ledger that cannot be written
            self.logger.warning(f"could not note the deleted PLTs in the ledger: {e}")
        try:
            from ....core import case_status
            parts = ', '.join(f"{n} {what}" for what, n in counts.items())
            case_status.add_log(self.case_dir, f"case organise {self.subcommand} deleted: "
                                               f"{parts}; {self._format_size(freed)} freed")
        except OSError as e:
            self.logger.warning(f"could not write .casestatus.md: {e}")

    def _ledger_deleted(self, binary_plts):
        """The ledger of the folder says each of these binary PLTs is gone here."""
        remote = getattr(self.args, 'remote', None)
        if not binary_plts or remote is None:
            return
        from ....core.transfer.cloud import remote_name_for
        from ....core.transfer.ledger import Ledger
        used = remote_name_for(self.case_dir.parent, remote or None)
        if not used:
            return
        ledger = Ledger(self.case_dir.parent)
        for path in binary_plts:
            ledger.mark_deleted(used, self.case_dir.name, f"binary/{path.name}")

    def _show_final_summary(self, subcommand: str, steps=()):
        """Show final summary after cleanup. `steps` are the history flags that ran."""
        self.console.print()

        lines = []
        if subcommand == 'history':
            lines += self._history_summary(steps)
        if subcommand in ('out', 'rst'):
            n = self.stats['out_deleted'] if subcommand == 'out' else self.stats['rst_deleted']
            lines.append(f".{subcommand} cleaned: {n} files removed  "
                         f"({self._format_size(self.stats['output_space_freed'])} freed)")
        if subcommand == 'plt':
            if getattr(self.args, 'delete_ascii', False):
                n = self.stats['plt_clean_deleted']
                lines.append(f"PLT deleted (run dir): {n} file{'s' if n != 1 else ''} removed  "
                             f"({self._format_size(self.stats['plt_clean_space_freed'])} freed)")
            if getattr(self.args, 'delete_binary', False):
                n = self.stats['plt_binary_deleted']
                lines.append(f"PLT deleted (binary/): {n} file{'s' if n != 1 else ''} removed  "
                             f"({self._format_size(self.stats['plt_binary_space_freed'])} freed)")

        if subcommand == 'vtu':
            n = self.stats['vtu_deleted']
            lines.append(f".vtu deleted (binary/): {n} file{'s' if n != 1 else ''} removed  "
                         f"({self._format_size(self.stats['vtu_space_freed'])} freed)")

        summary_text = "\n".join(lines) if lines else "Nothing to do"

        self.console.print(Panel(
            f"[bold green]Organization Complete![/bold green]\n\n{summary_text}",
            border_style="green",
            box=box.ROUNDED
        ))

    @staticmethod
    def _format_size(size_bytes: int) -> str:
        """Format size in bytes to human-readable format."""
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f}{unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f}PB"
