"""Execute run check command - Validate case directory and check SLURM status."""

import os
import re
from collections import Counter
from pathlib import Path
from datetime import datetime
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich import box
from ..shared_helpers import execute_on_all_cases, get_case_name_and_base_dir


# Words that select a focused check instead of naming a case
CHECK_MODES = ('headers', 'mesh')


def execute_check(args):
    """Execute run check command to validate case directory and check SLURM status."""

    # Handle help flag
    if hasattr(args, 'help') and args.help:
        show_check_help()
        return

    # Mode word: run check [headers|mesh] [--case NAME]
    mode = getattr(args, 'mode', None)
    if mode is not None and mode not in CHECK_MODES:
        print(f"Error: run check: '{mode}' is not a mode ({', '.join(CHECK_MODES)}); "
              f"the case is a flag now: --case {mode}")
        return
    args.check_mode = mode

    # Get case info
    case_name, base_dir = _get_case_info(args)
    if case_name is None:
        return

    # If wildcard, execute on all cases
    if case_name == "*":
        execute_on_all_cases(
            case_name, 
            base_dir,
            lambda case_dir, display_name: _execute_check_on_case(case_dir, args),
            "Check"
        )
        return

    # Single case execution
    case_dir = Path(case_name)
    if not case_dir.exists():
        print(f"Error: Case directory not found: {case_dir}")
        return
    
    _execute_check_on_case(case_dir.resolve(), args)


def _execute_check_on_case(case_dir: Path, args):
    """Execute check on a single case."""
    console = Console()
    verbose = hasattr(args, 'verbose') and args.verbose

    # Focused mode: only show job-script SBATCH header info
    if getattr(args, 'check_mode', None) == 'headers':
        check_job_headers(case_dir, console)
        return

    # Focused mode: element counts of the mesh, failing on triangles
    if getattr(args, 'check_mode', None) == 'mesh':
        from .mesh import check_mesh
        check_mesh(case_dir, console)
        return

    # Validate case directory
    console.print()
    console.print(f"[bold cyan]Validating case directory:[/bold cyan] {case_dir.name}")
    console.print()

    results = {}

    # 1. Check required files
    results['files'] = check_required_files(case_dir, verbose, console)

    # 2. Check required directories
    results['directories'] = check_required_directories(case_dir, verbose, console)

    # 3. Check job scripts
    results['scripts'] = check_job_scripts(case_dir, verbose, console)

    # 4. Check executable paths (if verbose)
    if verbose:
        results['executables'] = check_executable_paths(case_dir, verbose, console)

    # Display summary
    display_summary(results, console, verbose)

    # 5. Check last SLURM job status
    console.print()
    check_last_slurm_status(case_dir, verbose, console)


def _get_case_info(args):
    """Get case name and base directory."""
    # Try from args first
    if hasattr(args, 'case') and args.case:
        return args.case, Path.cwd()
    
    # Fall back to context
    case_name, base_dir = get_case_name_and_base_dir()
    
    if not case_name:
        print("Error: Case directory not specified")
        print("\nUsage: run check <case_directory>")
        print("   or: use case:<directory>, then run check")
        return None, None
    
    return case_name, base_dir

    if not case_dir.is_dir():
        print(f"Error: Not a directory: {case_dir}")
        return None

    return case_dir.resolve()


def check_required_files(case_dir, verbose, console):
    """Check for required files in case directory."""
    required_files = {
        'simflow.config': 'Simulation configuration',
        '*.geo': 'Geometry file for mesh generation',
        '*.def': 'Problem definition file',
        '*.srfs': 'Surface definitions'
    }
    # a volume file is read only when simflow.config names one
    from src.core.simflow_config import SimflowConfig
    vols = SimflowConfig.find(case_dir).get('vols')
    if vols:
        required_files[vols] = 'Volume definitions'

    results = []

    for pattern, description in required_files.items():
        if '*' in pattern:
            # Glob pattern
            matches = list(case_dir.glob(pattern))
            if matches:
                for match in matches:
                    results.append(('✓', match.name, description, 'green'))
                    if verbose:
                        console.print(f"  [green]✓[/green] {match.name} - {description}")
            else:
                results.append(('✗', pattern, description, 'red'))
                if verbose:
                    console.print(f"  [red]✗[/red] {pattern} - {description} [dim](not found)[/dim]")
        else:
            # Exact filename
            file_path = case_dir / pattern
            if file_path.exists():
                results.append(('✓', pattern, description, 'green'))
                if verbose:
                    console.print(f"  [green]✓[/green] {pattern} - {description}")
            else:
                results.append(('✗', pattern, description, 'red'))
                if verbose:
                    console.print(f"  [red]✗[/red] {pattern} - {description} [dim](not found)[/dim]")

    return results


