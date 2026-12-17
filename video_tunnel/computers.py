"""Named paired computers and the per-installation video routing plan."""
import json
import os
import secrets
import socket
import subprocess
import studio
import monitor
import queue_limit
from capacity import MAX_SLOTS


def solo_group(plan):
    """Keep the former last-place Pi as the sole overflow device on upgrade."""
    default = ["@local"] if plan["order"] and not plan.get("localPosition") else []
    return plan.get("solo", default)


def assigned(plan):
    return [key for key in plan["order"] if key not in plan.get("disabled", ())]


def total_slots(plan, peers):
    remote = sum(peers[key].get("limit", 1) for key in assigned(plan)) if plan["enabled"] else 0
    return plan.get("localLimit", 1) + remote


def _members(values, allowed):
    if (not isinstance(values, list) or len(values) > len(allowed)
            or any(not isinstance(key, str) or key not in allowed for key in values)
            or len(values) != len(set(values))):
        raise ValueError("routingInvalid")
    return values


def routing_plan(req, current, peers):
    order = _members(req.get("order"), peers)
    enabled = studio.boolean(req.get("enabled"))
    if len(order) > 32 or (enabled and not order):
        raise ValueError("routingInvalid")
    local_limit = studio.number(req.get("localLimit", current.get("localLimit", 1)),
                                0 if enabled else 1, MAX_SLOTS)
    previous_limit = current.get("localLimit") or current.get("savedLocalLimit", 1)
    saved_limit = studio.number(req.get("savedLocalLimit", previous_limit), 1, MAX_SLOTS)
    previous = current.get("localPosition", 0)
    position = studio.number(req.get("localPosition", previous if previous <= len(order) else 0),
                             0, len(order))
    plan = dict(order=order, enabled=enabled, localLimit=local_limit,
                savedLocalLimit=local_limit or saved_limit, localPosition=position)

    # The original local-only control was a master switch. Its clients do not
    # send per-device switches, so retain assignments and explicit exclusions.
    if "disabled" in req:
        disabled = _members(req["disabled"], order)
        if enabled != (len(disabled) < len(order)):
            raise ValueError("routingInvalid")
    else:
        disabled = [key for key in order if key in current.get("disabled", ())]
        if enabled and len(disabled) == len(order):
            raise ValueError("routingInvalid")
    plan["disabled"] = [key for key in order if key in disabled]
    plan["policy"] = req.get("policy", current.get("policy", "overflow"))
    if plan["policy"] not in ("overflow", "outage"):
        raise ValueError("routingInvalid")
    full_order = order.copy()
    full_order.insert(position - 1 if position else len(order), "@local")
    if "solo" in req or "solo" in current:
        solo = _members(req["solo"], full_order) if "solo" in req else current["solo"]
        plan["solo"] = [key for key in full_order if key in solo]

    limits = req.get("limits", {})
    if not isinstance(limits, dict) or any(key not in order for key in limits):
        raise ValueError("routingInvalid")
    return plan, {key: studio.number(value, 1, MAX_SLOTS) for key, value in limits.items()}


