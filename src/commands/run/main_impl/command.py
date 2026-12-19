"""Execute run main command - Submit main simulation job."""

import os
import subprocess
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

from .above import check_above
from .watch import set_watch, unset_watch
from .guard import active_main_jobs
from ..shared_helpers import (
    apply_partition_header,
    execute_on_all_cases,
    get_case_name_and_base_dir,
    check_jobname_consistency,
    show_jobname_info,
)


def _apply_partition_header(script_path: Path, partition: str, console) -> bool:
    """
    Replace the #SBATCH header block in *script_path* with the contents of
    src/templates/scripts/headers/main/<partition>.header.

    Returns True if a header file was found and applied, False otherwise.
    """
    # Locate the header file relative to this source file
    headers_dir = Path(__file__).parent.parent.parent.parent / 'templates' / 'scripts' / 'headers'
    header_file = headers_dir / 'main' / f'{partition}.header'

    if not header_file.exists():
        return False

    # Read header template and substitute {CASE_NAME}
    case_name = script_path.parent.name
    header_lines = header_file.read_text().format(CASE_NAME=case_name)

    # Read the script and replace its #SBATCH block
    script_text = script_path.read_text()
    lines = script_text.splitlines(keepends=True)

    # Find the span of #SBATCH lines (may start after #!/bin/bash)
    sbatch_start = None
    sbatch_end = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith('#SBATCH'):
            if sbatch_start is None:
                sbatch_start = i
            sbatch_end = i

    if sbatch_start is None:
        console.print(f"[yellow]Warning: no #SBATCH lines found in {script_path.name} — header not applied[/yellow]")
        return False

    new_lines = (
        lines[:sbatch_start]
        + [header_lines if header_lines.endswith('\n') else header_lines + '\n']
        + lines[sbatch_end + 1:]
    )
    script_path.write_text(''.join(new_lines))
    return True


def execute_main(args):
    """Execute run main command to submit main simulation job."""

    # Handle help flag
    if hasattr(args, 'help') and args.help:
        show_main_help()
        return

    if not _take_main_mode(args):
        return

    # Get case info
    case_name, base_dir = _get_case_info(args)
    if case_name is None:
        return

    # If wildcard, execute on all cases
    if case_name == "*":
        execute_on_all_cases(
            case_name, 
            base_dir,
            lambda case_dir, display_name: _execute_main_on_case(case_dir, args),
            "Main simulation"
        )
        return

    # Single case execution
    case_dir = Path(case_name)
    if not case_dir.exists():
        print(f"Error: Case directory not found: {case_dir}")
        return
    
    _execute_main_on_case(case_dir.resolve(), args)


_MAIN_USAGE = "Usage: run main [restart [--time TSID] | reset] [--case NAME] [options]"


def _take_main_mode(args) -> bool:
    """
    Read the mode word: run main restart [--time TSID] / run main reset.

    Sets args.restart (the step from --time, or None), args.restart_last (restart
    without --time: from the last written, unnumbered .rst) and args.reset. Returns
    False (after printing why) on bad input. The case is --case NAME, never a word.
    """
    args.restart = None
    args.restart_last = False
    args.reset = False
    time = getattr(args, 'time', None)

    mode = getattr(args, 'mode', None)
    if mode not in (None, 'restart', 'reset'):
        print(f"Error: run main: '{mode}' is not a mode (restart, reset); "
              f"the case is a flag now: --case {mode}")
        print(_MAIN_USAGE)
        return False
    if mode == 'restart':
        if time is None:
            args.restart_last = True
        else:
            try:
                args.restart = int(time)
            except ValueError:
                print(f"Error: --time must be an integer, got '{time}'")
                return False
            if args.restart <= 0:
                print("Error: --time must be a positive integer")
                return False
    elif mode == 'reset':
        args.reset = True

    if time is not None and mode != 'restart':
        print("Error: --time belongs to restart (usage: run main restart --time TSID)")
        return False
    return True


def _execute_main_on_case(case_dir: Path, args):
    """Execute main simulation on a single case."""
    console = Console()

    # Find main simulation script
    script_path = find_main_script(case_dir)
    if not script_path:
        console.print()
        console.print("[red]Error: No main simulation script found[/red]")
        console.print()
        console.print("[dim]Looking for one of:[/dim]")
        console.print("  [dim]• mainFlex.sh[/dim]")
        console.print("  [dim]• submit.sh[/dim]")
        console.print("  [dim]• main.sh[/dim]")
        console.print()
        return

    # Check if script is executable
    if not os.access(script_path, os.X_OK):
        console.print()
        console.print(f"[yellow]Warning: Script is not executable: {script_path.name}[/yellow]")
        console.print(f"[dim]Run: chmod +x {script_path.name}[/dim]")
        console.print()
        return

    # Handle --show flag
    if hasattr(args, 'show') and args.show:
        show_script_content(script_path, console)
        return

    # Handle --dry-run flag
    if hasattr(args, 'dry_run') and args.dry_run:
        if getattr(args, 'watch', False):
            set_watch(script_path, args, console, dry=True)
        from .guard import check_no_main_job
        check_no_main_job(case_dir, args, console, dry=True)
        show_dry_run(script_path, case_dir, args, console)
        check_above(case_dir, args, console, dry=True)
        return

    # the restart sets above the start step belong to an earlier run: list, ask, delete
    if not check_above(case_dir, args, console):
        return

    # One main job per case: before anything in the case is changed
    from .guard import check_no_main_job
    if not check_no_main_job(case_dir, args, console):
        return

    # run main reset: comment out restart keys then submit fresh
    if hasattr(args, 'reset') and args.reset:
        console.print()
        console.print("[bold cyan]Resetting restart configuration[/bold cyan]")
        console.print()
        if not handle_reset(case_dir, console):
            return

    # Submit the job
    submit_main_job(script_path, case_dir, args, console)


