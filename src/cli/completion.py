"""
Tab completion for `caspian`, `flexflow` and `ff` in the outer shell (bash, zsh, fish).

The scripts hold no command names. Each Tab calls `main.py --complete LINE`,
which asks shellkit, so the outer shell offers what the interactive shell
offers and nothing here goes stale.
"""

import os
import sys
from pathlib import Path

NAMES = ('caspian', 'flexflow', 'ff')
MAIN = Path(__file__).resolve().parents[2] / 'main.py'


def _asker() -> str:
    return f'{sys.executable or "python3"} {MAIN}'


def _bash() -> str:
    return f'''# Bash completion for caspian, flexflow and ff: asks the program, holds no command names
_flexflow_complete() {{
    local IFS=$'\\n'
    COMPREPLY=( $({_asker()} --complete "${{COMP_LINE:0:COMP_POINT}}" 2>/dev/null) )
}}
complete -F _flexflow_complete {' '.join(NAMES)}
'''


def _zsh() -> str:
    return f'''#compdef {' '.join(NAMES)}
# Zsh completion for caspian, flexflow and ff: asks the program, holds no command names
_flexflow_complete() {{
    local -a words_out
    words_out=( ${{(f)"$({_asker()} --complete "${{BUFFER[1,CURSOR]}}" 2>/dev/null)"}} )
    compadd -S '' -a words_out
}}
_flexflow_complete "$@"
'''


def _fish() -> str:
    return "\n".join(
        ['# Fish completion for caspian, flexflow and ff: asks the program, holds no command names']
        + [f"complete -c {n} -f -a '({_asker()} --complete (commandline -cp) 2>/dev/null)'"
           for n in NAMES]) + "\n"


def generate_completion_script(shell='bash'):
    """
    Generate shell completion script
    
    Parameters:
    -----------
    shell : str
        Shell type: 'bash', 'zsh', or 'fish'
    
    Returns:
    --------
    str
        Completion script content
    """
    if shell == 'bash':
        return _bash()
    elif shell == 'zsh':
        return _zsh()
    elif shell == 'fish':
        return _fish()
    else:
        raise ValueError(f"Unsupported shell: {shell}")


def get_completion_install_path(shell='bash'):
    """
    Get the installation path for completion scripts
    
    Parameters:
    -----------
    shell : str
        Shell type: 'bash', 'zsh', or 'fish'
    
    Returns:
    --------
    Path
        Installation path for the completion script
    """
    home = Path.home()
    
    if shell == 'bash':
        # Always use user directory to avoid permission issues
        completion_dir = home / '.bash_completion.d'
        completion_dir.mkdir(exist_ok=True)
        return completion_dir / 'caspian'
    
    elif shell == 'zsh':
        # Use user's zsh completion directory
        zsh_completion_dir = home / '.zsh' / 'completion'
        zsh_completion_dir.mkdir(parents=True, exist_ok=True)
        return zsh_completion_dir / '_caspian'
    
    elif shell == 'fish':
        # Use fish user completions directory
        fish_completion_dir = home / '.config' / 'fish' / 'completions'
        fish_completion_dir.mkdir(parents=True, exist_ok=True)
        return fish_completion_dir / 'caspian.fish'
    
    else:
        raise ValueError(f"Unsupported shell: {shell}")


def install_completion(shell='bash', verbose=False):
    """
    Install shell completion for the specified shell
    
    Parameters:
    -----------
    shell : str
        Shell type: 'bash', 'zsh', or 'fish'
    verbose : bool
        Enable verbose output
    
    Returns:
    --------
    bool
        True if installation successful, False otherwise
    """
    try:
        script = generate_completion_script(shell)
        install_path = get_completion_install_path(shell)
        
        # Write completion script
        install_path.parent.mkdir(parents=True, exist_ok=True)
        install_path.write_text(script)
        
        if verbose:
            print(f"Installed {shell} completion to: {install_path}")
        
        # Add instructions for enabling completion
        if shell == 'bash':
            bash_rc = Path.home() / '.bashrc'
            completion_source = f"\n# Caspian completion\n"
            
            if not install_path.parent.name == 'bash_completion.d':
                completion_source += f"[[ -f {install_path} ]] && source {install_path}\n"
                
                # Check if already in .bashrc
                if bash_rc.exists():
                    bashrc_content = bash_rc.read_text()
                    if str(install_path) not in bashrc_content:
                        if verbose:
                            print(f"\nAdd this to your {bash_rc}:")
                            print(completion_source)
        
        elif shell == 'zsh':
            zsh_rc = Path.home() / '.zshrc'
            completion_dir = install_path.parent
            completion_source = f"\n# Caspian completion\nfpath=({completion_dir} $fpath)\nautoload -Uz compinit && compinit\n"
            
            if zsh_rc.exists():
                zshrc_content = zsh_rc.read_text()
                if str(completion_dir) not in zshrc_content:
                    if verbose:
                        print(f"\nAdd this to your {zsh_rc}:")
                        print(completion_source)
        
        elif shell == 'fish':
            # Fish automatically loads completions from this directory
            if verbose:
                print("Fish will automatically load completions on next shell restart")
        
        return True
    
    except PermissionError as e:
        print(f"Error: Permission denied writing to {install_path.parent}")
        print(f"The completion script will be saved to a user directory instead.")
        return False
    except Exception as e:
        print(f"Error installing {shell} completion: {e}")
        if verbose:
            import traceback
            traceback.print_exc()
        return False


def uninstall_completion(shell='bash', verbose=False):
    """
    Uninstall shell completion for the specified shell
    
    Parameters:
    -----------
    shell : str
        Shell type: 'bash', 'zsh', or 'fish'
    verbose : bool
        Enable verbose output
    
    Returns:
    --------
    bool
        True if uninstallation successful, False otherwise
    """
    try:
        install_path = get_completion_install_path(shell)
        
        if install_path.exists():
            install_path.unlink()
            if verbose:
                print(f"Removed {shell} completion from: {install_path}")
            return True
        else:
            if verbose:
                print(f"No {shell} completion found at: {install_path}")
            return False
    
    except Exception as e:
        print(f"Error uninstalling {shell} completion: {e}")
        return False


def detect_shell():
    """
    Detect the current shell
    
    Returns:
    --------
    str
        Shell name ('bash', 'zsh', or 'fish'), or None if unknown
    """
    shell = os.environ.get('SHELL', '')
    
    if 'bash' in shell:
        return 'bash'
    elif 'zsh' in shell:
        return 'zsh'
    elif 'fish' in shell:
        return 'fish'
    else:
        return None


if __name__ == '__main__':
    # Test script generation
    import sys
    
    if len(sys.argv) > 1:
        shell_type = sys.argv[1]
        print(generate_completion_script(shell_type))
    else:
        print("Usage: python completion.py [bash|zsh|fish]")
