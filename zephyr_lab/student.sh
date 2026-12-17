#!/bin/bash
set -euo pipefail
workspace=/config/workspace
mkdir -p "$workspace"
cd "$workspace"
# VS Code's Bash integration reads the student's .bashrc for every new shell.
venv_hook='source /opt/zephyr-lab/venv.bash'
if ! grep -Fxq "$venv_hook" "$HOME/.bashrc" 2>/dev/null; then
    printf '\n%s\n' "$venv_hook" >> "$HOME/.bashrc"
fi
if [[ ! -e "$HOME/.course-seeded" ]]; then
    if [[ ! -e zephyr-os-labs ]]; then
        seed=$(mktemp -d "$workspace/.seed.XXXXXX")
        cp -R /opt/course/. "$seed"
        mv -T "$seed" zephyr-os-labs
    fi
    touch "$HOME/.course-seeded"
fi
if [[ ! -e "$HOME/.cs-pack-1.131.0" ]]; then
    code-server --install-extension /opt/setup/czech.vsix && touch "$HOME/.cs-pack-1.131.0"
fi
python3 /opt/zephyr-lab/register-language-pack.py "$HOME/.local/share/code-server"
if [[ ! -e "$HOME/.verified-0.1.2" ]]; then
    (set -o pipefail
     if zephyr-check 2>&1 | tee "$HOME/zephyr-check.log"; then
         touch "$HOME/.verified-0.1.2"
     else
         echo "Workspace check failed. See ~/zephyr-check.log and run zephyr-check to retry." >&2
     fi) &
fi
exec code-server --bind-addr 127.0.0.1:3000 --auth none --disable-telemetry --disable-proxy "$workspace"
