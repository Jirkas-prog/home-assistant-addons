"""Restricted Czech teaching grammar and deterministic voice-rule compiler."""
import re
import unicodedata


SLOTS = tuple(f"light_{i}" for i in range(1,7))
BLOCK = re.compile(r"\b(?:cerpadl\w*|pump\w*|kotl\w*|bojler\w*|boiler\w*|tiskarn\w*|printer\w*|bambu\w*|jistic\w*|napajen\w*|rele\w*|vytap\w*|heater\w*|ventilator\w*|3d)\b")
ON = r"(?:rozsvit(?:it|te)?|zapn(?:i|out)|rozsvetlit|rozn(?:i|out))"
OFF = r"(?:zhasn(?:i|out|ete)|vypn(?:i|out))"
LEARN = r"(?:(?:p[řr][ií][sš]t[eě] )?(?:kdy[zž]|a[zž]) (?:p[řr][ií][sš]t[eě] )?(?:[řr]eknu|pov[ií]m)|(?:na )?(?:povel|p[řr][ií]kaz|fr[aá]zi))"
ALL = r"(?:vsech(?:no|na|ny|na svetla|ny svetla| sest(?: svetel)?)?|vsechna svetla|vse)"
REST = r"(?:ostatni|zbyl[aey]|zbyvajici)(?: svetla)?"


class TeachingError(Exception):
    def __init__(self, cs, en, status=400):
        self.cs, self.en, self.status = cs, en, status
        super().__init__(cs)


def fold(value):
    text = unicodedata.normalize("NFKD", value.casefold())
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def unclear():
    return TeachingError("Napište „Když řeknu …, rozsviť …“. Do hlasové věty uveďte místnost a do akce konkrétní světla. Více pravidel oddělte tečkou.",
                         "Use the Czech form “Když řeknu …, rozsviť …”. Name the room in the voice phrase and the lights in the action. Separate multiple rules with a period.")


def phrase_forms(value, catalog):
    phrase = " ".join(value.strip(" „“”\"'»«.,:!").casefold().split())
    room_match = re.search(r"(?:^| )(?:(v|ve) )?("+catalog["room_pattern"]+r")$", fold(phrase))
    if not 3 <= len(phrase) <= 100 or not re.fullmatch(r"[^\W_]+(?: [^\W_]+)*", phrase) or not room_match:
        raise TeachingError("Hlasová věta musí končit názvem nastavené místnosti a obsahovat pouze slova nebo čísla.",
                            "End the voice phrase with the configured room name and use only words or numbers.")
    if BLOCK.search(fold(phrase)) or re.search(r"\b(?:v|ve|na|dole|nahore)\b",fold(phrase)[:room_match.start()]):
        raise unclear()
    # Only vary the preposition for the same explicit room name.
    forms = [phrase]
    if room_match.group(1) or len(catalog["forms"])>1 and room_match.group(2)!=fold(catalog["name"]):
        prefix_text = phrase[:room_match.start()].rstrip()
        room_text = phrase[-len(room_match.group(2)):]
        for prefix in ("v ", "ve ", ""):
            forms.append((prefix_text+" "+prefix+room_text).strip())
    return list(dict.fromkeys(forms))


def targets(text, selected, catalog):
    text = text.strip(" ,")
    if re.fullmatch(ALL, text):
        return list(SLOTS)
    if re.fullmatch(REST, text) and selected:
        return [key for key in SLOTS if key not in selected]
    chosen = []
    for part in re.split(r"\s*(?:,|\ba\b|\bi\b)\s*", text):
        role = catalog["aliases"].get(part)
        if not role:
            raise unclear()
        if role not in chosen:
            chosen.append(role)
    return chosen


