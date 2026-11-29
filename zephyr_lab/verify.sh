#!/bin/bash
set -euo pipefail
checkdir=$(mktemp -d)
trap 'rm -rf "$checkdir"' EXIT
cd "$checkdir"
for board in "${@:-qemu_cortex_m3}"; do
    west build -b "$board" -d build /opt/course/hello -p always
    test -s build/zephyr/zephyr.elf
    status=0
    timeout --kill-after=5 12 west build -d build -t run >qemu.log 2>&1 || status=$?
    cat qemu.log
    if [[ $status != 0 && $status != 124 ]]; then exit "$status"; fi
    grep -Fq 'Hello World!' qemu.log
    echo "PASS $board: compiled the course Hello World and ran it in QEMU."
done
