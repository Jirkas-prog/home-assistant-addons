FROM python:3.13-alpine
RUN apk add --no-cache tzdata
WORKDIR /app
COPY telemetry.py model_quotas.py cf_allowance.py server.py workspace.py index.html dashboard.css dashboard.js model-quotas.js language.js icon.png results.html results.js /app/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python", "server.py"]