def check_required_directories(case_dir, verbose, console):
    """Check for required directories."""
    required_dirs = {
        'othd_files': 'OTHD output files storage',
        'oisd_files': 'OISD output files storage',
        'binary': 'Binary data files',
    }

    # Check for rundir in simflow.config
    from src.core.simflow_config import SimflowConfig
    cfg = SimflowConfig.find(case_dir)
    if cfg.run_dir_str:
        output_dir = cfg.run_dir_str.replace('./', '')
        if output_dir:
            required_dirs[output_dir] = 'Output directory (from simflow.config)'

    results = []

    for dir_name, description in required_dirs.items():
        dir_path = case_dir / dir_name
        if dir_path.exists() and dir_path.is_dir():
            results.append(('✓', dir_name + '/', description, 'green'))
            if verbose:
                console.print(f"  [green]✓[/green] {dir_name}/ - {description}")
        else:
            results.append(('⚠', dir_name + '/', description, 'yellow'))
            if verbose:
                console.print(f"  [yellow]✗[/yellow] {dir_name}/ - {description} [dim](will be created)[/dim]")

    return results


def check_job_scripts(case_dir, verbose, console):
    """Check for job scripts."""
    # Check for scripts in priority order
    script_checks = [
        (['preFlex.sh', 'pre.sh', 'preprocessing.sh'], 'Preprocessing script'),
        (['mainFlex.sh', 'submit.sh', 'main.sh'], 'Main simulation script'),
        (['postFlex.sh', 'PostSubmit.sh', 'post.sh'], 'Postprocessing script'),
    ]

    results = []

    for script_names, description in script_checks:
        found = None
        for script_name in script_names:
            script_path = case_dir / script_name
            if script_path.exists():
                found = script_name
                # Check if executable
                is_executable = os.access(script_path, os.X_OK)
                if is_executable:
                    results.append(('✓', script_name, description + ' (executable)', 'green'))
                    if verbose:
                        console.print(f"  [green]✓[/green] {script_name} - {description} [dim](executable)[/dim]")
                else:
                    results.append(('⚠', script_name, description + ' (not executable)', 'yellow'))
                    if verbose:
                        console.print(f"  [yellow]⚠[/yellow] {script_name} - {description} [dim](not executable, run: chmod +x {script_name})[/dim]")
                break

        if not found:
            expected = script_names[0]
            results.append(('✗', expected, description, 'red'))
            if verbose:
                console.print(f"  [red]✗[/red] {expected} - {description} [dim](not found, looking for: {', '.join(script_names)})[/dim]")

    return results


def parse_sbatch_header(script_path: Path) -> dict:
    """
    Parse SBATCH header directives from a job script.

    Returns a dict with keys: job_name, partition, qos, ntasks, nodes,
    cpus_per_task, ntasks_per_node, time (values are str or None).
    """
    # short/long flag -> result key
    flags = {
        'J': 'job_name',          'job-name': 'job_name',
        'p': 'partition',         'partition': 'partition',
        'q': 'qos',               'qos': 'qos',
        'n': 'ntasks',            'ntasks': 'ntasks',
        'N': 'nodes',             'nodes': 'nodes',
        'cpus-per-task': 'cpus_per_task',
        'ntasks-per-node': 'ntasks_per_node',
        't': 'time',              'time': 'time',
    }
    result = {key: None for key in (
        'job_name', 'partition', 'qos', 'ntasks',
        'nodes', 'cpus_per_task', 'ntasks_per_node', 'time')}

    try:
        with open(script_path) as f:
            for line in f:
                stripped = line.strip()
                if not stripped.startswith('#SBATCH'):
                    continue
                body = stripped[len('#SBATCH'):].strip()
                # Accept "-J name", "--job-name name", "--job-name=name"
                m = re.match(r'(--?[A-Za-z-]+)(?:[=\s]+(\S+))?', body)
                if not m:
                    continue
                flag = m.group(1).lstrip('-')
                value = m.group(2)
                key = flags.get(flag)
                if key and value is not None:
                    result[key] = value.split('#')[0].strip()
    except Exception:
        pass

    return result


