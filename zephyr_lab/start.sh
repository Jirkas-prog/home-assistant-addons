#!/bin/bash
set -euo pipefail
install -d -o student -g student -m 0750 /data/student
chown student:student /config
nginx -t
nginx
exec setpriv --reuid=student --regid=student --init-groups --no-new-privs \
    env -i HOME=/data/student USER=student LOGNAME=student SHELL=/bin/bash LANG=C.UTF-8 \
    PATH="$PATH" ZEPHYR_BASE="$ZEPHYR_BASE" ZEPHYR_SDK_INSTALL_DIR="$ZEPHYR_SDK_INSTALL_DIR" \
    Zephyr_DIR="$ZEPHYR_BASE/share/zephyr-package/cmake" ZEPHYR_TOOLCHAIN_VARIANT=zephyr \
    CMAKE_BUILD_PARALLEL_LEVEL=2 /opt/zephyr-lab/student.sh
