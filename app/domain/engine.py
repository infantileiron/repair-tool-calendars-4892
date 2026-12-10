from .routing import available, infer, routes, small


def evaluate(query, records, policy, context):
    terms = infer(query.get("text", ""), policy)
    if len(terms) != 1:
        return {"items": [], "status": "ambiguous_symptom" if terms else "unknown_symptom", "families": sorted(terms)}
    family, (_, phrase) = next(iter(terms.items()))
    brand, model, region = (query.get(field, "") for field in ("brand", "model", "region"))
    if any(not isinstance(value, str) or len(value) > 32 for value in (brand, model, region)) or region not in policy["regions"]:
        raise ValueError("enter valid brand, model and receiving region")
    today = small(query.get("day", policy["day"]), "booking day")
    before = small(query.get("before", today + 4), "latest intake date", today, today + 60)
    needed = policy["minimum_bench"][family]
    results, quarantine = [], 0
    for row in records:
        if row.get("kind") != "partner" or row.get("active") is not True:
            continue
        try:
            evidence = routes(row, family, brand, model)
            if not evidence:
                continue
            jobs = [job for job in records if job.get("kind") == "job" and job.get("state") == "reserved" and job.get("partner") == row["id"]]
            slot = available(row, jobs, today, before, needed)
            if slot is None:
                continue
            day, free = slot
            priority = small(row.get("priority"), "partner quality priority", 0, 10)
            result = {"id": row["id"], "day": day, "minutes": needed, "available_minutes": free, "title": row["title"],
                      "certificate_until": row["certificate_until"], "matched_symptom": phrase,
                      "evidence": evidence, "region": row["region"], "partner_revision": row["revision"]}
            sort = (day, -len(evidence), row["region"] != region, -priority, -free, row["id"])
            results.append((sort, result))
        except (KeyError, ValueError):
            quarantine += 1
    results.sort(key=lambda row: row[0])
    return {"items": [row[1] for row in results[:policy["route_limit"]]], "quarantined": quarantine,
            "status": "available" if results else "no_approved_intake", "family": family}
