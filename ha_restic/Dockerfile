FROM python:3.13-alpine AS download
ARG TARGETARCH
RUN set -eu; \
    arch="${TARGETARCH:-$(apk --print-arch)}"; \
    case "$arch" in \
      amd64|x86_64) arch=amd64; hash=0ccd9fa7885074a24603b051e01bf9bd8b5e45d6a1791e9d9887e9e9372107f7 ;; \
      arm64|aarch64) arch=arm64; hash=1188daded239bccb5952a01d2ad33e77a0d3dc34f9d9fc1e7fdda618d44938ef ;; \
      *) exit 1 ;; \
    esac; \
    wget -q -O /restic.bz2 "https://github.com/restic/restic/releases/download/v0.20.0/restic_0.20.0_linux_${arch}.bz2"; \
    echo "$hash  /restic.bz2" | sha256sum -c -; \
    bunzip2 /restic.bz2; chmod 755 /restic

FROM python:3.13-alpine
RUN apk add --no-cache tzdata
RUN printf '%s\n' 'paho-mqtt==2.1.0 --hash=sha256:6db9ba9b34ed5bc6b6e3812718c7e06e2fd7444540df2455d2c51bd58808feee' \
    | pip install --no-cache-dir --no-deps --only-binary=:all: --require-hashes -r /dev/stdin
COPY --from=download /restic /usr/local/bin/restic
WORKDIR /app
COPY licenses/ ./licenses/
COPY config.yaml ./
COPY custom_components/restic_backup/ ./custom_components/restic_backup/
COPY app/ ./
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python", "server.py"]
