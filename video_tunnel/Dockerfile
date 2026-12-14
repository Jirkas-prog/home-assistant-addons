FROM python:3.13-alpine AS download
WORKDIR /app
COPY download.py .
RUN python download.py
FROM python:3.13-alpine
WORKDIR /app
COPY --from=download /app/client ./client
COPY server.py route.py isolation.py index.html ./
CMD ["python", "-u", "server.py"]