def check_job_headers(case_dir: Path, console: Console):
    """Show SBATCH header info (partition, tasks, walltime, ...) for job scripts."""
    script_checks = [
        ('pre',  ['preFlex.sh', 'pre.sh', 'preprocessing.sh']),
        ('main', ['mainFlex.sh', 'submit.sh', 'main.sh']),
        ('post', ['postFlex.sh', 'PostSubmit.sh', 'post.sh']),
    ]

    console.print()
    console.print(f"[bold cyan]Job script headers:[/bold cyan] {case_dir.name}")
    console.print()

    table = Table(box=box.SIMPLE, show_header=True, header_style="bold yellow")
    table.add_column("Stage", style="cyan")
    table.add_column("Script", style="white")
    table.add_column("Job Name")
    table.add_column("Partition")
    table.add_column("QOS")
    table.add_column("Tasks", justify="right")
    table.add_column("Nodes", justify="right")
    table.add_column("Wall time")

    def _v(x):
        return x if x else '[dim]—[/dim]'

    found_any = False
    for stage, names in script_checks:
        script_path = next((case_dir / n for n in names if (case_dir / n).exists()), None)
        if script_path is None:
            table.add_row(stage, '[dim]not found[/dim]', '—', '—', '—', '—', '—', '—')
            continue

        found_any = True
        h = parse_sbatch_header(script_path)
        table.add_row(
            stage,
            script_path.name,
            _v(h['job_name']),
            _v(h['partition']),
            _v(h['qos']),
            _v(h['ntasks']),
            _v(h['nodes']),
            _v(h['time']),
        )

    console.print(table)
    console.print()

    if not found_any:
        console.print("[yellow]No job scripts found in this case directory[/yellow]")
        console.print()


def check_executable_paths(case_dir, verbose, console):
    """Check if executable paths in scripts are valid."""
    executables_to_check = ['gmsh', 'simGmshCnvt', 'mpiSimflow', 'simPlt', 'simPlt2Bin']

    # Find all .sh files
    scripts = list(case_dir.glob('*.sh'))

    results = []

    if not scripts:
        return results

    console.print()
    console.print("[bold]Checking executable paths in scripts:[/bold]")

    for executable in executables_to_check:
        found_in_scripts = False
        valid_path = False

        # Check if mentioned in any script
        for script in scripts:
            try:
                with open(script) as f:
                    content = f.read()
                    if executable in content:
                        found_in_scripts = True
                        # Try to find if it's a valid path
                        import subprocess
                        result = subprocess.run(['which', executable], capture_output=True, text=True)
                        if result.returncode == 0:
                            valid_path = True
                            path = result.stdout.strip()
                            results.append(('✓', executable, f'Found in PATH: {path}', 'green'))
                            console.print(f"  [green]✓[/green] {executable} - [dim]{path}[/dim]")
                        break
            except Exception:
                pass

        if found_in_scripts and not valid_path:
            results.append(('⚠', executable, 'Mentioned in scripts but not in PATH', 'yellow'))
            console.print(f"  [yellow]⚠[/yellow] {executable} - [dim]mentioned in scripts but not in PATH[/dim]")
        elif not found_in_scripts:
            results.append(('—', executable, 'Not mentioned in scripts', 'dim'))
            console.print(f"  [dim]—[/dim] {executable} - [dim]not mentioned in scripts[/dim]")

    return results


