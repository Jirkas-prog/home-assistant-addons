#!/bin/bash
set -euo pipefail
checkdir=$(mktemp -d)
trap 'rm -rf "$checkdir"' EXIT
cd "$checkdir"
for board in "${@:-qemu_cortex_m3}"; do
    west build -b "$board" -d build /opt/course/hello -p always
    test -s build/zephyr/zephyr.elf
    # Drive the same serial console as the interactive terminal, then exit QEMU with Ctrl+A, X.
    status=0
    timeout --kill-after=5 45 script -qec 'west build -d build -t run' /dev/null \
        < <(sleep 15; printf '\001x') >qemu.log 2>&1 || status=$?
    cat qemu.log
    if [[ $status != 0 ]]; then exit "$status"; fi
    grep -Fq 'Hello World!' qemu.log
    echo "PASS $board: compiled the course Hello World and ran it in QEMU."
done