def install_lock(core, folder):
    # Hard links expose the same kernel locks in each add-on's private /config.
    anchor = core.APPS / ".immich-expander-capacity.lock"
    fd = os.open(anchor, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    os.close(fd)
    target = folder / "capacity.lock"
    try:
        os.link(anchor, target)
    except FileExistsError:
        if not target.samefile(anchor):
            raise ValueError("Unexpected encoder reservation file")

def registry():
    return studio.read("computers",{"peers":{},"plans":{}})

def label(value):
    if not isinstance(value,str) or not 1<=len(value.strip())<=64 or not value.isprintable():
        raise ValueError("peerName")
    return value.strip()

def video_policy():
    policy = studio.config()["guards"]["video"]
    return dict(enabled=policy.get("enabled") is True, minutes=policy.get("minutes",15),
                retryStalled=policy.get("retryStalled") is True)


def apply(core,slug,book):
    plan=book["plans"][slug]
    folder=core.managed(slug,True)
    keys = assigned(plan)
    peers=[dict(id=k,**book["peers"][k]) for k in keys]
    # Position is one-based in peer.json, with zero meaning last. It must
    # account for every omitted PC before the Pi, including in the lower list.
    position = plan.get("localPosition", 0)
    if position:
        before = sum(key in keys for key in plan["order"][:position-1])
        position = before+1 if before < len(keys) else 0
    active = set(keys) if plan["enabled"] else set()
    if plan.get("localLimit", 1):
        active.add("@local")
    # The first address also remains readable by the previous single-peer router.
    install_lock(core,folder)
    config=dict(version=3,enabled=plan["enabled"],peers=peers,localLimit=plan.get("localLimit",1),
                localPosition=position, policy=plan.get("policy", "overflow"), videoGuard=video_policy(),
                solo=[key for key in solo_group(plan) if key in active])
    if peers:
        config.update(address=peers[0]["address"],secret=peers[0]["secret"])
    if not (folder/"client").is_file():
        core.atomic(folder/"client",(core.BUNDLE/"client").read_bytes(),0o700)
    for name in ("monitor.py", "activity.py", "capacity.py", "route.py"):
        content=(core.BUNDLE/name).read_bytes()
        if not (folder/name).exists() or (folder/name).read_bytes()!=content:
            core.atomic(folder/name,content,0o700)
    payload=json.dumps(config).encode()
    if not (folder/"peer.json").exists() or (folder/"peer.json").read_bytes()!=payload:
        core.atomic(folder/"peer.json",payload,0o600)

def initialize(core):
    with core.LOCK:
        book=registry()
        for slug in core.targets():
            folder=core.managed(slug)
            if slug not in book["plans"] and folder and (folder/"peer.json").exists():
                old=json.loads((folder/"peer.json").read_text())
                order=[]
                if old.get("secret"):
                    peer_id=next((k for k,p in book["peers"].items() if p["address"]==old["address"] and p["secret"]==old["secret"]),None)
                    if peer_id is None:
                        peer_id=secrets.token_hex(8)
                        book["peers"][peer_id]=dict(name="Notebook",address=old["address"],secret=old["secret"])
                    order=[peer_id]
                book["plans"][slug]=dict(order=order,enabled=bool(order and old.get("enabled")),localPosition=0)
                studio.write("computers",book)
            if slug in book["plans"]:
                apply(core,slug,book)

def public(book):
    return {k:{"name":p["name"],"address":p["address"],"codec":p.get("codec","nvenc"),"drain":p.get("drain",False),"limit":p.get("limit",1)} for k,p in book["peers"].items()}

def admission(peer, reading):
    """The basic signed status carries occupancy, but no detailed PC pause reason."""
    if peer.get("drain"):
        return {"message":"reachableDrained"}
    jobs = reading.get("jobs", 0)
    limit = peer.get("limit", 1)
    if jobs >= limit:
        return {"message":"reachableFull", "jobs":jobs, "limit":limit}
    return {"message":"reachable" if reading.get("ready") else "reachablePaused"}


def legacy_probe(core,peer):
    # Older companions still support the authenticated FFmpeg version check.
    host,port=peer["address"].rsplit(":",1)
    try:
        with socket.create_connection((host,int(port)),timeout=monitor.budgets(host)[0]):
            pass
        result=subprocess.run([core.BUNDLE/"client","-version"],env={
            "PATH":"/usr/bin:/bin","HOME":"/nonexistent","FFMPEG_OVER_IP_CLIENT_ADDRESS":peer["address"],
            "FFMPEG_OVER_IP_CLIENT_AUTH_SECRET":peer["secret"]},capture_output=True,timeout=6)
    except (OSError,subprocess.TimeoutExpired):
        return "offline"
    return "reachable" if result.returncode==0 and b"ffmpeg version" in (result.stdout+result.stderr).lower() else "probeFail"

def change(core,req):
    if req["action"] in ("samplePeer", "probePeer"):
        from encoder_check import verify
        with core.LOCK:
            peer = dict(registry()["peers"][req["id"]])
        reading = monitor.poll(peer)
        if req["action"] == "probePeer" and reading["state"] == "unsupported":
            return {"message":legacy_probe(core,peer)}
        if reading["state"] != "connected":
            return {"message":"offline" if reading["state"]=="offline" else "probeFail"}
        status = admission(peer, reading)
        if req["action"] == "probePeer" or status["message"] != "reachable":
            return status
        try:
            return {"message":verify(core.BUNDLE/"client",peer)}
        except (OSError,subprocess.TimeoutExpired):
            return {"message":"sampleEncodeFailed"}
    with core.LOCK:
        book=registry()
        op=req["action"]
        peers=book["peers"]
        key=req.get("id")
        dirty=[]
        if op=="pair":
            name=label(req.get("name"))
            code=req.get("code")
            if not isinstance(code,str) or len(code)>512:
                raise ValueError("pairCode")
            try:
                incoming=core.pairing(code.strip())
            except ValueError:
                raise ValueError("pairCode") from None
            if key and key not in peers: raise ValueError("invalid")
            if any(k!=key and p["address"]==incoming["address"] for k,p in peers.items()):
                raise ValueError("peerDuplicate")
            if not key and len(peers)>=32: raise ValueError("invalid")
            key=key or secrets.token_hex(8)
            peers[key]=dict(name=name,address=incoming["address"],secret=incoming["secret"],
                            codec=incoming["codec"],drain=peers.get(key,{}).get("drain",False),
                            limit=studio.number(req.get("limit",peers.get(key,{}).get("limit",1)),1,MAX_SLOTS))
            dirty=[s for s,p in book["plans"].items() if key in p["order"]]
        elif op=="setDrain":
            if key not in peers: raise ValueError("invalid")
            peers[key]["drain"]=studio.boolean(req.get("drain"))
            dirty=[s for s,p in book["plans"].items() if key in p["order"]]
        elif op in ("renamePeer","forgetPeer"):
            if key not in peers: raise ValueError("invalid")
            dirty=[s for s,p in book["plans"].items() if key in p["order"]]
            if op=="renamePeer":
                peers[key]["name"]=label(req.get("name"))
                peers[key]["limit"]=studio.number(req.get("limit",peers[key].get("limit",1)),1,MAX_SLOTS)
            elif dirty:
                raise ValueError("peerInUse")
            else:
                del peers[key]
        elif op=="routing":
            slug=req.get("slug")
            if slug not in core.targets():
                raise ValueError("routingInvalid")
            plan, limits = routing_plan(req, book["plans"].get(slug, {}), peers)
            book["plans"][slug] = plan
            changed = {key for key, value in limits.items() if value != peers[key].get("limit", 1)}
            for key in changed:
                peers[key]["limit"] = limits[key]
            # Physical computer limits are shared. Publish a new config to
            # every affected installation, even when only one plan was edited.
            dirty = [s for s,p in book["plans"].items() if s == slug or changed.intersection(p["order"])]
        elif op=="remove":
            slug=req["slug"]
            if req.get("restored")!="yes" or book["plans"].get(slug,{}).get("enabled"):
                raise ValueError("invalid")
            queue_limit.disconnect(slug)
            core.action(req)
            book["plans"].pop(slug,None)
        else:
            raise ValueError("invalid")
        # Save the desired plan first; startup re-applies it after any interrupted write.
        studio.write("computers",book)
        for slug in dirty:
            if slug in core.targets(): apply(core,slug,book)
        queue_limit.WAKE.set()
        warnings=[{"slug":slug,"desired":total_slots(book["plans"][slug],peers),
                   "actual":queue_limit.states.get(slug,{}).get("actual")}
                  for slug in dirty if not queue_limit.writable(slug)]
        return {"message":"removeDone" if op=="remove" else "saved","warnings":warnings}
