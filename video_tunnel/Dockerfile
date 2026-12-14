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
COPY server.py route.py index.html ./
CMD ["python", "-u", "server.py"]
