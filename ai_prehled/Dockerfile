FROM python:3.13-alpine
RUN apk add --no-cache tzdata
WORKDIR /app
COPY telemetry.py server.py index.html dashboard.css dashboard.js language.js icon.png /app/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python", "server.py"]
