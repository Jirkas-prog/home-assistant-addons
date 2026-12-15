"""Synchronize the visible Immich video queue setting via its administrator API."""
import http.client
import json
import threading
import time
import studio

LOCK = threading.RLock()
WAKE = threading.Event()
states = {}


def request(slug, connection, method="GET", body=None):
    # Only talk to the selected installed app on the private Supervisor network.
    host = slug.replace("_", "-")
    client = http.client.HTTPConnection(host, connection["port"], timeout=5)
    try:
        client.request(method, "/api/admin/config", body=None if body is None else json.dumps(body),
                       headers={"x-api-key": connection["key"], "Content-Type": "application/json"})
        reply = client.getresponse()
        if reply.status != 200:
            raise ValueError(f"HTTP {reply.status}")
        return json.loads(reply.read(2_000_000))
    finally:
        client.close()


def read_limit(config):
    return config["job"]["videoConversion"]["concurrency"]


def update(slug, connection, config, desired):
    if read_limit(config) != desired:
        # This API accepts the complete document. Fetch it fresh for each write.
        config["job"]["videoConversion"]["concurrency"] = desired
        request(slug, connection, "PUT", config)
        if read_limit(request(slug, connection)) != desired:
            raise ValueError("Verification failed")


def connect(slug, port, key):
    studio.number(port, 1, 65535)
    if not isinstance(key,str) or not 12 <= len(key) <= 512 or not key.isascii() or not key.isprintable():
        raise ValueError("invalid")
    connection = {"port":port, "key":key}
    with LOCK:
        try:
            current = read_limit(request(slug, connection))
        except (ValueError, KeyError, OSError, http.client.HTTPException) as err:
            raise ValueError("queueConnectFailed") from err
        saved = studio.read("queue-connections", {})
        connection["original"] = saved.get(slug, {}).get("original", current)
        saved[slug] = connection
        studio.write("queue-connections", saved)
        states[slug] = {"status":"pending"}
        WAKE.set()


def disconnect(slug):
    with LOCK:
        saved = studio.read("queue-connections", {})
        connection = saved.get(slug)
        if not connection:
            return
        try:
            cfg = request(slug, connection)
            if read_limit(cfg) == connection.get("last"):
                update(slug, connection, cfg, connection["original"])
        except (ValueError, KeyError, OSError, http.client.HTTPException) as err:
            raise ValueError("queueRestoreFailed") from err
        del saved[slug]
        studio.write("queue-connections", saved)
        states.pop(slug, None)


def sync(core):
    import computers
    with core.LOCK, LOCK:
        book = computers.registry()
        saved = studio.read("queue-connections", {})
        for slug, connection in saved.items():
            if slug not in book["plans"] or slug not in core.targets():
                continue
            desired = computers.total_slots(book["plans"][slug], book["peers"])
            try:
                config = request(slug, connection)
                update(slug, connection, config, desired)
                if connection.get("last") != desired:
                    connection["last"] = desired
                    studio.write("queue-connections", saved)
                states[slug] = {"status":"synced", "actual":desired, "at":int(time.time())}
            except (ValueError, KeyError, TypeError, OSError, http.client.HTTPException) as err:
                states[slug] = {"status":"error","error":str(err) if isinstance(err,ValueError) and str(err).startswith("HTTP ") else "unavailable"}


def run(core):
    while True:
        WAKE.clear()
        sync(core)
        WAKE.wait(45)
