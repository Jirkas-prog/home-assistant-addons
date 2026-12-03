"""Editable rule records and the one-time migration of pre-record snapshots."""
import json
import re
import unicodedata
import uuid

from rules import SLOTS, TeachingError, fold, keys, phrase_forms


EXPORT_FORMAT = "home-assistant.learned-light-records"
MAX_RECORDS = 100


def invalid():
    return TeachingError("Neplatný záznam. Zkontrolujte název, povel a zapínaná nebo vypínaná světla.",
                         "Invalid record. Check the name, voice phrase, and lights to turn on or off.")


def binding_mismatch():
    return TeachingError("Tato sada patří k jiné místnosti nebo k jinému přiřazení světel.",
                         "This set belongs to a different room or light mapping.",409)


def default_name(phrase):
    return phrase[:1].upper()+phrase[1:]


def checked(record,catalog):
    fields={"id","name","room","phrase","on","off"}
    if not isinstance(record,dict) or set(record)!=fields:
        raise invalid()
    if not isinstance(record["id"],str) or not re.fullmatch(r"[a-f0-9]{32}",record["id"]):
        raise invalid()
    name=record["name"]
    if not isinstance(name,str) or not 1<=len(name.strip())<=120 or any(unicodedata.category(c).startswith("C") for c in name):
        raise invalid()
    if not isinstance(record["phrase"],str) or len(record["phrase"])>100:
        raise invalid()
    if not isinstance(record["room"],str) or fold(record["room"])!=fold(catalog["name"]):
        raise binding_mismatch()
    phrase=phrase_forms(record["phrase"],catalog)[0]
    used=set()
    for action in ("on","off"):
        targets=record[action]
        if not isinstance(targets,list) or len(targets)>len(SLOTS):
            raise invalid()
        for role in targets:
            if not isinstance(role,str) or role not in SLOTS or role in used:
                raise invalid()
            used.add(role)
    if not used:
        raise invalid()
    return {**record,"name":name.strip(),"phrase":phrase,"room":catalog["name"]}


def checked_set(items,catalog):
    if not isinstance(items,list) or len(items)>MAX_RECORDS:
        raise invalid()
    ids, phrases = set(), set()
    result=[]
    for raw in items:
        record=checked(raw,catalog)
        forms=keys(record,catalog)
        if record["id"] in ids or forms & phrases:
            raise TeachingError("Dva záznamy mají stejné ID nebo stejný hlasový povel.",
                                "Two records share an ID or a voice phrase.")
        ids.add(record["id"])
        phrases.update(forms)
        result.append(record)
    return result


def replace_active(db,rules):
    db.execute("DELETE FROM learned_records")
    for pos,r in enumerate(rules):
        db.execute("INSERT INTO learned_records(id,position,name,room,phrase) VALUES(?,?,?,?,?)",
                   (r["id"],pos,r["name"],r["room"],r["phrase"]))
        for action in ("on","off"):
            db.executemany("INSERT INTO record_lights(record_id,role,action,position) VALUES(?,?,?,?)",
                           ((r["id"],role,action,n) for n,role in enumerate(r[action])))


def active_records(db):
    records={}
    for rid,name,room,phrase in db.execute("SELECT id,name,room,phrase FROM learned_records ORDER BY position"):
        records[rid]={"id":rid,"name":name,"room":room,"phrase":phrase,"on":[],"off":[]}
    for rid,role,action in db.execute("SELECT record_id,role,action FROM record_lights ORDER BY record_id,action,position"):
        records[rid][action].append(role)
    return list(records.values())


def upgrade_snapshot(snapshot,names):
    # Older rules had no editable name and were identified by their room-scoped phrase.
    def upgrade(rule):
        voice=" ".join(word for word in fold(rule["phrase"]).split() if word not in {"v","ve"})
        identity=json.dumps([fold(rule["room"]),voice],ensure_ascii=False)
        rid=rule.get("id") or uuid.uuid5(uuid.NAMESPACE_URL,"uceni-domacnosti/rule/"+identity).hex
        name=rule.get("name") or names.setdefault(rid,default_name(rule["phrase"]))
        return {**rule,"id":rid,"name":name}
    snapshot["rules"]=[upgrade(rule) for rule in snapshot["rules"]]
    if snapshot.get("rule") is not None:
        snapshot["rule"]=upgrade(snapshot["rule"])
    return snapshot


def migrate(db,catalog):
    version=db.execute("PRAGMA user_version").fetchone()[0]
    if version==1:
        return
    if version!=0:
        raise RuntimeError("Unsupported learning database version")
    db.execute("""CREATE TABLE learned_records(
        id TEXT PRIMARY KEY NOT NULL,position INTEGER NOT NULL UNIQUE,
        name TEXT NOT NULL,room TEXT NOT NULL,phrase TEXT NOT NULL)""")
    db.execute("""CREATE TABLE record_lights(
        record_id TEXT NOT NULL REFERENCES learned_records(id) ON DELETE CASCADE,
        role TEXT NOT NULL CHECK(role IN ('light_1','light_2','light_3','light_4','light_5','light_6')),
        action TEXT NOT NULL CHECK(action IN ('on','off')),position INTEGER NOT NULL,
        PRIMARY KEY(record_id,role), UNIQUE(record_id,action,position))""")
    latest=[]
    names={}
    for rev,data in db.execute("SELECT rev,data FROM versions ORDER BY rev").fetchall():
        snapshot=upgrade_snapshot(json.loads(data),names)
        latest=snapshot["rules"]
        db.execute("UPDATE versions SET data=? WHERE rev=?",(json.dumps(snapshot),rev))
    values={k:json.loads(v) for k,v in db.execute("SELECT k,data FROM singleton WHERE k IN ('draft','pending','bound_entities')")}
    if values.get("draft"):
        draft=upgrade_snapshot(values["draft"],names)
        db.execute("UPDATE singleton SET data=? WHERE k='draft'",(json.dumps(draft),))
        bindings=(values.get("pending") or {}).get("entities") or values.get("bound_entities") or (catalog or {}).get("entities")
        if bindings:
            db.execute("INSERT OR REPLACE INTO singleton VALUES('draft_entities',?)",(json.dumps(bindings),))
    if values.get("pending"):
        pending=values["pending"]
        upgrade_snapshot(pending["version"],names)
        db.execute("UPDATE singleton SET data=? WHERE k='pending'",(json.dumps(pending),))
    replace_active(db,latest)
    db.execute("PRAGMA user_version=1")
