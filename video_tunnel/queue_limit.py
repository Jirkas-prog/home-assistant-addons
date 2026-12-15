"""Synchronize the visible Immich video queue setting via its administrator API."""
import http.client
import json
import threading
import time
import uuid
import studio

LOCK = threading.RLock()
WAKE = threading.Event()
states = {}
PERMISSIONS = {"adminConfig.read","adminConfig.update"}


def api(slug, port, headers, method, path, body=None):
    # Only talk to the selected installed app on the private Supervisor network.
    host = slug.replace("_", "-")
    client = http.client.HTTPConnection(host, port, timeout=5)
    try:
        client.request(method, "/api/"+path, body=None if body is None else json.dumps(body),
                       headers={**headers, "Content-Type": "application/json"})
        reply = client.getresponse()
        if not 200 <= reply.status < 300:
            raise ValueError(f"HTTP {reply.status}")
        data=reply.read(2_000_000)
        return json.loads(data) if data else None
    finally:
        client.close()


def request(slug, connection, method="GET", body=None, path="admin/config"):
    return api(slug,connection["port"],{"x-api-key":connection["key"]},method,path,body)


def writable(slug):
    return studio.read("queue-writes",{}).get(slug,True)


def allow(slug, enabled):
    with LOCK:
        prefs=studio.read("queue-writes",{})
        prefs[slug]=studio.boolean(enabled)
        studio.write("queue-writes",prefs)
        WAKE.set()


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
            identity=request(slug,connection,path="api-keys/me")
            if set(identity["permissions"]) != PERMISSIONS:
                raise ValueError("queuePermissions")
            connection["id"]=str(uuid.UUID(identity["id"]))
            current = read_limit(request(slug, connection))
        except (ValueError, KeyError, OSError, http.client.HTTPException) as err:
            if str(err)=="queuePermissions": raise
            raise ValueError("queueConnectFailed") from err
        saved = studio.read("queue-connections", {})
        connection["original"] = saved.get(slug, {}).get("original", current)
        if "last" in saved.get(slug,{}):
            connection["last"]=saved[slug]["last"]
        saved[slug] = connection
        studio.write("queue-connections", saved)
        states[slug] = {"status":"pending"}
        WAKE.set()


def generate(slug, port, email, password):
    """Use a temporary Immich session. Persist only the verified two-permission key."""
    studio.number(port,1,65535)
    if not isinstance(email,str) or not isinstance(password,str) or not email or not password:
        raise ValueError("invalid")
    try:
        login=api(slug,port,{},"POST","auth/login",{"email":email,"password":password})
        headers={"Authorization":"Bearer "+login["accessToken"]}
    except (ValueError,KeyError,OSError,http.client.HTTPException) as err:
        raise ValueError("queueLoginFailed") from err
    try:
        with LOCK:
            old=studio.read("queue-connections",{}).get(slug,{})
            issued=api(slug,port,headers,"POST","api-keys",{
                "name":"Immich Expander · "+time.strftime("%Y-%m-%d %H:%M UTC",time.gmtime()),
                "permissions":sorted(PERMISSIONS)})
            new_id=str(uuid.UUID(issued["id"]))
            try:
                connect(slug,port,issued["secret"])
            except Exception:
                api(slug,port,headers,"DELETE","api-keys/"+new_id)
                raise
            if old.get("id") and old["id"]!=new_id:
                try:
                    api(slug,port,headers,"DELETE","api-keys/"+str(uuid.UUID(old["id"])))
                except (ValueError,OSError,http.client.HTTPException):
                    return "queueOldKey"
        return "queueKeyReady"
    except (ValueError,KeyError,OSError,http.client.HTTPException) as err:
        raise ValueError("queueConnectFailed") from err
    finally:
        try:
            api(slug,port,headers,"POST","auth/logout")
        except (ValueError,OSError,http.client.HTTPException):
            pass


def disconnect(slug):
    with LOCK:
        saved = studio.read("queue-connections", {})
        connection = saved.get(slug)
        if not connection:
            return
        try:
            if writable(slug):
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
                actual = read_limit(config)
                enabled = writable(slug)
                if enabled:
                    update(slug, connection, config, desired)
                    actual = desired
                if enabled and connection.get("last") != desired:
                    connection["last"] = desired
                    studio.write("queue-connections", saved)
                states[slug] = {"status":"synced" if enabled else "readonly", "actual":actual, "at":int(time.time())}
            except (ValueError, KeyError, TypeError, OSError, http.client.HTTPException) as err:
                states[slug] = {"status":"error","error":str(err) if isinstance(err,ValueError) and str(err).startswith("HTTP ") else "unavailable"}


def run(core):
    while True:
        WAKE.clear()
        sync(core)
        WAKE.wait(45)
