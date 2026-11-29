#!/bin/bash
set -euo pipefail
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
fetch() {
    curl --fail --location --retry 4 --silent --show-error "$1" --output "$2"
    echo "$3  $2" | sha256sum --check
}
sdk=https://github.com/zephyrproject-rtos/sdk-ng/releases/download/v1.0.1
fetch "$sdk/zephyr-sdk-1.0.1_linux-aarch64_minimal.tar.xz" sdk.tar.xz d79c5bfc68e679488659bea289a4026e52a64f03338875c8c9c850fff13cee30
mkdir -p "$ZEPHYR_SDK_INSTALL_DIR/gnu"
tar -xf sdk.tar.xz -C "$ZEPHYR_SDK_INSTALL_DIR" --strip-components=1
fetch "$sdk/toolchain_gnu_linux-aarch64_arm-zephyr-eabi.tar.xz" arm.tar.xz b9805b691f2f0a8926c92694cae378d05ba07b76abca745e216fcc52753cc4d6
fetch "$sdk/toolchain_gnu_linux-aarch64_x86_64-zephyr-elf.tar.xz" x86.tar.xz 5d7c7dda380d8687039271fe4973a739de2b7e99ba0d47a3e0634c1678761ef7
for archive in arm.tar.xz x86.tar.xz; do
    tar -xf "$archive" -C "$ZEPHYR_SDK_INSTALL_DIR/gnu"
done
"$ZEPHYR_SDK_INSTALL_DIR/setup.sh" -h
fetch "https://github.com/coder/code-server/releases/download/v4.146.0/code-server_4.146.0_arm64.deb" editor.deb 485d87c3c8df5978a89419d4fed0b3e0604a9b203bd177c7effa47bf21055a97
dpkg -i editor.deb
fetch "https://open-vsx.org/api/MS-CEINTL/vscode-language-pack-cs/1.131.0/file/MS-CEINTL.vscode-language-pack-cs-1.131.0.vsix" /opt/setup/czech.vsix d0d3fe9ec630125e9f50983d18dd5c971a63599c3affd1beae262dbe66d62479
