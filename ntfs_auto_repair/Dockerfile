FROM alpine:3.24
RUN apk add --no-cache python3 py3-flask py3-waitress ntfs-3g-progs blkid
WORKDIR /opt/ntfs
COPY disks.py server.py startup.py ./
COPY web ./web
COPY icon.png ./web/icon.png
ENV PYTHONUNBUFFERED=1
CMD ["python3", "server.py"]