def _get_case_info(args):
    """Get case name and base directory."""
    # Try from args first
    if hasattr(args, 'case') and args.case:
        return args.case, Path.cwd()
    
    # Fall back to context
    case_name, base_dir = get_case_name_and_base_dir()
    
    if not case_name:
        print("Error: Case directory not specified")
        print("\nUsage: run main <case_directory>")
        print("   or: use case:<directory>, then run main")
        return None, None
    
    return case_name, base_dir


def get_case_directory(args):
    """Get and validate case directory from args or context."""
    from src.cli.context import current_case

    case_dir = None

    # Try to get from args
    if hasattr(args, 'case') and args.case:
        case_dir = Path(args.case)
    # Try to get from context (if in interactive mode)
    elif current_case():
        case_dir = Path(current_case())

    if not case_dir:
        print("Error: Case directory not specified")
        print("\nUsage: run main <case_directory>")
        print("   or: use case:<directory>, then run main")
        return None

    if not case_dir.exists():
        print(f"Error: Case directory not found: {case_dir}")
        return None

    if not case_dir.is_dir():
        print(f"Error: Not a directory: {case_dir}")
        return None

    return case_dir.resolve()


def find_main_script(case_dir):
    """Find main simulation script in case directory."""
    script_names = ['mainFlex.sh', 'submit.sh', 'main.sh']

    for script_name in script_names:
        script_path = case_dir / script_name
        if script_path.exists():
            return script_path

    return None


def show_script_content(script_path, console):
    """Display script content."""
    console.print()
    console.print(Panel(
        f"[bold cyan]Script:[/bold cyan] {script_path.name}",
        box=box.ROUNDED
    ))
    console.print()

    try:
        with open(script_path) as f:
            content = f.read()

        # Display script content with line numbers
        from rich.syntax import Syntax
        syntax = Syntax(content, "bash", theme="monokai", line_numbers=True)
        console.print(syntax)
        console.print()
    except Exception as e:
        console.print(f"[red]Error reading script: {e}[/red]")
        console.print()


def show_dry_run(script_path, case_dir, args, console):
    """Show what would be submitted without actually submitting."""
    console.print()
    console.print("[bold cyan]Dry Run - Main Simulation Job[/bold cyan]")
    console.print()

    # Create info table
    table = Table(box=box.SIMPLE, show_header=False)
    table.add_column("Field", style="cyan")
    table.add_column("Value")

    table.add_row("Case Directory", str(case_dir))
    table.add_row("Script", script_path.name)
    table.add_row("Working Directory", str(case_dir))

    # Check for restart/reset option
    if hasattr(args, 'reset') and args.reset:
        table.add_row("Mode", "Reset (restartFlag/restartTsId will be commented out)")
    elif getattr(args, 'restart', None):
        table.add_row("Restart from TSID", str(args.restart))
    elif getattr(args, 'restart_last', False):
        table.add_row("Restart from", LAST_WRITTEN)

    # Check for dependency option
    if hasattr(args, 'dependency') and args.dependency:
        table.add_row("Job Dependency", args.dependency)

    # Check for partition override
    partition_override = getattr(args, 'partition', None)
    if partition_override:
        headers_dir = Path(__file__).parent.parent.parent.parent / 'templates' / 'scripts' / 'headers'
        has_header = (headers_dir / f'{partition_override}.header').exists()
        if has_header:
            table.add_row("Partition", f"[bold yellow]{partition_override}[/bold yellow] [dim](header will be applied to {script_path.name})[/dim]")
        else:
            table.add_row("Partition Override", f"[bold yellow]{partition_override}[/bold yellow] (via sbatch CLI)")

    np_dry = getattr(args, 'np', None)
    if np_dry is not None:
        table.add_row("Task Override", f"[bold yellow]{np_dry}[/bold yellow] [dim](will update #SBATCH -n in script before submit)[/dim]")

    # Check for wall-time override
    wall_time_dry = getattr(args, 'wall_time', None)
    if wall_time_dry:
        table.add_row("Wall Time", f"[bold yellow]{wall_time_dry}[/bold yellow] [dim](this submission only)[/dim]")

    # Check for account override
    account_override = getattr(args, 'account', None)
    if account_override:
        table.add_row("Account", f"[bold yellow]{account_override}[/bold yellow]")

    # Check for QOS override
    qos_override = getattr(args, 'qos', None)
    if qos_override:
        table.add_row("QOS", f"[bold yellow]{qos_override}[/bold yellow]")

    # Parse SBATCH directives from script
    sbatch_info = parse_sbatch_directives(script_path)
    if sbatch_info:
        for key, value in sbatch_info.items():
            if key == 'Partition' and partition_override:
                pass  # already shown above
            else:
                table.add_row(key, value)

    console.print(table)
    console.print()
    console.print("[dim]Command that would be executed:[/dim]")
    console.print(f"[dim]  cd {case_dir}[/dim]")

    cmd_parts = ["sbatch"]
    if hasattr(args, 'dependency') and args.dependency:
        cmd_parts.append(f"--dependency=afterok:{args.dependency}")
    if partition_override and not (headers_dir / f'{partition_override}.header').exists():
        cmd_parts.append(f"--partition={partition_override}")
    if wall_time_dry:
        cmd_parts.append(f"--time={wall_time_dry}")
    if account_override:
        cmd_parts.append(f"--account={account_override}")
    if qos_override:
        cmd_parts.append(f"--qos={qos_override}")
    cmd_parts.append(script_path.name)

    console.print(f"[dim]  {' '.join(cmd_parts)}[/dim]")
    console.print()

    # Show job-name check (informational only in dry-run)
    show_jobname_info(script_path, case_dir, 'main', console)

    # Show consistency check (informational only in dry-run)
    _show_task_consistency_info(script_path, case_dir, console)


