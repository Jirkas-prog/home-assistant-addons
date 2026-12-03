"""Restricted adapter for a single Home Assistant automation and Assist metadata."""
import json
import re
import time
from contextlib import closing,contextmanager
from urllib import error, request

from rules import BLOCK, SLOTS, TeachingError, fold


AUTOMATION_ID = "uceni_domacnosti_managed_rules"
CORE = "http://supervisor/core/api"
AUTOMATION = CORE+"/config/automation/config/"+AUTOMATION_ID


def catalog_from(options):
    name = options.get("room_name","").strip()
    forms = list(dict.fromkeys([name, *options.get("room_forms",[])]))
    entities, names, aliases, display_aliases = {}, {}, {}, {}
    def safe_name(value):
        return isinstance(value,str) and 1<=len(value)<=65 and re.fullmatch(r"[^\W_]+(?: [^\W_]+)*",value) and not BLOCK.search(fold(value))
    if not all(safe_name(v) for v in forms):
        return None
    for row in options.get("lights",[]):
        role, entity = row.get("role"), row.get("entity_id","")
        words = [row.get("name",""), *row.get("aliases",[])]
        if (role not in SLOTS or role in entities or not re.fullmatch(r"light\.[a-z0-9_]+",entity)
                or BLOCK.search(fold(entity.replace("_"," "))) or entity in entities.values()
                or not all(safe_name(v) for v in words)):
            return None
        entities[role], names[role] = entity, words[0]
        display_aliases[role] = list(dict.fromkeys(word for word in words[1:] if word != words[0]))
        for word in words:
            if aliases.setdefault(fold(word),role)!=role:
                return None
    if set(entities)!=set(SLOTS):
        return None
    return {"name":name,"forms":forms,"room_pattern":"|".join(re.escape(fold(s)) for s in sorted(forms,key=len,reverse=True)),
            "entities":entities,"names":names,"aliases":aliases,"display_aliases":display_aliases}


class Core:
    def __init__(self, token=None):
        self.token = token

    def resource(self, method="GET", data=None):
        req = request.Request(AUTOMATION, method=method, headers={
            "Authorization":"Bearer "+(self.token or ""), "Content-Type":"application/json"},
            data=json.dumps(data).encode() if data is not None else None)
        try:
            with request.urlopen(req, timeout=7) as response:
                body = json.load(response)
                return body
        except error.HTTPError as exc:
            if exc.code==404 and method=="GET":
                return None
            raise TeachingError(f"Home Assistant vrátil HTTP {exc.code} při přístupu k vlastní automatizaci.",
                                f"Home Assistant returned HTTP {exc.code} for the managed automation.",503) from None
        except (OSError,ValueError):
            raise TeachingError("Konfigurace Home Assistantu není dostupná.","Home Assistant configuration is unavailable.",503) from None

    @contextmanager
    def metadata(self):
        import websocket
        try:
            with closing(websocket.create_connection("ws://supervisor/core/websocket", timeout=7, suppress_origin=True)) as ws:
                if json.loads(ws.recv()).get("type")!="auth_required":
                    raise ValueError()
                ws.send(json.dumps({"type":"auth","access_token":self.token}))
                if json.loads(ws.recv()).get("type")!="auth_ok":
                    raise ValueError()
                sequence=0
                def read(command,**fields):
                    nonlocal sequence
                    sequence+=1
                    ws.send(json.dumps({"id":sequence,"type":command,**fields}))
                    packet=json.loads(ws.recv())
                    if packet.get("id")!=sequence or packet.get("success") is not True:
                        raise ValueError()
                    return packet["result"]
                yield read
        except (OSError, websocket.WebSocketException, KeyError, TypeError, ValueError):
            raise TeachingError("Nepodařilo se načíst metadata Assistu.","Could not read Assist metadata.",503) from None

    def validate_exposure(self, entities):
        with self.metadata() as read:
            exposed=read("homeassistant/expose_entity/list")["exposed_entities"]
            if not all(exposed.get(entity,{}).get("conversation") is True for entity in entities.values()):
                raise TeachingError("Některé z nakonfigurovaných světel není výslovně zpřístupněno Assistu.",
                                    "One or more configured lights are not explicitly exposed to Assist.",503)
            for entity in entities.values():
                entry=read("config/entity_registry/get",entity_id=entity) or {}
                if entry.get("entity_id")!=entity or entry.get("platform") not in {"mqtt","zha","switch_as_x","hue"} or entry.get("disabled_by"):
                    raise TeachingError("Konfigurace zahrnuje nepodporované nebo zakázané světlo.",
                                        "A configured light is disabled or uses an unapproved integration.",503)

    def sentences(self):
        with self.metadata() as read:
            return set(read("conversation/sentences/list")["trigger_sentences"])

    def recognized(self,phrases):
        sentences=sorted(phrases)
        if not sentences:
            return True
        with self.metadata() as read:
            for start in range(0,len(sentences),20):
                group=sentences[start:start+20]
                results=read("conversation/agent/homeassistant/debug",sentences=group,language="cs")["results"]
                if len(results)!=len(group) or not all(
                    item and item.get("source")=="trigger" and fold(item.get("sentence_template",""))==fold(phrase)
                    for item,phrase in zip(results,group)
                ):
                    return False
        return True

    def check_registration(self,needed,removed):
        for attempt in range(8):
            registered=self.sentences()
            if needed<=registered and removed.isdisjoint(registered) and self.recognized(needed):
                return
            if attempt<7:
                time.sleep(0.35)
        raise TeachingError("Assist ještě nepotvrdil načtení schválených vět. Uložení bude ověřeno znovu.",
                            "Assist has not confirmed the registered phrases yet. Publication will be checked again.",503)

    def apply(self, before, after, entities):
        if after is not None:
            self.validate_exposure(entities)
        live = self.resource()
        def contents(document):
            if document is None:
                return None
            return {k:v for k,v in document.items() if k!="id"}
        def commands(document):
            return {p for trigger in (document or {}).get("triggers",[]) for p in trigger["command"]}
        needed,old=commands(after),commands(before)
        if contents(live)==after:
            self.check_registration(needed,old-needed)
            return
        if contents(live)!=before:
            raise TeachingError("Vlastní automatizace se v Home Assistantu liší od uložené verze. Obnovte její konfiguraci před dalším potvrzením.",
                                "The managed automation differs from its stored version. Reconcile its configuration before confirming.",409)
        if (needed-old)&self.sentences():
            raise TeachingError("Jedna z vět je již zaregistrovaná jinou automatizací.",
                                "Another automation has already registered one of these phrases.",409)
        self.resource("DELETE" if after is None else "POST", after)
        if contents(self.resource())!=after:
            raise TeachingError("Home Assistant nepotvrdil uloženou konfiguraci.", "Home Assistant did not confirm the stored configuration.",503)
        self.check_registration(needed,old-needed)
