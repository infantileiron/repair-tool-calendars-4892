import re

from .engine import evaluate
from .routing import small


def apply(command, payload, records, policy, context):
    partner = next((row for row in records if row["id"] == payload.get("partner") and row.get("kind") == "partner"), None)
    if partner is None or small(payload.get("partner_revision"), "partner revision", 1) != partner["revision"]:
        raise ValueError("partner revision changed")
    if command == "reserve_repair":
        ticket, query = payload.get("id"), payload.get("query")
        if not isinstance(ticket, str) or not re.fullmatch(r"GA-[0-9]{3,10}", ticket) or any(row["id"] == ticket for row in records):
            raise ValueError("new repair ticket identifier required")
        if not isinstance(query, dict):
            raise ValueError("supply current fault intake query")
        refreshed = next((row for row in evaluate(query, records, policy, context)["items"] if row["id"] == partner["id"]), None)
        if refreshed is None or refreshed["day"] != payload.get("day"):
            raise ValueError("new slot cannot confirm old quoted intake")
        job = {"id": ticket, "kind": "job", "partner": partner["id"], "state": "reserved", "day": refreshed["day"],
               "minutes": refreshed["minutes"], "intake_generation": context["generation"] + 1}
        return {"changes": [job], "response": {"ticket": ticket, "day": job["day"], "minutes": job["minutes"]}}
    if command != "revise_partner_calendar" or context["role"] != "publisher":
        raise ValueError("dispatch publisher required for capacity revision")
    day = small(payload.get("day"), "day", partner["start_day"], partner["certificate_until"] - 1)
    amount = small(payload.get("minutes"), "revised bench capacity", 0, 1440)
    reason = payload.get("reason")
    if not isinstance(reason, str) or not 8 <= len(reason.strip()) <= 180:
        raise ValueError("attach an intake desk receipt")
    revised = {**partner, "revision": partner["revision"] + 1, "calendar": {**partner["calendar"], str(day): amount},
               "receipt": reason.strip(), "generation": context["generation"] + 1}
    return {"changes": [revised], "response": {"partner": partner["id"], "day": day, "capacity": amount}}