def _show_task_consistency_info(script_path, case_dir, console):
    """Print a task-count comparison table (no prompt). Used by dry-run."""
    from src.core.simflow_config import SimflowConfig

    cfg = SimflowConfig.find(case_dir)
    cfg_np  = cfg.np
    cfg_nsg = cfg.nsg

    if cfg_np is None and cfg_nsg is None:
        return

    sbatch = _parse_script_sbatch(script_path)
    script_n = sbatch['n']
    ntpn     = sbatch['ntasks_per_node']

    # expected nsg == np == #SBATCH -n
    expected_nsg = script_n

    tbl = Table(box=box.SIMPLE, show_header=True, header_style='bold')
    tbl.add_column('Parameter',      style='cyan')
    tbl.add_column('simflow.config', justify='right', style='yellow')
    tbl.add_column('mainFlex.sh',    justify='right', style='blue')
    tbl.add_column('Match?',         justify='center')

    def _icon(a, b):
        if a is None or b is None:
            return '[dim]—[/dim]'
        return '[green]✓[/green]' if a == b else '[red]✗[/red]'

    if script_n is not None:
        cfg_np_str = str(cfg_np) if cfg_np is not None else '[dim](not set)[/dim]'
        tbl.add_row('np  (total tasks)',
                    cfg_np_str,
                    str(script_n),
                    _icon(cfg_np, script_n))
        cfg_nsg_str = str(cfg_nsg) if cfg_nsg is not None else '[dim](not set)[/dim]'
        tbl.add_row('nsg (subgrids/nodes)',
                    cfg_nsg_str,
                    str(expected_nsg),
                    _icon(cfg_nsg, expected_nsg))
    if ntpn is not None:
        tbl.add_row('[dim]ntasks-per-node[/dim]', '[dim]—[/dim]', str(ntpn), '[dim]info[/dim]')

    console.print('[bold]Task consistency check:[/bold]')
    console.print(tbl)
    console.print()


def _parse_script_sbatch(script_path) -> dict:
    """Parse #SBATCH -n and --ntasks-per-node from a job script."""
    import re
    result = {'n': None, 'ntasks_per_node': None}
    try:
        with open(script_path) as f:
            for line in f:
                line = line.strip()
                if not line.startswith('#SBATCH'):
                    continue
                body = line[7:].strip()
                m = re.match(r'(?:-n|--ntasks)[=\s]+(\d+)', body)
                if m:
                    result['n'] = int(m.group(1))
                m2 = re.match(r'--ntasks-per-node[=\s]+(\d+)', body)
                if m2:
                    result['ntasks_per_node'] = int(m2.group(1))
    except Exception:
        pass
    return result


def _set_script_ntasks(script_path: Path, ntasks: int, console) -> bool:
    """
    Update #SBATCH -n/--ntasks in the script.

    If no ntasks directive exists, add one after the SBATCH header block.
    """
    import re

    try:
        lines = script_path.read_text().splitlines(keepends=True)
    except Exception as e:
        console.print(f"[red]Error reading {script_path.name}: {e}[/red]")
        return False

    ntasks_pattern = re.compile(r'(^\s*#SBATCH\s+(?:-n|--ntasks)(?:=|\s+))\d+')
    updated = False

    for i, line in enumerate(lines):
        if ntasks_pattern.search(line):
            lines[i] = ntasks_pattern.sub(rf'\g<1>{ntasks}', line, count=1)
            updated = True

    if not updated:
        insert_idx = None
        for i, line in enumerate(lines):
            if line.strip().startswith('#SBATCH'):
                insert_idx = i + 1
        new_line = f"#SBATCH --ntasks={ntasks}\n"
        if insert_idx is not None:
            lines.insert(insert_idx, new_line)
        elif lines and lines[0].startswith('#!'):
            lines.insert(1, new_line)
        else:
            lines.insert(0, new_line)

    try:
        script_path.write_text(''.join(lines))
        console.print(f"[dim]Updated {script_path.name}: --ntasks={ntasks}[/dim]")
        console.print()
        return True
    except Exception as e:
        console.print(f"[red]Error updating {script_path.name}: {e}[/red]")
        return False