def display_summary(results, console, verbose=False):
    """Display validation summary."""
    console.print()
    console.print("[bold cyan]Validation Summary:[/bold cyan]")
    console.print()

    # Count results
    total_checks = 0
    passed = 0
    warnings = 0
    errors = 0

    for category, items in results.items():
        for item in items:
            total_checks += 1
            if item[0] == '✓':
                passed += 1
            elif item[0] == '✗':
                errors += 1
            elif item[0] in ['⚠', '—']:
                warnings += 1

    # Create summary table
    table = Table(box=box.SIMPLE, show_header=False)
    table.add_column("Status", style="bold")
    table.add_column("Count", justify="right")

    table.add_row("[green]✓ Passed[/green]", str(passed))
    table.add_row("[yellow]⚠ Warnings[/yellow]", str(warnings))
    table.add_row("[red]✗ Errors[/red]", str(errors))
    table.add_row("[dim]Total checks[/dim]", str(total_checks))

    console.print(table)
    console.print()

    # Overall status
    if errors == 0:
        console.print("[bold green]✓ Case directory is valid![/bold green]")
        console.print()
        console.print("[dim]You can now submit jobs with:[/dim]")
        console.print("[dim]  run pre     # Submit preprocessing[/dim]")
        console.print("[dim]  run main    # Submit main simulation[/dim]")
        console.print("[dim]  run post full    # Submit postprocessing[/dim]")
    else:
        console.print("[bold red]✗ Case directory has errors![/bold red]")
        console.print()
        console.print("[dim]Please fix the errors before submitting jobs.[/dim]")
        if not verbose:
            console.print("[dim]Run with --verbose for more details:[/dim]")
            console.print("[dim]  run check --verbose[/dim]")

    console.print()


def show_check_help():
    """Show help for run check command."""
    from src.utils.colors import Colors

    print(f"""
{Colors.BOLD}{Colors.CYAN}Run Check - Validate Case Directory and SLURM Status{Colors.RESET}

Verify that the case directory has all required files and structure.
Also checks the status of the last submitted SLURM job.

{Colors.BOLD}USAGE:{Colors.RESET}
    run check [--case NAME] [options]
    run check headers [--case NAME]
    run check mesh [case_directory | file.msh]

{Colors.BOLD}SUBCOMMANDS:{Colors.RESET}
    {Colors.YELLOW}headers{Colors.RESET}        Show SBATCH header info (job name, partition, QOS, tasks,
                   nodes, CPUs/task, wall time) for pre/main/post scripts
    {Colors.YELLOW}mesh{Colors.RESET}           Count the elements of <problem>.msh by type and flag
                   triangles (preFlex.sh stops before simGmshCnvt if any)

{Colors.BOLD}OPTIONS:{Colors.RESET}
    {Colors.YELLOW}-v, --verbose{Colors.RESET}  Show detailed validation results and error messages
    {Colors.YELLOW}-h, --help{Colors.RESET}     Show this help message

{Colors.BOLD}EXAMPLES:{Colors.RESET}
    # Check specific case and last SLURM job
    run check Case001

    # Show SBATCH headers for the job scripts
    run check headers Case001

    # Count mesh elements and check for triangles
    run check mesh Case001
    run check mesh Case001/riser.msh

    # Check with detailed output
    run check Case001 --verbose

    # Check current case (from context)
    use case:Case001
    run check

{Colors.BOLD}WHAT IT CHECKS:{Colors.RESET}
    {Colors.GREEN}Files:{Colors.RESET}
    • simflow.config - Simulation configuration
    • *.geo - Geometry file for mesh generation
    • *.def - Problem definition file
    • *.srfs - Surface definitions
    • the volume file simflow.config names with vols =, if it does

    {Colors.GREEN}Directories:{Colors.RESET}
    • othd_files/ - OTHD output storage
    • oisd_files/ - OISD output storage
    • binary/ - Binary data files
    • Output directory (from simflow.config)

    {Colors.GREEN}Job Scripts:{Colors.RESET}
    • preFlex.sh (or pre.sh, preprocessing.sh)
    • mainFlex.sh (or submit.sh, main.sh)
    • postFlex.sh (or PostSubmit.sh, post.sh)

    {Colors.GREEN}Executables (with --verbose):{Colors.RESET}
    • gmsh - Mesh generator
    • simGmshCnvt - Mesh converter
    • mpiSimflow - Main simulation
    • simPlt - PLT file generator
    • simPlt2Bin - Binary PLT converter

    {Colors.GREEN}SLURM Job Status:{Colors.RESET}
    • Finds the latest slurm-*.out file (by modification time)
    • Checks for error keywords in the SLURM output
    • Displays job ID, modification time, and status
    • Shows up to 10 error messages if job failed

{Colors.BOLD}SLURM JOB STATUS INDICATORS:{Colors.RESET}
    • {Colors.GREEN}✓ SUCCESS{Colors.RESET} - No errors found in SLURM output
    • {Colors.RED}✗ FAILURE{Colors.RESET} - Error keywords detected in output

{Colors.BOLD}OUTPUT:{Colors.RESET}
    • {Colors.GREEN}✓{Colors.RESET} - Check passed
    • {Colors.YELLOW}⚠{Colors.RESET} - Warning (non-critical)
    • {Colors.RED}✗{Colors.RESET} - Error (must be fixed)

{Colors.BOLD}ERROR DETECTION:{Colors.RESET}
    The SLURM status check looks for common error keywords:
    • Error, ERROR, error, FAILED, Failed, Traceback
    • Segmentation fault, Out of memory, Cannot find
    • Fatal, Exception, etc.

    Use --verbose to see all detected errors.
""")


