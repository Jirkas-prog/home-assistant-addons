FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    bash build-essential ca-certificates cmake curl device-tree-compiler file git \
    gperf libatomic1 libgomp1 libncurses-dev libusb-1.0-0 make nasm nginx-light \
    ninja-build python3-dev python3-pip python3-venv util-linux wget xz-utils \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

ENV ZEPHYR_BASE=/opt/zephyrproject/zephyr \
    Zephyr_DIR=/opt/zephyrproject/zephyr/share/zephyr-package/cmake \
    ZEPHYR_SDK_INSTALL_DIR=/opt/zephyr-sdk \
    ZEPHYR_TOOLCHAIN_VARIANT=zephyr \
    PATH=/opt/venv/bin:${PATH} \
    CMAKE_BUILD_PARALLEL_LEVEL=2

COPY install-tools.sh /opt/setup/install-tools.sh
RUN bash /opt/setup/install-tools.sh

RUN python3 -m venv /opt/venv \
    && pip install --no-cache-dir west==1.5.0 \
    && git clone --depth 1 --branch v4.4.2 https://github.com/zephyrproject-rtos/zephyr.git "$ZEPHYR_BASE" \
    && test "$(git -C "$ZEPHYR_BASE" rev-parse HEAD)" = dccb09599635bdff17633fa7e9dab014b91dce90 \
    && cd /opt/zephyrproject && west init -l zephyr \
    && west update --narrow --fetch-opt=--depth=1 cmsis cmsis_6 hal_nordic hal_ti picolibc segger \
    && pip install --no-cache-dir -r "$ZEPHYR_BASE/scripts/requirements-base.txt" \
    && git config --system --add safe.directory "$ZEPHYR_BASE"

# Seed each new workspace from the same course revision. Keep its upstream notices.
RUN mkdir /opt/course && git -C /opt/course init \
    && git -C /opt/course fetch --depth=1 https://github.com/lenkakt/zephyr-os-labs.git 34be269712a6253697d920d152a8b34eda0d3f65 \
    && git -C /opt/course checkout --detach FETCH_HEAD && rm -rf /opt/course/.git
RUN useradd --no-create-home --home-dir /data/student --shell /bin/bash student
COPY nginx.conf /etc/nginx/nginx.conf
COPY start.sh student.sh venv.bash register-language-pack.py /opt/zephyr-lab/
COPY verify.sh /usr/local/bin/zephyr-check
RUN chmod 0755 /opt/zephyr-lab/*.sh /usr/local/bin/zephyr-check
RUN cd /opt/zephyrproject && west config --local zephyr.base zephyr
COPY workbench/ /usr/lib/code-server/lib/vscode/extensions/zephyr-lab-workbench/
COPY client-layout.js /opt/zephyr-lab/client-layout.js
RUN page=/usr/lib/code-server/lib/vscode/out/vs/code/browser/workbench/workbench.html \
    && grep -q "performance.mark('code/willLoadWorkbenchMain')" "$page" \
    && sed -i '/performance\.mark(.*code\/willLoadWorkbenchMain.*)/r /opt/zephyr-lab/client-layout.js' "$page"
COPY markdown-reader.js install-reader.py /opt/zephyr-lab/
RUN python3 /opt/zephyr-lab/install-reader.py \
    /usr/lib/code-server/lib/vscode/out/vs/code/browser/workbench/workbench.js \
    /opt/zephyr-lab/markdown-reader.js
ENTRYPOINT ["/opt/zephyr-lab/start.sh"]
