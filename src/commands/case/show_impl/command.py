"""
Info command implementation
"""

import os
import sys
from ....core.case import FlexFlowCase
from ....utils.logger import Logger
from ....utils.colors import Colors
from ....utils.json_out import reporting

# Modern libraries
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich import box


def execute_info(args):
    """
    Execute the info command

    Parameters:
    -----------
    args : argparse.Namespace
        Parsed command arguments
    """
    from .help_messages import print_info_help, print_info_examples

    # Handle help flag
    if hasattr(args, 'help') and args.help:
        print_info_help()
        print_info_examples()
        return

    # Show help if no case directory provided
    if not args.case:
        print_info_help()
        return

    with reporting(args, "case show") as report:
        _show(args, report)


def _show(args, report):
    logger = Logger(verbose=args.verbose)
    console = Console()
    entry = report.case(args.case) if report else {}

    try:
        # Load case
        logger.info(f"Loading case from: {args.case}")
        case = FlexFlowCase(args.case, verbose=args.verbose)
        
        # Create main info table
        table = Table(title="FlexFlow Case Information", box=box.ROUNDED, 
                     title_style="bold cyan", show_header=True, header_style="bold")
        table.add_column("Property", style="cyan", no_wrap=True)
        table.add_column("Value", style="white")
        
        # Basic info
        table.add_row("Case Directory", case.case_directory)
        table.add_row("Problem Name", case.problem_name)
        entry.update(problem=case.problem_name, output_dir=None, output_dir_exists=False,
                     time_increment=None, othd=None, oisd=None)

        # Output directory from simflow.config
        if 'dir' in case.config:
            output_dir = case.config['dir']
            # Resolve relative paths
            if not os.path.isabs(output_dir):
                output_dir_full = os.path.join(case.case_directory, output_dir)
            else:
                output_dir_full = output_dir

            # Check if it exists
            exists_marker = "✓" if os.path.exists(output_dir_full) else "✗"
            table.add_row("Output Directory", f"{output_dir} [{exists_marker}]")
            entry.update(output_dir=os.path.abspath(output_dir_full),
                         output_dir_exists=os.path.exists(output_dir_full))

        if hasattr(case, 'time_increment') and case.time_increment:
            table.add_row("Time Increment", f"{case.time_increment:.6f} s")
            entry["time_increment"] = float(case.time_increment)
        
        # Find OTHD files
        othd_files = case.find_othd_files()
        table.add_row("OTHD Files", f"{len(othd_files)} file(s)")
        
        entry["othd"] = {"files": len(othd_files)}
        if len(othd_files) > 0:
            # Load OTHD data to get info
            reader = case.othd_reader
            table.add_row("Nodes", f"{reader.num_nodes:,}")
            table.add_row("Timesteps", f"{len(reader.times):,}")
            if len(reader.times) > 0:
                table.add_row("Time Range", f"{reader.times[0]:.4f} → {reader.times[-1]:.4f} s")
            entry["othd"].update(nodes=int(reader.num_nodes), timesteps=len(reader.times),
                                 time=_span(reader.times))
        
        # Find OISD files
        oisd_files = case.find_oisd_files()
        entry["oisd"] = {"files": len(oisd_files)}
        if len(oisd_files) > 0:
            table.add_row("OISD Files", f"{len(oisd_files)} file(s)")
            # Load OISD data to get info
            reader = case.oisd_reader
            if len(reader.times) > 0:
                table.add_row("OISD Time Range", f"{reader.times[0]:.4f} → {reader.times[-1]:.4f} s")
            entry["oisd"].update(timesteps=len(reader.times), time=_span(reader.times))
        
        console.print()
        console.print(table)
        console.print()
        
        # Status indicator
        console.print("[green]✓[/green] [bold]Valid case structure[/bold]")
        console.print()
        
        logger.success("Info command completed")
        entry["ok"] = True
        
    except Exception as e:
        logger.error(str(e))
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


def _span(times):
    return [float(times[0]), float(times[-1])] if len(times) else None