def action_set(action, phrase, catalog):
    text = fold(action).strip(" .,!?:")
    text = re.sub(r"^(?:(?:tak|prosim|priste|chci|at|aby se|aby|pouze|jenom|jen)\s+)+", "", text)
    text = re.sub(r"^se\s+", "", text)
    text = re.sub(r"\b(?:jenom|jen|pouze|prosim|mi|nam)\b", " ", text)
    text = " ".join(text.split())
    on, off = [], []
    # Commas between light names stay intact. Split only before another action.
    clauses = re.split(fr"\s*(?:,|\ba\b)\s*(?=(?:{ON}|{OFF}|{REST}\s+(?:{ON}|{OFF}))\b)", text)
    for clause in clauses:
        m = re.fullmatch(fr"({ON}|{OFF})\s+(.+)", clause)
        r = re.fullmatch(fr"(.+)\s+({ON}|{OFF})", clause)
        if m:
            verb, names = m[1], m[2]
        elif r:
            names, verb = r[1], r[2]
        else:
            names = clause
            start = re.match(fr"({ON}|{OFF})\b", fold(phrase))
            if not start:
                raise unclear()
            verb = start[1]
        result = targets(names, on+off, catalog)
        (off if re.fullmatch(OFF, verb) else on).extend(result)
    if set(on) & set(off) or not on and not off:
        raise unclear()
    return list(dict.fromkeys(on)), list(dict.fromkeys(off))


def parse(text, catalog, previous=None):
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 1200 or BLOCK.search(fold(text)):
        raise unclear()
    changes = []
    for statement in re.split(r"[.;\n]+", text.strip(" .;!?\n")):
        statement = statement.strip()
        if not statement:
            continue
        direct = re.fullmatch(fr"{LEARN}\s+(.+?)(?:\s*[,:]\s*|\s+tak\s+)(.+)", statement, re.I)
        reverse = re.fullmatch(fr"(.+?)\s*[,]?\s+(?:a[žz] )?{LEARN}\s+(.+)", statement, re.I)
        if direct:
            phrase, action = direct.groups()
        elif reverse:
            action, phrase = reverse.groups()
        elif previous and len(previous)==1 and len(text.strip(" .;!?\n").split("."))==1:
            phrase, action = previous[0]["phrase"], statement
            action = re.sub(r"^(?:(?:ne[, ]+|oprava[, :]*)|(?:m[ií]sto toho|rad[eě]ji)\s+)+", "", action, flags=re.I)
        else:
            raise unclear()
        phrase = phrase_forms(phrase,catalog)[0]
        on, off = action_set(action, phrase,catalog)
        changes.append({"room": catalog["name"], "phrase": phrase, "on": on, "off": off})
    if not changes:
        raise unclear()
    return changes


def keys(rule, catalog):
    return {fold(p) for p in phrase_forms(rule["phrase"],catalog)}


def merge(rules, changes, catalog):
    amended, seen = list(rules), set()
    for rule in changes:
        forms = keys(rule,catalog)
        if seen & forms:
            raise unclear()
        seen |= forms
        i=next((i for i,old in enumerate(amended) if keys(old,catalog) & forms),len(amended))
        amended[i:i+1]=[rule]
    if len(amended)>100:
        raise TeachingError("Sada může mít nejvýše 100 pravidel.", "A rule set can contain at most 100 rules.")
    return amended


def compile_automation(rules, catalog, marker):
    if not rules:
        return None
    triggers, branches = [], []
    for i, rule in enumerate(rules):
        trigger_id = "phrase_" + str(i)
        triggers.append({"trigger":"conversation","id":trigger_id,"command":phrase_forms(rule["phrase"],catalog)})
        sequence = []
        for direction in ("on","off"):
            ids = [catalog["entities"][role] for role in rule[direction]]
            if ids:
                sequence.append({"action":"light.turn_"+direction,"target":{"entity_id":ids}})
        sequence.append({"set_conversation_response":"Hotovo."})
        branches.append({"conditions":[{"condition":"trigger","id":trigger_id}],"sequence":sequence})
    return {"alias":"Naučit domácnost – naučené věty","description":marker,
            "triggers":triggers,"conditions":[],"actions":[{"choose":branches}],"mode":"queued","max":5}
