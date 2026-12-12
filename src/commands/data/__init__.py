"""
Data command group - Work with time-series data
Subcommands: show, table, stats, check
"""

from ..base import BaseCommand
from src.cli.context import (case_flag, no_words, context_flag, freq_arg, last_arg, node_arg, osgid_arg,
                             othid_arg, time_window)


class DataCommand(BaseCommand):
    """Data operations (show, stats)"""

    name = "data"
    description = "Data operations (show, stats)"
    category = "Core"

    def setup_parser(self, subparsers):
        """Setup argument parser for data command group"""
        parser = subparsers.add_parser(
            self.name,
            add_help=False,
            help=self.description
        )

        # Create subparsers for data subcommands
        data_subparsers = parser.add_subparsers(dest='data_subcommand',
                                                help='Data subcommands')

        # data show -- what the data holds, not the data itself
        show_parser = data_subparsers.add_parser('show', add_help=False,
                                                help='What the time-history data holds')
        case_flag(show_parser)
        no_words(show_parser)
        show_parser.add_argument('--json', action='store_true',
            help='Print one JSON document on stdout; messages go to stderr')
        show_parser.add_argument('--othd', action='store_true',
                                help='Report on the othd files only')
        show_parser.add_argument('--oisd', action='store_true',
                                help='Report on the oisd files only')
        show_parser.add_argument('-v', '--verbose', action='store_true',
                                help='Enable verbose output')
        show_parser.add_argument('-h', '--help', action='store_true',
                                help='Show help for show command')
        show_parser.add_argument('--examples', action='store_true',
                                help='Show usage examples')

        # data table -- the numbers, time down the rows
        table_parser = data_subparsers.add_parser('table', add_help=False,
                                                 help='Tabulate variables over time')
        case_flag(table_parser)
        no_words(table_parser)
        context_flag(table_parser, 'var', '--var', '--variable', dest='var', type=str,
                     action='append', metavar='NAME',
                     help='Variable or component to tabulate '
                          '(repeat, or comma-separate)')
        time_window(table_parser, 
                    t1_kwargs=dict(metavar='TSID', help='First tsId (alone: from there to the end)'),
                    t2_kwargs=dict(metavar='TSID', help='Last tsId'))
        last_arg(table_parser, help='Only the last N steps (of the `use t1:`/`t2:` window); not with a typed --t1/--t2')
        node_arg(table_parser, help='Node to read (default: 0)')
        table_parser.add_argument('--output', nargs='?', const=True, type=str, metavar='FILE',
                                 help='Write every row to a .csv instead of printing '
                                      '(no FILE: <case>/data_tables/<var>.csv)')
        table_parser.add_argument('--head', type=int, metavar='N',
                                 help='Print the first N rows (default: 10)')
        table_parser.add_argument('--tail', type=int, metavar='N',
                                 help='Print the last N rows')
        othid_arg(table_parser,
                  help='othId (probe set) to read from the othd files (default: the first)')
        osgid_arg(table_parser,
                  help='osgId (surface group) to read from the oisd files (default: the first)')
        table_parser.add_argument('--group', type=int, metavar='ID',
                                 help='The id in whichever files are read -- othId or osgId '
                                      '(prefer --othid/--osgid; not filled from context)')
        table_parser.add_argument('--othd', action='store_true',
                                 help='Take variables from the othd files')
        table_parser.add_argument('--oisd', action='store_true',
                                 help='Take variables from the oisd files')
        table_parser.add_argument('-v', '--verbose', action='store_true',
                                 help='Enable verbose output')
        table_parser.add_argument('-h', '--help', action='store_true',
                                 help='Show help for table command')
        table_parser.add_argument('--examples', action='store_true',
                                 help='Show usage examples')

        # data stats -- one row per variable
        stats_parser = data_subparsers.add_parser('stats', add_help=False,
                                                 help='Summarise variables over a window')
        case_flag(stats_parser)
        no_words(stats_parser)
        context_flag(stats_parser, 'var', '--var', '--variable', dest='var', type=str,
                     action='append', metavar='NAME',
                     help='Variable or component to summarise '
                          '(repeat, or comma-separate)')
        stats_parser.add_argument('--func', type=str, action='append', metavar='FUNC',
                                 help='min, max, mean, rms, std, range, maxloc, minloc, zeroloc, meanloc '
                                      '(repeat, or comma-separate)')
        time_window(stats_parser, 
                    t1_kwargs=dict(metavar='TSID', help='First tsId (alone: from there to the end)'),
                    t2_kwargs=dict(metavar='TSID', help='Last tsId'))
        last_arg(stats_parser, help='Only the last N steps (of the `use t1:`/`t2:` window); not with a typed --t1/--t2')
        node_arg(stats_parser, help='Node to read (default: 0)')
        stats_parser.add_argument('--output', type=str, metavar='FILE',
                                 help='Also write the summary to a .csv')
        freq_arg(stats_parser, metavar='N',
                 help='PLT output frequency for maxloc '
                      '(default: outFreq from simflow.config)')
        othid_arg(stats_parser,
                  help='othId (probe set) to read from the othd files (default: the first)')
        osgid_arg(stats_parser,
                  help='osgId (surface group) to read from the oisd files (default: the first)')
        stats_parser.add_argument('--group', type=int, metavar='ID',
                                 help='The id in whichever files are read -- othId or osgId '
                                      '(prefer --othid/--osgid; not filled from context)')
        stats_parser.add_argument('--othd', action='store_true',
                                 help='Take variables from the othd files')
        stats_parser.add_argument('--oisd', action='store_true',
                                 help='Take variables from the oisd files')
        stats_parser.add_argument('-v', '--verbose', action='store_true',
                                 help='Enable verbose output')
        stats_parser.add_argument('-h', '--help', action='store_true',
                                 help='Show help for stats command')
        stats_parser.add_argument('--examples', action='store_true',
                                 help='Show usage examples')

        # data check steady -- verdicts on the history
        check_parser = data_subparsers.add_parser('check', add_help=False,
                                                  help='Verdicts on the time history (steady)')
        check_subparsers = check_parser.add_subparsers(dest='data_check_subcommand',
                                                       help='Data check subcommands')
        steady_parser = check_subparsers.add_parser('steady', add_help=False,
                                                    help='Whether a variable has settled, and from which tsId')
        case_flag(steady_parser)
        no_words(steady_parser)
        context_flag(steady_parser, 'var', '--var', '--variable', dest='var', type=str,
                     action='append', metavar='NAME',
                     help='Variable or component to check (repeat, or comma-separate)')
        time_window(steady_parser,
                    t1_kwargs=dict(metavar='TSID', help='First tsId (alone: from there to the end)'),
                    t2_kwargs=dict(metavar='TSID', help='Last tsId'))
        last_arg(steady_parser, help='Only the last N steps (of the `use t1:`/`t2:` window); not with a typed --t1/--t2')
        node_arg(steady_parser, help='Node to read (default: 0)')
        othid_arg(steady_parser,
                  help='othId (probe set) to read from the othd files (default: the first)')
        osgid_arg(steady_parser,
                  help='osgId (surface group) to read from the oisd files (default: the first)')
        steady_parser.add_argument('--group', type=int, metavar='ID',
                                   help='The id in whichever files are read (prefer --othid/--osgid)')
        steady_parser.add_argument('--blocks', type=int, default=4, metavar='K',
                                   help='Blocks of whole cycles compared (default: 4)')
        steady_parser.add_argument('--min-cycles', type=int, default=10, metavar='M',
                                   help='Whole cycles needed in the window (default: 10)')
        steady_parser.add_argument('--tol', type=float, default=0.05, metavar='F',
                                   help='Largest amplitude and period spread (default: 0.05)')
        steady_parser.add_argument('--mean-tol', type=float, default=0.1, metavar='F',
                                   help='Largest mean shift, in std (default: 0.1)')
        steady_parser.add_argument('--othd', action='store_true',
                                   help='Take variables from the othd files')
        steady_parser.add_argument('--oisd', action='store_true',
                                   help='Take variables from the oisd files')
        steady_parser.add_argument('-v', '--verbose', action='store_true',
                                   help="Also print each variable's blocks")
        steady_parser.add_argument('-h', '--help', action='store_true',
                                   help='Show help for steady command')
        steady_parser.add_argument('--examples', action='store_true',
                                   help='Show usage examples')

        # Main data help flags
        parser.add_argument('-h', '--help', action='store_true',
                           help='Show help for data command')

        return parser

    def execute(self, args):
        """Execute data command"""
        if hasattr(args, 'data_subcommand') and args.data_subcommand == 'show':
            # Delegate to show subcommand
            from .show_impl import command as show_cmd
            show_cmd.execute_preview(args)
        elif hasattr(args, 'data_subcommand') and args.data_subcommand == 'table':
            from .table_impl import command as table_cmd
            table_cmd.execute_table(args)
        elif hasattr(args, 'data_subcommand') and args.data_subcommand == 'check':
            from .check_impl import command as check_cmd
            check_cmd.execute_check(args)
        elif hasattr(args, 'data_subcommand') and args.data_subcommand == 'stats':
            # Delegate to stats subcommand
            from .stats_impl import command as stats_cmd
            stats_cmd.execute_statistics(args)
        else:
            # Show help for data group
            self.show_help()

    def show_help(self):
        """Show help message"""
        from rich.console import Console
        from rich.table import Table
        from rich import box

        console = Console()
        console.print()
        console.print("[bold cyan]FlexFlow Data Command[/bold cyan]")
        console.print()
        console.print("Work with time-series data from OTHD/OISD files.")
        console.print()
        console.print("[bold]USAGE:[/bold]")
        console.print("    data <subcommand> [options]")
        console.print()

        # Create subcommands table
        table = Table(box=box.SIMPLE, show_header=True, header_style="bold yellow")
        table.add_column("Subcommand", style="cyan")
        table.add_column("Description", style="white")

        table.add_row("show", "What the data holds: files, nodes, span, variables")
        table.add_row("table", "The numbers themselves, time down the rows")
        table.add_row("stats", "min/max/mean/rms/std/range, maxloc/zeroloc/meanloc over a window")
        table.add_row("check steady", "Whether a variable has settled, and from which tsId")

        console.print("[bold]SUBCOMMANDS:[/bold]")
        console.print(table)
        console.print()
        console.print("[bold]EXAMPLES:[/bold]")
        console.print("    data show --case CS4SG1U1")
        console.print("    data show --case CS4SG1U1 --oisd")
        console.print("    data table --case CS4SG1U1 --var aleDisp_y --node 24 --tail 20")
        console.print("    data stats --case CS4SG1U1 --var aleDisp_y --func max,rms")
        console.print("    data stats --case CS4SG1U1 --var totTrac_y --func maxloc")
        console.print()


# Create command instance
command = DataCommand()