def check_task_consistency(script_path, case_dir, console, enforce_np_match: bool = False) -> bool:
    """
    Compare np/nsg in simflow.config with #SBATCH directives in the job script.

    - expected np  = #SBATCH -n
    - expected nsg = #SBATCH -n  (nsg is domain decomposition, must equal np)
    - On mismatch offers: fix config automatically, submit anyway, or abort.
    - Returns True to proceed with submission, False to abort.
    """
    from src.core.simflow_config import SimflowConfig

    cfg = SimflowConfig.find(case_dir)
    cfg_np  = cfg.np
    cfg_nsg = cfg.nsg

    sbatch = _parse_script_sbatch(script_path)
    script_n   = sbatch['n']
    ntpn       = sbatch['ntasks_per_node']  # ntasks-per-node (None if not set)

    # expected nsg == np == #SBATCH -n  (nsg is domain decomposition, not node count)
    expected_nsg = script_n

    # Nothing to compare
    if cfg_np is None and cfg_nsg is None:
        return True

    if script_n is None:
        console.print("[red]Error:[/red] Could not determine #SBATCH -n/--ntasks from script.")
        console.print("[dim]Set task count in mainFlex.sh (or use run main -n N) and retry.[/dim]")
        console.print()
        return not enforce_np_match

    # Check for mismatches
    np_mismatch  = cfg_np != script_n
    # nsg is informational unless explicitly set
    nsg_mismatch = cfg_nsg is not None and expected_nsg is not None and cfg_nsg != expected_nsg

    # ----------------------------------------------------------------
    # Always show consistency table
    # ----------------------------------------------------------------
    console.print()

    def _icon(ok):
        return '[green]✓[/green]' if ok else '[red]✗[/red]'

    tbl = Table(box=box.SIMPLE, show_header=True, header_style='bold')
    tbl.add_column('Parameter',      style='cyan')
    tbl.add_column('simflow.config', justify='right', style='yellow')
    tbl.add_column('mainFlex.sh',    justify='right', style='blue')
    tbl.add_column('Match?',         justify='center')

    if script_n is not None:
        cfg_np_str  = str(cfg_np)  if cfg_np  is not None else '[dim](not set)[/dim]'
        cfg_nsg_str = str(cfg_nsg) if cfg_nsg is not None else '[dim](not set)[/dim]'
        tbl.add_row('np  (total tasks)',    cfg_np_str,  str(script_n),     _icon(not np_mismatch))
        tbl.add_row('nsg (subgrids/nodes)', cfg_nsg_str, str(expected_nsg), _icon(not nsg_mismatch))
    if ntpn is not None:
        tbl.add_row('[dim]ntasks-per-node[/dim]', '[dim]—[/dim]', str(ntpn), '[dim]info[/dim]')

    if np_mismatch or nsg_mismatch:
        console.print('[bold yellow]⚠  Task count mismatch between simflow.config and job script[/bold yellow]')
    else:
        console.print('[bold]Task consistency check[/bold]')
    console.print(tbl)
    console.print()

    if not np_mismatch and not nsg_mismatch:
        return True  # all good — table shown, no prompt needed

    # Build the proposed fix
    fix = {}
    if np_mismatch:
        fix['np'] = script_n
    if nsg_mismatch:
        fix['nsg'] = expected_nsg

    if enforce_np_match:
        fix_parts = ', '.join(f'{k} = {v}' for k, v in fix.items())
        console.print(f'[bold]Auto-fix:[/bold] set {fix_parts} in simflow.config')
        console.print()
        console.print('  1. Fix simflow.config and submit')
        console.print('  2. Abort')
        console.print()
        console.print('Choice [1/2]: ', end='')
        valid = {'1', 'f', '2', 'a'}
        fix_choices = {'1', 'f'}
        sub_choices = set()
    elif fix:
        fix_parts = ', '.join(f'{k} = {v}' for k, v in fix.items())
        console.print(f'[bold]Auto-fix:[/bold] set {fix_parts} in simflow.config')
        console.print()
        console.print('  1. Fix simflow.config and submit')
        console.print('  2. Submit anyway (keep config as-is)')
        console.print('  3. Abort')
        console.print()
        console.print('Choice [1/2/3]: ', end='')
        valid = {'1', 'f', '2', 's', '3', 'a'}
        fix_choices  = {'1', 'f'}
        sub_choices  = {'2', 's'}
    else:
        console.print('  1. Submit anyway')
        console.print('  2. Abort')
        console.print()
        console.print('Choice [1/2]: ', end='')
        valid = {'1', 's', '2', 'a'}
        fix_choices  = set()
        sub_choices  = {'1', 's'}

    try:
        answer = input().strip().lower()
    except (EOFError, KeyboardInterrupt):
        console.print()
        console.print('[yellow]Aborted[/yellow]')
        return False

    if answer not in valid:
        console.print('[yellow]Invalid choice — aborted[/yellow]')
        console.print()
        return False

    if answer in fix_choices:
        try:
            cfg.update_values(fix)
            fix_parts = ', '.join(f'{k} = {v}' for k, v in fix.items())
            console.print(f'[green]✓ simflow.config updated:[/green] {fix_parts}')
            console.print()
        except Exception as e:
            console.print(f'[red]Failed to update simflow.config: {e}[/red]')
            console.print('[yellow]Aborting — fix the file manually and re-run[/yellow]')
            return False
        return True

    if answer in sub_choices:
        return True

    console.print('[yellow]Aborted[/yellow]')
    console.print()
    return False


def parse_sbatch_directives(script_path):
    """Parse SBATCH directives from script."""
    directives = {}

    try:
        with open(script_path) as f:
            for line in f:
                line = line.strip()
                if line.startswith('#SBATCH'):
                    # Parse directive
                    parts = line[7:].strip().split(maxsplit=1)
                    if len(parts) == 2:
                        flag, value = parts
                        flag = flag.lstrip('-')

                        # Map common flags to readable names (short and long forms)
                        flag_names = {
                            'J': 'Job Name',       'job-name': 'Job Name',
                            'p': 'Partition',      'partition': 'Partition',
                            'n': 'Tasks',          'ntasks': 'Tasks',
                            'N': 'Nodes',          'nodes': 'Nodes',
                            't': 'Time Limit',     'time': 'Time Limit',
                            'cpus-per-task': 'CPUs per Task',
                            'ntasks-per-node': 'Tasks per Node',
                            'mem': 'Memory',       'mem-per-cpu': 'Memory/CPU',
                            'o': 'Output File',    'output': 'Output File',
                            'e': 'Error File',     'error': 'Error File',
                        }

                        readable_name = flag_names.get(flag, flag)
                        # Strip inline comments (e.g. "medium   # partition: ...")
                        value = value.split('#')[0].strip()
                        directives[readable_name] = value
    except Exception:
        pass

    return directives


