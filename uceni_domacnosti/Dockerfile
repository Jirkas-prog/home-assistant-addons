FROM alpine:3.23
RUN apk add --no-cache python3 py3-websocket-client
WORKDIR /app
COPY core.py rules.py learning.py server.py index.html app.js style.css icon.png ./
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["python3", "/app/server.py"]
