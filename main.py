#!/usr/bin/env python3
"""
Caspian - Main entry point.

This is the application entry point. The app is declared in src/cli/app.py;
the shell itself is shellkit's.

Usage:
    python main.py [--cli | --ui] [options]
    ff                       # interactive shell
    ff case show --case CS4SG1U1   # run one command and exit
    caspian ...              # the same, from the installed wrapper (`flexflow` too)
"""

import argparse
import sys
import os

# Add current directory to path for development mode
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.cli.app import create_app


def _parse_launch_mode(argv):
    """Split --cli/--ui (and the web app's own options) off argv.

    Everything else is left for the app: a command to run once, or nothing
    for the interactive shell.
    """
    parser = argparse.ArgumentParser(add_help=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--cli', action='store_true', help='Start the interactive shell (default)')
    group.add_argument('--ui', action='store_true', help='Start the web UI (src/web)')
    parser.add_argument('--root', default=None, help='--ui: workspace directory holding .cases (default: cwd)')
    parser.add_argument('--host', default='127.0.0.1', help='--ui: bind address (default: 127.0.0.1)')
    parser.add_argument('--port', type=int, default=8080, help='--ui: port to serve on (default: 8080)')

    known, rest = parser.parse_known_args(argv)
    return known, rest


def completions(line: str):
    """The words a Tab after `line` may complete to, as whole words, one per entry.

    The scripts `completion.py` writes call this through `main.py --complete`,
    so the outer shell offers what the interactive shell offers.
    """
    import io
    from rich.console import Console
    from shellkit import Runtime
    from shellkit.completion import complete

    quiet = Console(file=io.StringIO())
    runtime = Runtime(create_app(), console=quiet, err_console=quiet)
    first, _, after = line.partition(' ')
    if after and first in ('caspian', 'flexflow', 'ff'):       # the outer shell passes the whole line
        line = after
    current = '' if not line or line[-1].isspace() else line.split()[-1]
    words = []
    for cand in complete(runtime, line):
        words.append(current[:max(len(current) - cand.replace, 0)] + cand.text)
    return words


def _complete(line: str) -> int:
    print('\n'.join(completions(line)))
    return 0


def main() -> int:
    """
    Main entry point for the Caspian application.

    Returns:
        Exit code (0 for success, non-zero for error)
    """
    launch, rest = _parse_launch_mode(sys.argv[1:])

    if launch.ui:
        from src.web.server import run as run_web
        run_web(root=launch.root, host=launch.host, port=launch.port)
        return 0

    if rest and rest[0] == '--complete':
        return _complete(rest[1] if len(rest) > 1 else '')

    if rest and rest[0] in ('--version', '-V'):
        from __version__ import get_full_version_info
        print(get_full_version_info())
        return 0

    return create_app().run(rest)


if __name__ == '__main__':
    sys.exit(main())
