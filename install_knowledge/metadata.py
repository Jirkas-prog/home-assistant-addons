"""Optional, bounded learning metadata shared by the reader and companion."""
import unicodedata

SKILLS = ("interpret", "calculate", "diagnose", "compare", "explain", "design")
FIELDS = ("concepts", "prerequisites", "aliases")


def key(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def labels(items, minimum, maximum, *, strict=True):
    if not isinstance(items, list) or not minimum <= len(items) <= maximum:
        raise ValueError("Invalid number of labels")
    result = {}
    for item in items:
        if not isinstance(item, str) or not 1 <= len(item.strip()) <= 48 or not item.isprintable():
            raise ValueError("Expected a short plain-text label")
        text = unicodedata.normalize("NFC", " ".join(item.split()))
        name = key(text)
        if strict and name in result:
            raise ValueError("Duplicate label")
        result.setdefault(name, text)
    return list(result.values())


def metadata(card):
    clean = {"tags": labels(card.get("tags", []), 0, 12, strict=False)}
    if "learning" not in card:
        return clean
    data = card["learning"]
    if not isinstance(data, dict) or set(data) != {"level", "skill", *FIELDS}:
        raise ValueError("Invalid learning fields")
    if type(data["level"]) is not int or data["level"] not in (1, 2, 3) or data["skill"] not in SKILLS:
        raise ValueError("Unknown level or skill")
    learning = {"level": data["level"], "skill": data["skill"],
                "concepts": labels(data["concepts"], 1, 3),
                "prerequisites": labels(data["prerequisites"], 0, 3),
                "aliases": labels(data["aliases"], 0, 4)}
    if set(map(key, learning["concepts"])) & set(map(key, learning["prerequisites"])):
        raise ValueError("A learning objective cannot be its own prerequisite")
    clean["learning"] = learning
    return clean
