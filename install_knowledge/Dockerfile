FROM ghcr.io/home-assistant/base:3.24
RUN apk add --no-cache python3 py3-aiohttp openssl
COPY server.py analytics_db.py accounts.py metadata.py ranking.py memory_model.py panel.py insights.py panel.html panel.css panel.js icon.png dock.jpg default-feed.json /opt/install_knowledge/
CMD ["python3", "-u", "-B", "/opt/install_knowledge/server.py"]
