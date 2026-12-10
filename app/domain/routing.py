import re
from unicodedata import normalize


def small(value, name, lower=0, upper=100000):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(f"invalid {name}")
    return value


def terms(raw):
    if not isinstance(raw, str) or len(raw) > 180:
        raise ValueError("provide a short service symptom phrase")
    return set(re.findall(r"[^\W_]+", normalize("NFKC", raw).casefold()))


def infer(raw, policy):
    query = terms(raw)
    families = {}
    for family, names in policy["aliases"].items():
        for name in names:
            expression = terms(name)
            if expression and expression <= query:
                previous = families.get(family, (0, ""))
                candidate = (len(expression), name)
                families[family] = max(previous, candidate)
    return families


def routes(partner, family, brand, model):
    if not all(isinstance(partner.get(key), list) for key in ("models", "brands", "families")):
        raise ValueError("invalid certified partner terms")
    if family not in partner["families"]:
        return []
    matching = ["certified_family"]
    if partner["brands"] and brand not in partner["brands"]:
        return []
    if brand in partner["brands"]:
        matching.append("brand_agreement")
    if model and model in partner["models"]:
        matching.append("exact_model")
    return matching


def available(partner, jobs, now, latest, needed):
    calendar = partner.get("calendar")
    expiry = small(partner.get("certificate_until"), "certificate expiry")
    opening = small(partner.get("start_day"), "calendar start")
    if not isinstance(calendar, dict):
        raise ValueError("missing service calendar")
    for day in range(max(now, opening), min(expiry - 1, latest) + 1):
        capacity = small(calendar.get(str(day), 0), "day capacity", 0, 1440)
        reserved = sum(small(job.get("minutes"), "reserved minutes", 1, 1440) for job in jobs if job.get("day") == day)
        if capacity - reserved >= needed:
            return day, capacity - reserved
    return None