def handle_reset(case_dir, console):
    """
    Comment out restartFlag and restartTsId in simflow.config so the
    simulation starts fresh from the beginning.
    """
    from src.core.simflow_config import SimflowConfig

    try:
        cfg = SimflowConfig.find(case_dir)
    except FileNotFoundError as e:
        console.print(f"[red]Error: {e}[/red]")
        return False

    # Check whether either key is actually active (uncommented)
    active_keys = [k for k in ('restartFlag', 'restartTsId') if k in cfg]

    if not active_keys:
        console.print("[dim]restartFlag and restartTsId are already commented out — nothing to reset.[/dim]")
        return True

    try:
        cfg.comment_out_keys(active_keys)
        commented = ', '.join(active_keys)
        console.print(f"[green]✓ simflow.config reset:[/green] {commented} commented out")
        console.print()
    except Exception as e:
        console.print(f"[red]Error updating simflow.config: {e}[/red]")
        return False

    return True


_APPLY_RESTART_BLOCK = """\
# -----------------------------------------------------------------------------
# Auto-restart configuration (managed by 'run main --dependency')
# Set to 1 by flexflow-manager when chaining dependent jobs; resets on fresh submit
# -----------------------------------------------------------------------------
APPLY_RESTART=0

if [ "$APPLY_RESTART" -eq 1 ]; then
    echo "Step 1b: Configuring auto-restart..."

    LATEST_OTHD=$(ls -t othd_files/archive/*.othd othd_files/cleaned/*.othd othd_files/*.othd 2>/dev/null | head -1)
    if [ -z "$LATEST_OTHD" ]; then
        echo "Error: APPLY_RESTART=1 but no .othd files found under othd_files/"
        exit 1
    fi

    LAST_TSID=$(grep "^tsId " "$LATEST_OTHD" | tail -1 | awk '{print $2}')
    if [ -z "$LAST_TSID" ]; then
        echo "Error: Could not read tsId from $LATEST_OTHD"
        exit 1
    fi

    echo "  Last tsId: $LAST_TSID (from $(basename "$LATEST_OTHD"))"

    grep -q "restartTsId" "$CONFIG_FILE" \\
        && sed -i "s/^#*[[:space:]]*restartTsId[[:space:]]*=.*/restartTsId = $LAST_TSID/" "$CONFIG_FILE" \\
        || echo "restartTsId = $LAST_TSID" >> "$CONFIG_FILE"
    grep -q "restartFlag" "$CONFIG_FILE" \\
        && sed -i "s/^#*[[:space:]]*restartFlag[[:space:]]*=.*/restartFlag = 1/" "$CONFIG_FILE" \\
        || echo "restartFlag = 1" >> "$CONFIG_FILE"

    echo "  ✓ simflow.config updated: restartTsId = $LAST_TSID, restartFlag = 1"
    echo ""
fi
"""


def _set_apply_restart(script_path: Path, enable: bool, console) -> bool:
    """
    Set APPLY_RESTART=0/1 in mainFlex.sh.

    If the flag variable is already present, flips it in place.
    If the block is absent (older script), injects it before the
    'Validate executables' section (or before $MPISIMFLOW as fallback).
    """
    import re

    try:
        text = script_path.read_text()
    except Exception as e:
        console.print(f"[red]Error reading {script_path.name}: {e}[/red]")
        return False

    target = '1' if enable else '0'

    if re.search(r'^APPLY_RESTART=[01]', text, re.MULTILINE):
        new_text = re.sub(r'^APPLY_RESTART=[01]', f'APPLY_RESTART={target}',
                          text, flags=re.MULTILINE)
    else:
        # Block missing — inject before the validate/run section
        marker = re.search(
            r'^# -{5,}\n# Validate executables',
            text, re.MULTILINE
        )
        if not marker:
            marker = re.search(r'^\$MPISIMFLOW\b', text, re.MULTILINE)

        block = _APPLY_RESTART_BLOCK.replace('APPLY_RESTART=0',
                                              f'APPLY_RESTART={target}', 1)
        if marker:
            pos = marker.start()
            new_text = text[:pos] + block + '\n' + text[pos:]
        else:
            new_text = text + '\n' + block

        console.print(f"[dim]Injected APPLY_RESTART block into {script_path.name}[/dim]")

    try:
        script_path.write_text(new_text)
    except Exception as e:
        console.print(f"[red]Error writing {script_path.name}: {e}[/red]")
        return False

    action = "enabled" if enable else "reset"
    console.print(f"[dim]{script_path.name}: APPLY_RESTART {action}[/dim]")
    return True


def handle_restart(case_dir, restart_tsid, console):
    """
    Update simflow.config with restartTsId and restartFlag = 1.

    Uncomments #restartTsId / #restartFlag if they are commented out,
    or appends them if absent entirely.
    """
    from src.core.simflow_config import SimflowConfig

    try:
        cfg = SimflowConfig.find(case_dir)
    except FileNotFoundError as e:
        console.print(f"[red]Error: {e}[/red]")
        return False

    updates = {
        'restartTsId': restart_tsid,
        'restartFlag': 1,
    }

    try:
        cfg.update_values(updates)
        console.print(f"[green]✓ simflow.config updated:[/green] restartTsId = {restart_tsid}, restartFlag = 1")
        console.print()
    except Exception as e:
        console.print(f"[red]Error updating simflow.config: {e}[/red]")
        return False

    return True


LAST_WRITTEN = "the last written .rst file (restartTsId commented out, restartFlag = 1)"


