FROM alpine:3.24 AS checker
RUN apk add --no-cache build-base linux-headers automake autoconf libtool pkgconf libgcrypt-dev patch
WORKDIR /build
RUN wget -q -O /source.tar.gz https://deb.debian.org/debian/pool/main/n/ntfsprogs-plus/ntfsprogs-plus_1.0.0.orig.tar.gz && \
    echo "3e3d9d2f3620cdebb128fb8dbc116f2c2a035f18000e3f01af204694ef8c7778  /source.tar.gz" | sha256sum -c - && \
    tar xzf /source.tar.gz --strip-components=1 && sh autogen.sh && \
    ./configure --disable-shared --enable-static --without-uuid --disable-crypto && \
    make -C libntfs -j2
COPY checker/ /changes/
RUN sed -i 's/\r$//' /changes/ntfsck.patch && patch --fuzz=0 -p1 < /changes/ntfsck.patch && cp /changes/*.h src/ && \
    make -C libntfs -j2 && make -C src -j2 ntfsck && strip src/ntfsck && \
    cc -O2 -Wall -Wextra -I. -Iinclude -o ntfs-repair-link /changes/repair.c libntfs/.libs/libntfs.a

FROM alpine:3.24
RUN apk add --no-cache python3 py3-flask py3-waitress ntfs-3g-progs blkid
COPY --from=checker /build/src/ntfsck /usr/local/bin/ntfs-deep-check
COPY --from=checker /build/ntfs-repair-link /usr/local/bin/ntfs-repair-link
COPY --from=checker /source.tar.gz /build/COPYING /build/COPYING.LIB /usr/share/ntfsck/
COPY checker/ /usr/share/ntfsck/changes/
COPY Dockerfile /usr/share/ntfsck/
WORKDIR /opt/ntfs
COPY disks.py server.py startup.py deep.py mirror.py ./
COPY web ./web
COPY icon.png ./web/icon.png
ENV PYTHONUNBUFFERED=1
CMD ["python3", "server.py"]
