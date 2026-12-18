FROM python:3.13-alpine AS download
WORKDIR /app
COPY fetch_client.py upstream-sources.json scope.go scope_test.go ./
RUN python fetch_client.py
FROM golang:1.25-alpine AS build
WORKDIR /src
COPY --from=download /app/upstream/ ./
ENV CGO_ENABLED=0 GOMAXPROCS=2 GOFLAGS="-p=1 -mod=vendor"
RUN go test ./internal/filehandler && go build -trimpath -ldflags="-s -w" -o /client ./cmd/client
FROM python:3.13-alpine
WORKDIR /app
COPY --from=build /client ./client
COPY --from=build /src/LICENSE.md ./LICENSE.client
COPY --from=build /src/vendor/github.com/tidwall/jsonc/LICENSE ./LICENSE.jsonc
RUN apk add --no-cache lua5.4 && pip install --no-cache-dir --only-binary=:all: cryptography==51.0.1
COPY ai_transport.py ai_offload.py ai.js ai.css dm-sans-latin.woff2 dm-sans-latin-ext.woff2 dm-sans-LICENSE.txt ./
COPY server.py activity.py route.py encoder_check.py index.html app.js controls.js pairing.js monitor.py computers.py style.css webui.py studio.py bridge.py lua_runner.py sandbox.lua ./
COPY agent/*.py agent/*.cjs /app/agent/
COPY capacity.py queue_limit.py ./
COPY companion.css companion.js overview.js shell.js shell.css ./
COPY devices.js devices.css automations.js automations.css rules.css rules.js ./
COPY help.js help.css ./
COPY test_group_route.py test_waiting_route.py test_remote_diagnostics.py test_ai_offload.py ./
RUN python -B -m unittest test_group_route test_waiting_route test_remote_diagnostics test_ai_offload
RUN python -m unittest discover -s /app/agent -p 'test_*.py' && echo 'return {}, {}, "return 42"' | python -I /app/lua_runner.py | grep -qx 42
CMD ["python", "-u", "server.py"]
