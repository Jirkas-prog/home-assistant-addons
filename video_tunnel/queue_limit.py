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
MAX_RESPONSE_BYTES = 2_000_000
API_ERRORS = (ValueError, KeyError, TypeError, OSError, http.client.HTTPException, RecursionError)


def key_id(value):
    if not isinstance(value, str):
        raise ValueError("invalid")
    return str(uuid.UUID(value))


def api(slug, port, headers, method, path, body=None):
    # Only talk to the selected installed app on the private Supervisor network.
    host = slug.replace("_", "-")
    client = http.client.HTTPConnection(host, port, timeout=5)
    try:
        client.request(method, "/api/"+path, body=None if body is None else json.dumps(body,allow_nan=False),
                       headers={**headers, "Content-Type": "application/json"})
        reply = client.getresponse()
        if not 200 <= reply.status < 300:
            raise ValueError(f"HTTP {reply.status}")
        data=reply.read(MAX_RESPONSE_BYTES+1)
        if len(data)>MAX_RESPONSE_BYTES:
            raise ValueError("Immich response too large")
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
    value = config["job"]["videoConversion"]["concurrency"]
    if type(value) is not int or value < 1:
        raise ValueError("invalid")
    return value


def update(slug, connection, config, desired):
    if read_limit(config) != desired:
        # This API accepts the complete document. Fetch it fresh for each write.
        config["job"]["videoConversion"]["concurrency"] = desired
        request(slug, connection, "PUT", config)
        if read_limit(request(slug, connection)) != desired:
            raise ValueError("Verification failed")


def connect(slug, port, key, *, expected_id=None):
    studio.number(port, 1, 65535)
    if not isinstance(key,str) or not 12 <= len(key) <= 512 or not key.isascii() or not key.isprintable():
        raise ValueError("invalid")
    connection = {"port":port, "key":key}
    with LOCK:
        try:
            identity=request(slug,connection,path="api-keys/me")
            permissions=identity["permissions"]
            if not isinstance(permissions,list) or set(permissions) != PERMISSIONS:
                raise ValueError("queuePermissions")
            connection["id"]=key_id(identity["id"])
            if expected_id is not None and connection["id"] != expected_id:
                raise ValueError("invalid")
            current = read_limit(request(slug, connection))
        except API_ERRORS as err:
            if str(err)=="queuePermissions": raise
            raise ValueError("queueConnectFailed") from None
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
    if not isinstance(email,str) or not isinstance(password,str) or not email.strip() or not password:
        raise ValueError("invalid")
    try:
        token=api(slug,port,{},"POST","auth/login",{"email":email.strip(),"password":password})["accessToken"]
        if not isinstance(token,str) or not token or not token.isascii() or not token.isprintable():
            raise ValueError("invalid")
        headers={"Authorization":"Bearer "+token}
    except API_ERRORS:
        raise ValueError("queueLoginFailed") from None
    try:
        with LOCK:
            old=studio.read("queue-connections",{}).get(slug,{})
            issued=api(slug,port,headers,"POST","api-keys",{
                "name":"Immich Expander · "+time.strftime("%Y-%m-%d %H:%M UTC",time.gmtime()),
                "permissions":sorted(PERMISSIONS)})
            new_id=key_id(issued["id"])
            if old.get("id")==new_id:
                raise ValueError("queueConnectFailed")
            try:
                connect(slug,port,issued["secret"],expected_id=new_id)
            except Exception:
                api(slug,port,headers,"DELETE","api-keys/"+new_id)
                raise
            if old.get("id") and old["id"]!=new_id:
                try:
                    api(slug,port,headers,"DELETE","api-keys/"+key_id(old["id"]))
                except API_ERRORS:
                    return "queueOldKey"
        return "queueKeyReady"
    except API_ERRORS:
        raise ValueError("queueConnectFailed") from None
    finally:
        try:
            api(slug,port,headers,"POST","auth/logout")
        except API_ERRORS:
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
        except API_ERRORS:
            raise ValueError("queueRestoreFailed") from None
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
            except API_ERRORS as err:
                message = str(err) if isinstance(err,ValueError) else ""
                is_status = len(message)==8 and message.startswith("HTTP ") and message[5:].isdecimal()
                states[slug] = {"status":"error","error":message if is_status else "unavailable"}


def run(core):
    while True:
        WAKE.clear()
        sync(core)
        WAKE.wait(45)
