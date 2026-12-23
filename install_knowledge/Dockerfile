FROM ghcr.io/home-assistant/base:3.24
RUN apk add --no-cache python3 py3-aiohttp py3-pynacl openssl tzdata
COPY authoring.py personal_feed.py editor.js identity.py login.py studio.py password.js THIRD_PARTY.md server.py analytics_db.py accounts.py metadata.py ranking.py memory_model.py panel.py insights.py panel.html panel.css panel.js client.js reader.py icon.png dock.jpg default-feed.json /opt/install_knowledge/
COPY reader/ /opt/install_knowledge/reader/
CMD ["python3", "-u", "-B", "/opt/install_knowledge/server.py"]