def find_latest_slurm_file(case_dir: Path):
    """
    Find the latest SLURM output file in case directory.
    
    Looks for files matching pattern: slurm-<jobid>.out
    Returns the file with the most recent modification time.
    
    Parameters:
    -----------
    case_dir : Path
        Case directory path
        
    Returns:
    --------
    Path or None
        Path to the latest SLURM file, or None if not found
    """
    slurm_files = list(case_dir.glob('slurm-*.out'))
    
    if not slurm_files:
        return None
    
    # Return file with most recent modification time
    return max(slurm_files, key=lambda p: p.stat().st_mtime)


def extract_job_id_from_filename(filename: str) -> str:
    """Extract job ID from SLURM filename."""
    match = re.match(r'slurm-(\d+)\.out', filename)
    if match:
        return match.group(1)
    return "Unknown"


# Open MPI's complaints about the InfiniBand device: printed by jobs that run well
INTERCONNECT_NOISE = re.compile(r'OpenFabrics|mlx5_\d|openib|error obtaining device attributes')


def check_slurm_output_for_errors(slurm_file: Path) -> tuple:
    """
    Check SLURM output file for errors.
    
    Parameters:
    -----------
    slurm_file : Path
        Path to SLURM output file
        
    Returns:
    --------
    tuple : (status, error_messages)
        status : str - 'success' or 'failure'
        error_messages : list - List of error messages found (empty if success)
    """
    error_keywords = [
        'Error',
        'ERROR',
        'error',
        'FAILED',
        'Failed',
        'failed',
        'Traceback',
        'traceback',
        'Segmentation fault',
        'segmentation fault',
        'Out of memory',
        'out of memory',
        'Cannot find',
        'cannot find',
        'No such file',
        'no such file',
        'exception',
        'Exception',
        'EXCEPTION',
        'fatal',
        'Fatal',
        'FATAL',
    ]
    
    error_messages = []
    
    try:
        with open(slurm_file, 'r', errors='ignore') as f:
            content = f.read()
            lines = content.split('\n')
            
            # Search for error keywords
            for i, line in enumerate(lines):
                if INTERCONNECT_NOISE.search(line):
                    continue
                for keyword in error_keywords:
                    if keyword in line and line.strip():
                        error_messages.append(line.strip())
                        break
    except Exception as e:
        return 'failure', [f"Could not read SLURM file: {str(e)}"]
    
    # every rank says the same thing: each message once, with its count
    error_messages = [m if n == 1 else f"{m} ({n} times)"
                      for m, n in Counter(error_messages).items()]

    # Determine status
    if error_messages:
        return 'failure', error_messages
    else:
        return 'success', []


