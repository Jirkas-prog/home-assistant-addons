FROM python:3.13-alpine
RUN apk add --no-cache smartmontools tzdata \
    && test -x /usr/sbin/smartctl \
    && printf '%s\n' 'paho-mqtt==2.1.0 --hash=sha256:6db9ba9b34ed5bc6b6e3812718c7e06e2fd7444540df2455d2c51bd58808feee' \
    | pip install --no-cache-dir --no-deps --only-binary=:all: --require-hashes -r /dev/stdin
WORKDIR /app
COPY config.yaml ./
COPY app/ ./
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python", "server.py"]
