#!/bin/bash
# Caspian Uninstallation Functions
# Functions for removing Caspian installation

# Source dependencies
source "$(dirname "${BASH_SOURCE[0]}")/config.sh"
source "$(dirname "${BASH_SOURCE[0]}")/ui.sh"
source "$(dirname "${BASH_SOURCE[0]}")/conda.sh"

uninstall_flexflow() {
    print_header

    print_step "Caspian Uninstallation"

    echo "This will remove:"
    echo "  • FlexFlow aliases from shell config files"
    echo "  • Caspian wrapper script from ~/.local/bin"
    echo "  • Conda environment: $CONDA_ENV_NAME"
    echo

    if ! ask_yes_no "Do you want to proceed with uninstallation?"; then
        print_info "Uninstallation cancelled"
        exit 0
    fi

    # Remove aliases from shell config files
    print_step "Removing aliases and configuration"

    for rc_file in "$HOME/.bashrc" "$HOME/.zshrc" "$HOME/.bash_profile" "$HOME/.profile"; do
        if [ -f "$rc_file" ]; then
            # Remove FlexFlow aliases
            if grep -q "FlexFlow aliases" "$rc_file" 2>/dev/null; then
                sed -i '/# FlexFlow aliases/,/# End FlexFlow aliases/d' "$rc_file" 2>/dev/null || true
                print_success "Removed aliases from $rc_file"
            fi

            # Remove conda initialize added by FlexFlow
            if grep -q "Added by FlexFlow installer" "$rc_file" 2>/dev/null; then
                sed -i '/# >>> conda initialize >>>/,/# <<< conda initialize <<</d' "$rc_file" 2>/dev/null || true
                print_success "Removed conda initialization from $rc_file"
            fi

            # Remove PATH addition
            if grep -q "Add local bin to PATH - added by FlexFlow" "$rc_file" 2>/dev/null; then
                sed -i '/# Add local bin to PATH - added by FlexFlow/,/^export PATH=/d' "$rc_file" 2>/dev/null || true
                print_success "Removed PATH modification from $rc_file"
            fi
        fi
    done

    # Remove wrapper script
    print_step "Removing wrapper scripts"

    for name in caspian flexflow; do
        # -L: the alias is a link, and may be left pointing at nothing
        if [ -f "$HOME/.local/bin/$name" ] || [ -L "$HOME/.local/bin/$name" ]; then
            rm -f "$HOME/.local/bin/$name"
            print_success "Removed $HOME/.local/bin/$name"
        fi
        if [ -f "/usr/local/bin/$name" ] || [ -L "/usr/local/bin/$name" ]; then
            print_info "Removing the system-wide command (requires sudo)..."
            sudo rm -f "/usr/local/bin/$name"
            print_success "Removed /usr/local/bin/$name"
        fi
    done

    # Remove conda environment
    remove_conda_env

    # Summary
    print_step "Uninstallation Complete"

    echo -e "${GREEN}╔══════════════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║                                                                      ║${NC}"
    echo -e "${GREEN}║                Caspian Successfully Uninstalled!                     ║${NC}"
    echo -e "${GREEN}║                                                                      ║${NC}"
    echo -e "${GREEN}╚══════════════════════════════════════════════════════════════════════╝${NC}"
    echo

    print_info "Next Steps:"
    echo
    echo "1. Reload your shell or open a new terminal"
    echo "2. The 'ff', 'caspian' and 'flexflow' commands should no longer be available"
    echo

    if [ -d "$FLEXFLOW_DIR" ]; then
        print_info "The Caspian source code is still in: $FLEXFLOW_DIR"
        print_info "You can delete it manually if you no longer need it"
    fi

    echo
    print_success "Goodbye! 👋"
}
