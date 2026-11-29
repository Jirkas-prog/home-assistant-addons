#!/bin/bash
set -euo pipefail
workspace=/config/workspace
mkdir -p "$workspace"
cd "$workspace"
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
if [[ ! -e "$HOME/.verified-0.1.0" ]]; then
    (set -o pipefail
     if zephyr-check 2>&1 | tee "$HOME/zephyr-check.log"; then
         touch "$HOME/.verified-0.1.0"
     else
         echo "Workspace check failed. See ~/zephyr-check.log and run zephyr-check to retry." >&2
     fi) &
fi
exec code-server --bind-addr 127.0.0.1:3000 --auth none --disable-telemetry --disable-proxy "$workspace"