def handle_restart_last(case_dir, console):
    """simflow.config: restartFlag = 1 and no restartTsId, so the solver resumes from
    the last written (unnumbered) .rst file."""
    from src.core.simflow_config import SimflowConfig

    try:
        cfg = SimflowConfig.find(case_dir)
        cfg.comment_out_keys(['restartTsId'])
        cfg.update_values({'restartFlag': 1})
    except Exception as e:
        console.print(f"[red]Error updating simflow.config: {e}[/red]")
        return False
    console.print("[green]✓ simflow.config updated:[/green] restartTsId commented out, restartFlag = 1")
    console.print()
    return True


def confirm_restart(case_dir, args, console) -> bool:
    """Say what a restart will do and ask once; --yes skips the question."""
    what = (f"restartTsId = {args.restart}, restartFlag = 1" if args.restart
            else f"restart from {LAST_WRITTEN}")
    console.print()
    console.print(f"[bold cyan]Restart {case_dir.name}[/bold cyan]")
    console.print(f"  simflow.config: {what}")
    console.print("  then the main job is submitted")
    if getattr(args, 'yes', False):
        return True
    try:
        answer = input("Continue? [y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        answer = ''
    if answer in ('y', 'yes'):
        return True
    console.print("[yellow]Nothing changed, nothing submitted.[/yellow]")
    return False


def _log_submit(case_dir, line):
    """A line in the case's notes (`case status`); never fatal."""
    try:
        from src.core import case_status
        case_status.add_log(case_dir, line)
    except OSError:
        pass


def _restart_note(case_dir) -> str:
    """What simflow.config tells the solver to do: 'restartTsId 2750' or 'fresh start'."""
    try:
        from src.core.simflow_config import SimflowConfig
        cfg = SimflowConfig.find(case_dir)
        if cfg is not None and cfg.restart_flag and cfg.restart_tsid is not None:
            return f"restartTsId {int(cfg.restart_tsid)}"
        return "restartFlag off"
    except Exception:
        return ''


def submit_main_job(script_path, case_dir, args, console):
    """Submit main simulation job to SLURM."""

    # Check if SLURM is available
    if not check_slurm_available():
        console.print()
        console.print("[red]Error: SLURM commands not available[/red]")
        console.print("[dim]Cannot submit job without SLURM[/dim]")
        console.print()
        return

    has_dependency = bool(getattr(args, 'dependency', None))
    restart_last   = bool(getattr(args, 'restart_last', False))
    has_restart    = bool(getattr(args, 'restart',    None))

    if (has_restart or restart_last) and not confirm_restart(case_dir, args, console):
        return

    watch = bool(getattr(args, 'watch', False))
    if getattr(args, 'watch_delete', False) and not watch:
        console.print("[red]Not submitted:[/red] --watch-delete goes with --watch.")
        return
    follow = False      # the job follows a main job of this case, and resumes where it stops
    if watch and has_dependency:
        jobs = active_main_jobs(case_dir)
        if jobs is None:
            console.print("[red]Not submitted:[/red] the queue cannot be read, so it is not "
                          f"known whether job {args.dependency} is a main job of this case.")
            return
        follow = any(str(j.jobid) == str(args.dependency) for j in jobs)
        if jobs and not follow:
            # a mistyped id would start a second main job beside the one there
            names = ', '.join(f"{j.jobid} ({j.state})" for j in jobs)
            console.print(f"[red]Not submitted:[/red] {args.dependency} is not a main job of this "
                          f"case. Its main job: {names}.")
            return
    if follow and (has_restart or restart_last or getattr(args, 'reset', False)):
        console.print("[red]Not submitted:[/red] with --watch behind a main job the new one picks "
                      "its own restart step; leave out restart and reset.")
        return
    if watch:
        if not set_watch(script_path, args, console):
            return
        lost = [f"--{n.replace('_', '-')}" for n in ('account', 'qos', 'wall_time')
                if getattr(args, n, None)]
        if lost:
            console.print(f"[yellow]{', '.join(lost)} applies to this job only: the follow-on "
                          f"jobs take the script's #SBATCH lines.[/yellow]")
    else:
        unset_watch(script_path)

    if restart_last:
        console.print()
        console.print("[bold cyan]Preparing restart from the last written .rst file[/bold cyan]")
        console.print()
        if not handle_restart_last(case_dir, console):
            return
        _set_apply_restart(script_path, False, console)

    elif has_restart:
        # Explicit tsId: update config immediately (existing behaviour).
        # If a dependency is also given the job is still chained, but the
        # config is already correct so APPLY_RESTART is not needed.
        console.print()
        console.print(f"[bold cyan]Preparing restart from TSID {args.restart}[/bold cyan]")
        console.print()
        if not handle_restart(case_dir, args.restart, console):
            return
        _set_apply_restart(script_path, False, console)

    elif follow:
        # the script's own follow-on logic picks the step, from a whole .rst set
        _set_apply_restart(script_path, False, console)

    elif has_dependency:
        # No explicit tsId: defer config update to job start via APPLY_RESTART=1.
        console.print()
        console.print("[bold cyan]Auto-restart enabled: tsId will be detected at job start[/bold cyan]")
        console.print()
        if not _set_apply_restart(script_path, True, console):
            return

    else:
        # Fresh submit: ensure any leftover APPLY_RESTART=1 is cleared.
        _set_apply_restart(script_path, False, console)

    console.print()
    console.print("[bold cyan]Submitting Main Simulation Job[/bold cyan]")
    console.print()

    partition_override = getattr(args, 'partition', None)
    wall_time = getattr(args, 'wall_time', None)
    np_override = getattr(args, 'np', None)
    account = getattr(args, 'account', None)
    qos = getattr(args, 'qos', None)

    # Apply partition header if a template exists for the requested partition
    header_applied = False
    if partition_override:
        header_applied = apply_partition_header(script_path, partition_override, 'main', console)
        if header_applied:
            console.print(f"[dim]Applied {partition_override}.header to {script_path.name}[/dim]")
            console.print()

    # Apply task-count override directly to script before consistency check
    if np_override is not None:
        if np_override <= 0:
            console.print("[red]Error:[/red] -n/--np must be a positive integer.")
            return
        if not _set_script_ntasks(script_path, np_override, console):
            return

    # Ensure the SBATCH job name matches the expected name before submitting
    if not check_jobname_consistency(script_path, case_dir, 'main', console):
        return

    # Display job info after any script modifications
    table = Table(box=box.SIMPLE, show_header=False)
    table.add_column("Field", style="cyan")
    table.add_column("Value")

    table.add_row("Case", case_dir.name)
    table.add_row("Script", script_path.name)

    if restart_last:
        table.add_row("Mode", "Restart from the last written .rst file")
    elif has_restart:
        table.add_row("Mode", f"Restart from TSID {args.restart}")
    elif follow:
        table.add_row("Mode", "Follow-on (restarts from the newest whole .rst set)")
    elif has_dependency:
        table.add_row("Mode", "Auto-restart (tsId detected at job start)")
    else:
        table.add_row("Mode", "New simulation")

    if hasattr(args, 'dependency') and args.dependency:
        table.add_row("Dependency", f"Wait for job {args.dependency}")

    sbatch_info = parse_sbatch_directives(script_path)
    if sbatch_info.get('Job Name'):
        table.add_row("Job Name", sbatch_info['Job Name'])

    if partition_override:
        script_partition = sbatch_info.get('Partition', '—')
        table.add_row("Partition", f"[bold yellow]{script_partition}[/bold yellow]")
    elif sbatch_info.get('Partition'):
        table.add_row("Partition", sbatch_info['Partition'])

    if sbatch_info.get('Tasks'):
        table.add_row("Tasks", sbatch_info['Tasks'])

    if wall_time:
        table.add_row("Wall Time", f"[bold yellow]{wall_time}[/bold yellow] [dim](this submission only)[/dim]")

    if account:
        table.add_row("Account", f"[bold yellow]{account}[/bold yellow]")

    if qos:
        table.add_row("QOS", f"[bold yellow]{qos}[/bold yellow]")

    console.print(table)
    console.print()

    # Enforce np consistency before submission
    if not check_task_consistency(script_path, case_dir, console, enforce_np_match=True):
        return

    try:
        # Build sbatch command
        cmd = ['sbatch']

        # Add dependency if specified
        if hasattr(args, 'dependency') and args.dependency:
            if follow:
                # afterany: a run cut off by its walltime does not end "ok"
                cmd.append(f'--dependency=afterany:{args.dependency}')
                cmd.append(f'--export=ALL,CHAIN_PARENT={args.dependency},CHAIN_COUNT=1')
            else:
                cmd.append(f'--dependency=afterok:{args.dependency}')

        # Fall back to --partition CLI flag only when no header file was applied
        if partition_override and not header_applied:
            cmd.append(f'--partition={partition_override}')

        # Wall-time override — temporary, does not modify the script
        if wall_time:
            cmd.append(f'--time={wall_time}')

        # Add account if specified
        if account:
            cmd.append(f'--account={account}')

        # Add QOS if specified
        if qos:
            cmd.append(f'--qos={qos}')

        cmd.append(script_path.name)

        # Submit job using sbatch
        result = subprocess.run(
            cmd,
            cwd=case_dir,
            capture_output=True,
            text=True,
            check=True
        )

        # Parse job ID from output
        # SLURM typically outputs: "Submitted batch job 12345"
        output = result.stdout.strip()
        job_id = None
        if 'Submitted batch job' in output:
            job_id = output.split()[-1]

        if job_id:
            how = ("resume from the last written .rst file" if restart_last else
                   f"resume from {args.restart}" if has_restart else
                   f"after job {args.dependency}, resuming where it stops" if has_dependency
                   else "fresh start" if getattr(args, 'reset', False) else None)
            note = _restart_note(case_dir)
            _log_submit(case_dir, f"main job {job_id} submitted"
                        + (f": {how}" if how else '') + (f" (simflow.config: {note})" if note else ''))
            console.print(f"[green]✓ Job submitted successfully[/green]")
            console.print()
            console.print(f"[bold]Job ID:[/bold] {job_id}")
            console.print()
            console.print("[dim]Monitor with:[/dim]")
            console.print(f"[dim]  run sq              # Show queue[/dim]")
            console.print(f"[dim]  run sq watch       # Live queue monitoring[/dim]")
            console.print(f"[dim]  squeue -j {job_id}   # Check specific job[/dim]")
            console.print(f"[dim]  scancel {job_id}     # Cancel job[/dim]")
            console.print()
            console.print("[dim]After completion:[/dim]")
            console.print(f"[dim]  run post full       # Submit postprocessing[/dim]")
        else:
            console.print("[green]✓ Job submitted[/green]")
            console.print(f"[dim]{output}[/dim]")

        console.print()

    except subprocess.CalledProcessError as e:
        console.print("[red]✗ Job submission failed[/red]")
        console.print()
        if e.stderr:
            console.print("[red]Error:[/red]")
            console.print(e.stderr)
        console.print()
    except Exception as e:
        console.print(f"[red]✗ Error: {e}[/red]")
        console.print()


def check_slurm_available():
    """Check if SLURM commands are available."""
    try:
        subprocess.run(['which', 'sbatch'], capture_output=True, check=True)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


def show_main_help():
    """Show help for run main command."""
    from src.utils.colors import Colors

    print(f"""
{Colors.BOLD}{Colors.CYAN}Run Main - Submit Main Simulation Job{Colors.RESET}

Submit the main simulation job script to SLURM queue.
This runs the primary FlexFlow simulation (mpiSimflow).

{Colors.BOLD}USAGE:{Colors.RESET}
    run main [--case NAME] [options]
    run main restart [--case NAME] [--time TSID] [options]
    run main reset [--case NAME] [options]
    run main [restart] [--case NAME] --watch [options]

{Colors.BOLD}SUBCOMMANDS:{Colors.RESET}
    {Colors.YELLOW}restart{Colors.RESET}               Restart the case. Asks for confirmation first (-y skips it)
                          with --time TSID: from that numbered restart set
                          without --time:   from the last written (unnumbered) .rst file
    {Colors.YELLOW}reset{Colors.RESET}                 Comment out restartFlag/restartTsId and start fresh

A main job of the case already queued or running is not doubled: nothing is
submitted (two jobs mix the history and restart files). --dependency chains
the job behind it instead; --dry-run only warns.

{Colors.BOLD}OPTIONS:{Colors.RESET}
    {Colors.YELLOW}--time TSID{Colors.RESET}           With restart: the step to restart from
    {Colors.YELLOW}-y, --yes{Colors.RESET}             With restart: do not ask for confirmation
    {Colors.YELLOW}-n, --np N{Colors.RESET}            Set #SBATCH -n/--ntasks in main script before submit
    {Colors.YELLOW}--dependency JOB_ID{Colors.RESET}   Wait for another job to complete first
    {Colors.YELLOW}--watch{Colors.RESET}               For a run left alone (see WATCHING below)
    {Colors.YELLOW}--watch-delete{Colors.RESET}        With --watch: free disk as the run goes
    {Colors.YELLOW}--partition NAME{Colors.RESET}      Apply partition header to script before submission
    {Colors.YELLOW}--account NAME{Colors.RESET}         Set SLURM account (passed to sbatch)
    {Colors.YELLOW}--qos NAME{Colors.RESET}             Set SLURM QOS (passed to sbatch)
    {Colors.YELLOW}--wall-time HH:MM:SS{Colors.RESET}  Override wall time for this submission only
    {Colors.YELLOW}--delete-above{Colors.RESET}        Delete the restart sets above the start step without asking
    {Colors.YELLOW}--dry-run{Colors.RESET}             Show what would be submitted
    {Colors.YELLOW}--show{Colors.RESET}                Display the script content
    {Colors.YELLOW}-h, --help{Colors.RESET}            Show this help message

{Colors.BOLD}EXAMPLES:{Colors.RESET}
    # Submit main simulation
    run main Case001

    # Submit from context
    use case:Case001
    run main

    # Restart from timestep 5000 (sets restartTsId = 5000, restartFlag = 1)
    run main restart Case001 --time 5000

    # Restart from the last written .rst file (restartTsId commented out)
    run main restart Case001

    # Start fresh, ignoring restartFlag/restartTsId in simflow.config
    run main reset Case001

    # Chain after preprocessing
    run main Case001 --dependency 12345

    # Apply partition header before submit
    run main Case001 --partition shared

    # Set task count before submit
    run main Case001 -n 120

    # Set account and QOS
    run main Case001 --account myaccount --qos high

    # Preview what will be submitted
    run main Case001 --dry-run

{Colors.BOLD}SCRIPT PRIORITY:{Colors.RESET}
    The command looks for scripts in this order:
    1. mainFlex.sh
    2. submit.sh
    3. main.sh

{Colors.BOLD}JOB DEPENDENCIES:{Colors.RESET}
    Use --dependency to chain jobs:
    • Job will wait in queue until dependency completes
    • Uses SLURM's --dependency=afterok:JOB_ID
    • Useful for preprocessing → main → postprocessing chains

{Colors.BOLD}WATCHING (--watch):{Colors.RESET}
    mainFlex.sh is rebuilt from the template with the case's own #SBATCH lines
    (the old one is kept as mainFlex.sh.bak; lines that would go are listed and
    asked about, -y skips that). The job then
    • runs `auto apply all` for the case every 3 h, deleting nothing
    • with --watch-delete, each round also deletes the PLTs and .out of the
      steps whose binary PLT is verified on the remote, and thins the .rst
      (keep_rst, keep_newest_rst); `case download plt` fetches a PLT back
    • submits a follow-on job that starts when it ends and resumes from the
      newest whole .rst set
    For a run already going:  run main --case NAME --watch --dependency <its id>
    To end it: create a file STOP in the case folder (scancel the waiting job
    too). A submit without --watch turns it off.

{Colors.BOLD}TYPICAL WORKFLOW:{Colors.RESET}
    # Option 1: Manual chain
    run pre Case001             # Get job ID (e.g., 12345)
    run main Case001 --dependency 12345

    # Option 2: Restart simulation
    run main Case001            # Initial run
    # ... simulation runs, stops at TSID 5000
    run main restart Case001 --time 5000

{Colors.BOLD}AFTER SUBMISSION:{Colors.RESET}
    {Colors.GREEN}Monitor job status:{Colors.RESET}
    • run sq              # Show all your jobs
    • run sq watch       # Live queue monitoring
    • squeue -j <job_id>  # Check specific job

    {Colors.GREEN}Next steps:{Colors.RESET}
    • Wait for simulation to complete
    • Check output files (*.out, *.rst, *.othd, *.oisd)
    • Submit postprocessing: run post full
""")
