"""Proposal workflow. Only an explicit confirmation reaches Home Assistant."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
import re
import sqlite3
import threading
import uuid

from core import catalog_from
import records
from rules import BLOCK, SLOTS, TeachingError, compile_automation, fold, keys, merge, parse


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def conflict():
    return TeachingError("Pravidla nebo návrh se mezitím změnily. Obnovte přehled.",
                         "The rules or proposal changed. Refresh and review the current state.",409)


class Learning:
    def __init__(self, path, options, core, paraphrase=None):
        self.path, self.catalog, self.core, self.paraphrase = path, catalog_from(options), core, paraphrase
        self.lock = threading.RLock()
        with closing(self.connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS versions(rev INTEGER PRIMARY KEY,data TEXT NOT NULL,document TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS singleton(k TEXT PRIMARY KEY,data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY,text TEXT,reply TEXT,created_at TEXT);
                """)
        with self.transaction(write=True) as db:
            records.migrate(db,self.catalog)

    def connect(self):
        db=sqlite3.connect(self.path,timeout=30)
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @contextmanager
    def transaction(self,write=False):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def require_catalog(self):
        if not self.catalog:
            raise TeachingError("V nastavení doplňku nejprve vyberte místnost a šest schválených světel.",
                                "Configure the room and six approved lights in the app settings first.",503)

    @staticmethod
    def one(db,key):
        row=db.execute("SELECT data FROM singleton WHERE k=?",(key,)).fetchone()
        return json.loads(row[0]) if row else None

    @staticmethod
    def put(db,key,value):
        db.execute("INSERT OR REPLACE INTO singleton VALUES (?,?)",(key,json.dumps(value)))

    def snapshot(self,db):
        history=[json.loads(row[0]) for row in db.execute("SELECT data FROM versions ORDER BY rev DESC")]
        active=history[0] if history else None
        cat=self.catalog
        example_phrase="večerní čtení v "+cat["forms"][-1].lower() if cat else ""
        chat=db.execute("SELECT text,reply,created_at FROM (SELECT * FROM messages ORDER BY id DESC LIMIT 100) ORDER BY id")
        return {"configured":bool(cat),"room":cat["name"] if cat else "",
                "example_phrase":example_phrase,"example":f"Když řeknu {example_phrase}, rozsviť {cat['names'][SLOTS[0]]}." if cat else "",
                "revision":active["revision"] if active else 0,"active":active,"history":history,
                "proposal":self.one(db,"draft"),"pending":bool(self.one(db,"pending")),
                "records":records.active_records(db),
                "lights":[{"id":s,"name":cat["names"][s],"entity_id":cat["entities"][s],
                           "aliases":cat.get("display_aliases",{}).get(s,[])} for s in SLOTS] if cat else [],
                "messages":[dict(zip(("text","reply","created_at"),row)) for row in chat]}

    def state(self):
        with self.lock,self.transaction() as db:
            return self.snapshot(db)

    def current(self,db,body,require_proposal=False):
        state=self.snapshot(db)
        if type(body.get("base_revision")) is not int or body["base_revision"]!=state["revision"]:
            raise conflict()
        if state["pending"]:
            raise TeachingError("Čeká se na dokončení publikace do Assistu.","Publication to Assist is still pending.",503)
        if require_proposal and "proposal_id" not in body:
            raise conflict()
        if "proposal_id" in body and body["proposal_id"]!=(state["proposal"] or {}).get("id"):
            raise conflict()
        return state

    def draft(self,db,state,rules,rule,summary,restored=None,focus_id=None):
        item={"id":uuid.uuid4().hex,"base_revision":state["revision"],"created_at":stamp(),
              "rules":rules,"rule":rule,"summary":summary,"restored_from":restored,"focus_id":focus_id}
        self.put(db,"draft",item)
        self.put(db,"draft_entities",self.catalog["entities"] if self.catalog else {})
        return item

    def check_bindings(self,db,include_draft=True):
        self.require_catalog()
        for key in ("bound_entities","draft_entities") if include_draft else ("bound_entities",):
            bound=self.one(db,key)
            if bound is not None and bound!=self.catalog["entities"]:
                raise records.binding_mismatch()

    def chat(self,body,en):
        self.require_catalog()
        text=body.get("text")
        if not isinstance(text,str) or not text.strip() or len(text)>1200:
            raise TeachingError("Zadejte nejvýše 1 200 znaků.","Enter a message of up to 1,200 characters.")
        with self.lock,self.transaction(write=True) as db:
            state=self.current(db,body)
            self.check_bindings(db)
            source=state["proposal"] or state["active"] or {}
            previous=state["proposal"]["rules"] if state["proposal"] else state["records"]
            focused=[r for r in previous if r["id"]==source.get("focus_id")]
            try:
                try:
                    changes=parse(text,self.catalog,focused or previous)
                except TeachingError:
                    # Keep compound corrections atomic: a paraphraser could omit a clause.
                    compound=re.search(r"[.;!?\n]|\b(?:a|nebo|ale|krome)\b",fold(text.strip(" .!?")))
                    if not self.paraphrase or BLOCK.search(fold(text)) or compound:
                        raise
                    revised=self.paraphrase(text,self.catalog,source.get("rules",[]))
                    changes=parse(revised,self.catalog)
                    for rule in changes:
                        if fold(rule["phrase"]) not in fold(text) and not any(keys(rule,self.catalog)&keys(old,self.catalog) for old in source.get("rules",[])):
                            raise TeachingError("Uveďte přesnou hlasovou větu.","Specify the exact voice phrase.")
                for change in changes:
                    voice=keys(change,self.catalog)
                    old=next((r for r in previous if voice & keys(r,self.catalog)),None)
                    change["id"]=old["id"] if old else uuid.uuid4().hex
                    change["name"]=old["name"] if old else records.default_name(change["phrase"])
                rules=records.checked_set(merge(previous,changes,self.catalog),self.catalog)
                summary=" · ".join("„"+r["phrase"]+"“" for r in changes)
                proposal=self.draft(db,state,rules,changes[0],summary,focus_id=changes[0]["id"] if len(changes)==1 else None)
                reply=("Review each phrase and its lights, then confirm to publish." if en else
                       "Zkontrolujte každou větu a její světla. Do Assistu se zapíše až po potvrzení.")
            except TeachingError as exc:
                reply=exc.en if en else exc.cs
                proposal=None
                # An incomplete correction must not leave the previous proposal confirmable.
                db.execute("DELETE FROM singleton WHERE k IN ('draft','draft_entities')")
            db.execute("INSERT INTO messages(text,reply,created_at) VALUES (?,?,?)",(text,reply,stamp()))
            return {"reply":reply,"proposal":proposal}

    def edit_record(self,body,en):
        self.require_catalog()
        with self.lock,self.transaction(write=True) as db:
            state=self.current(db,body,require_proposal=True)
            self.check_bindings(db)
            source=state["proposal"]
            rules=list(source["rules"] if source else state["records"])
            operation,raw=body.get("operation"),body.get("record")
            if operation not in ("create","update","delete") or not isinstance(raw,dict):
                raise records.invalid()
            if operation=="create":
                if "id" in raw:
                    raise records.invalid()
                record=records.checked({"room":self.catalog["name"],**raw,"id":uuid.uuid4().hex},self.catalog)
                rules.append(record)
                label="Create record" if en else "Vytvořit záznam"
            else:
                i=next((i for i,r in enumerate(rules) if r["id"]==raw.get("id")),None)
                if i is None:
                    raise conflict()
                if operation=="delete":
                    if set(raw)!={"id"}:
                        raise records.invalid()
                    record=rules.pop(i)
                    label="Remove record" if en else "Odebrat záznam"
                else:
                    record=records.checked({"room":self.catalog["name"],**raw},self.catalog)
                    rules[i]=record
                    label="Edit record" if en else "Upravit záznam"
            rules=records.checked_set(rules,self.catalog)
            selected=record if operation!="delete" else None
            draft=self.draft(db,state,rules,selected,label+" · "+record["name"],focus_id=selected["id"] if selected else None)
            return {"reply":"Review the changes and confirm to publish." if en else "Zkontrolujte změny a potvrďte jejich zveřejnění.",
                    "proposal":draft}

    def export(self):
        self.require_catalog()
        with self.lock,self.transaction() as db:
            self.check_bindings(db,include_draft=False)
            active=records.checked_set(records.active_records(db),self.catalog)
            return {"format":records.EXPORT_FORMAT,"version":1,"room":self.catalog["name"],
                    "bindings":self.catalog["entities"],"records":active}

    def import_document(self,body,en):
        self.require_catalog()
        with self.lock,self.transaction(write=True) as db:
            state=self.current(db,body,require_proposal=True)
            self.check_bindings(db)
            doc=body.get("document")
            if (not isinstance(doc,dict) or set(doc)!={"format","version","room","bindings","records"}
                    or doc["format"]!=records.EXPORT_FORMAT or type(doc["version"]) is not int or doc["version"]!=1):
                raise TeachingError("Neznámý formát exportu.","Unknown export format.")
            if (not isinstance(doc["room"],str) or fold(doc["room"])!=fold(self.catalog["name"])
                    or doc["bindings"]!=self.catalog["entities"]):
                raise records.binding_mismatch()
            rules=records.checked_set(doc["records"],self.catalog)
            label=("Import records" if en else "Importovat záznamy")+" · "+str(len(rules))
            draft=self.draft(db,state,rules,None,label)
            return {"reply":("Review the entire replacement set and confirm to publish it." if en else
                             "Zkontrolujte celou náhradní sadu a pak ji potvrďte."),"proposal":draft}

    def restore(self,body,en):
        with self.lock,self.transaction(write=True) as db:
            state=self.current(db,body)
            number=body.get("revision")
            if type(number) is not int or not 0<=number<=state["revision"]:
                raise TeachingError("Neznámá verze.","Unknown revision.")
            source=next((v for v in state["history"] if v["revision"]==number),{})
            rules=source.get("rules",[])
            if rules:
                self.check_bindings(db,include_draft=False)
                rules=records.checked_set(rules,self.catalog)
                saved=db.execute("SELECT document FROM versions WHERE rev=?",(number,)).fetchone()
                original=json.loads(saved[0])
                proposed=compile_automation(rules,self.catalog,original["description"])
                if original["actions"]!=proposed["actions"]:
                    raise records.binding_mismatch()
            summary=("Restore version " if en else "Obnovit verzi ")+str(number)
            draft=self.draft(db,state,rules,rules[0] if rules else None,summary,number)
            return {"reply":("Confirm to restore this version as a new revision." if en else "Potvrzením obnovíte tuto sadu jako novou verzi."),"proposal":draft}

    def discard(self,body):
        with self.lock,self.transaction(write=True) as db:
            pending=self.one(db,"pending")
            if pending:
                if (body.get("proposal_id"),body.get("base_revision"))!=(pending["proposal_id"],pending["base_revision"]):
                    raise conflict()
                live=self.core.resource()
                if live is not None:
                    live={k:v for k,v in live.items() if k!="id"}
                if live!=pending["before"]:
                    raise conflict()
                db.execute("DELETE FROM singleton WHERE k='pending'")
            state=self.current(db,body)
            if not state["proposal"] or state["proposal"]["id"]!=body.get("proposal_id"):
                raise conflict()
            db.execute("DELETE FROM singleton WHERE k IN ('draft','draft_entities')")
        return self.state()

    def finish(self):
        with self.lock,self.transaction(write=True) as db:
            pending=self.one(db,"pending")
            if not pending:
                return
            desired=pending["document"]
            if desired is not None:
                self.require_catalog()
                if self.catalog["entities"]!=pending["entities"]:
                    raise TeachingError("Mapování světel se během potvrzení změnilo.","The light mapping changed during confirmation.",409)
            self.core.apply(pending["before"],desired,pending["entities"])
            if desired is not None:
                self.put(db,"bound_entities",pending["entities"])
            version=pending["version"]
            db.execute("INSERT INTO versions VALUES (?,?,?)",(version["revision"],json.dumps(version),json.dumps(desired)))
            records.replace_active(db,version["rules"])
            db.execute("DELETE FROM singleton WHERE k IN ('draft','draft_entities','pending')")

    def confirm(self,body):
        with self.lock:
            with self.transaction(write=True) as db:
                previous=self.one(db,"pending")
                if previous:
                    if previous["proposal_id"]!=body.get("proposal_id") or previous["base_revision"]!=body.get("base_revision"):
                        raise conflict()
                else:
                    done=db.execute("SELECT data FROM versions ORDER BY rev DESC LIMIT 1").fetchone()
                    if done:
                        last=json.loads(done[0])
                        if last.get("confirmation_id")==body.get("proposal_id") and last["revision"]-1==body.get("base_revision"):
                            return self.snapshot(db)
                    state=self.current(db,body)
                    p=state["proposal"]
                    if not p or p["id"]!=body.get("proposal_id"):
                        raise conflict()
                    if p["rules"]:
                        self.check_bindings(db)
                        records.checked_set(p["rules"],self.catalog)
                    revision=state["revision"]+1
                    fields=("rule","rules","summary","restored_from")
                    version={**{k:p[k] for k in fields},"revision":revision,"created_at":stamp(),"confirmation_id":p["id"]}
                    version["focus_id"]=p.get("focus_id")
                    existing=db.execute("SELECT document FROM versions ORDER BY rev DESC LIMIT 1").fetchone()
                    document=compile_automation(p["rules"],self.catalog,f"uceni_domacnosti/r{revision}")
                    pending={"version":version,"document":document,"before":json.loads(existing[0]) if existing else None,
                             "proposal_id":p["id"],"base_revision":state["revision"],"entities":self.catalog["entities"] if self.catalog else {}}
                    self.put(db,"pending",pending)
            self.finish()
            return self.state()

    def preview(self,text,en):
        if not isinstance(text,str) or len(text)>200:
            raise TeachingError("Zadejte krátkou hlasovou větu.","Enter a short voice phrase.")
        state=self.state()
        active=state["records"]
        rule=next((r for r in active if self.catalog and fold(text.strip(" .!?")) in keys(r,self.catalog)),None)
        reply=(("The phrase matches an active rule." if en else "Věta odpovídá aktivnímu pravidlu.") if rule else
               ("No active rule matches this phrase." if en else "Žádné aktivní pravidlo této větě neodpovídá."))
        return {"matched":bool(rule),"on":rule["on"] if rule else [],"off":rule["off"] if rule else [],
                "reply":reply,"revision":state["revision"]}