def detect_job_stage(slurm_file: Path, case_dir: Path) -> str:
    """
    Detect which job stage (pre, main, post, sq, sb, sc) was submitted.
    
    Parameters:
    -----------
    slurm_file : Path
        Path to SLURM output file
    case_dir : Path
        Case directory path
        
    Returns:
    --------
    str : Stage name ('pre', 'main', 'post', 'sq', 'sb', 'sc', or 'unknown')
    """
    # Read SLURM file and look for clues about which script was executed
    try:
        with open(slurm_file, 'r', errors='ignore') as f:
            content = f.read().lower()
            
            # Look for script names in the SLURM output
            # Most sbatch submissions include the script path in the output
            if 'postflex.sh' in content or 'post.sh' in content or 'postsubmit' in content:
                return 'post'
            elif 'mainflex.sh' in content or 'main.sh' in content or 'submit.sh' in content:
                return 'main'
            elif 'preflex.sh' in content or 'pre.sh' in content or 'preprocessing' in content:
                return 'pre'
            elif 'SQ' in content or 'sb.py' in content:
                return 'sq'
            elif 'SB' in content or 'sb.py' in content:
                return 'sb'
            elif 'SC' in content or 'sc.py' in content:
                return 'sc'
    except Exception:
        pass
    
    # Fallback: Check the most recent script modification time
    stage_scripts = {
        'pre': ['preFlex.sh', 'pre.sh', 'preprocessing.sh'],
        'main': ['mainFlex.sh', 'submit.sh', 'main.sh'],
        'post': ['postFlex.sh', 'PostSubmit.sh', 'post.sh'],
    }
    
    slurm_mtime = slurm_file.stat().st_mtime
    latest_stage = None
    latest_mtime = 0
    
    for stage, scripts in stage_scripts.items():
        for script_name in scripts:
            script_path = case_dir / script_name
            if script_path.exists():
                mtime = script_path.stat().st_mtime
                # Check if script was modified after slurm file was created
                # or use it as a fallback if we can't determine from content
                if mtime > latest_mtime and mtime <= slurm_mtime:
                    latest_stage = stage
                    latest_mtime = mtime
    
    return latest_stage if latest_stage else 'unknown'


def check_last_slurm_status(case_dir: Path, verbose: bool, console: Console):
    """
    Check the last SLURM job status.
    
    Parameters:
    -----------
    case_dir : Path
        Case directory path
    verbose : bool
        Enable verbose output
    console : Console
        Rich console instance
    """
    slurm_file = find_latest_slurm_file(case_dir)
    
    if not slurm_file:
        console.print("[bold cyan]Last SLURM Job Status:[/bold cyan]")
        console.print("[dim]  No SLURM output files found[/dim]")
        console.print()
        return
    
    # Extract job ID
    job_id = extract_job_id_from_filename(slurm_file.name)
    
    # Get file modification time
    mtime = slurm_file.stat().st_mtime
    mod_time = datetime.fromtimestamp(mtime).strftime('%Y-%m-%d %H:%M:%S')
    
    # Detect which stage was submitted
    stage = detect_job_stage(slurm_file, case_dir)
    
    # Check for errors
    status, error_messages = check_slurm_output_for_errors(slurm_file)
    
    console.print("[bold cyan]Last SLURM Job Status:[/bold cyan]")
    console.print()
    
    # Create status table
    table = Table(box=box.ROUNDED, show_header=False)
    table.add_column("Field", style="cyan")
    table.add_column("Value", style="white")
    
    table.add_row("SLURM File", slurm_file.name)
    table.add_row("Job ID", job_id)
    table.add_row("Stage", f"[bold yellow]{stage.upper()}[/bold yellow]" if stage != 'unknown' else "[dim]unknown[/dim]")
    table.add_row("Modified", mod_time)
    
    if status == 'success':
        table.add_row("Status", "[bold green]✓ SUCCESS[/bold green]")
    else:
        table.add_row("Status", "[bold red]✗ FAILURE[/bold red]")
    
    console.print(table)
    console.print()
    
    # Show error details if any
    if error_messages:
        console.print("[bold yellow]Error Details:[/bold yellow]")
        
        # Limit to first 10 error messages
        displayed_errors = error_messages[:10]
        for i, error in enumerate(displayed_errors, 1):
            # Truncate long error messages
            if len(error) > 120:
                count = re.search(r' \(\d+ times\)$', error)
                tail = count.group(0) if count else ''
                error = error[:117 - len(tail)] + "..." + tail
            console.print(f"  [red]{i}.[/red] {error}")
        
        if len(error_messages) > 10:
            console.print(f"  [dim]... and {len(error_messages) - 10} more error(s)[/dim]")
        
        console.print()
        
        # Show hint
        if verbose:
            console.print("[dim]View full SLURM output with:[/dim]")
            console.print(f"[dim]  cat {slurm_file}[/dim]")
            console.print()
    else:
        console.print("[bold green]✓ No errors detected in SLURM output[/bold green]")
        console.print()
