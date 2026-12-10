from unittest import TestCase

from app.domain.contracts import DEMOS, MAIN, POLICY, RECORDS
from app.domain.engine import evaluate
from app.domain.workflow import apply


ACTOR = {"actor": "repair-lead", "role": "publisher", "generation": 1}
REVISE = {"partner": "SV-21", "partner_revision": 1, "day": 43, "minutes": 80, "reason": "Desk reduces intake for staff coverage"}


def merge(*changes):
    rows = {row["id"]: row for row in RECORDS}
    rows.update({row["id"]: row for row in changes})
    return list(rows.values())


class ToolIntakeTests(TestCase):
    def test_seed(self):
        for query, expected in DEMOS:
            self.assertEqual(next((row["id"] for row in evaluate(query, RECORDS, POLICY, ACTOR)["items"]), None), expected)

    def test_family_route_with_no_exact_brand_still_has_certificate(self):
        row = evaluate(MAIN, RECORDS, POLICY, ACTOR)["items"][1]
        self.assertEqual(row["evidence"], ["certified_family"])
        self.assertEqual(row["id"], "SV-23")

    def test_updated_calendar_keeps_booking_and_changes_next_result(self):
        new = apply("revise_partner_calendar", REVISE, RECORDS, POLICY, ACTOR)["changes"][0]
        result = evaluate(MAIN, merge(new), POLICY, ACTOR)
        self.assertEqual(result["items"][0]["id"], "SV-23")
        self.assertEqual(new["generation"], 2)

    def test_reservation_closes_remaining_first_day_capacity(self):
        payload = {"partner": "SV-21", "partner_revision": 1, "id": "GA-405", "query": MAIN, "day": 43}
        job = apply("reserve_repair", payload, RECORDS, POLICY, ACTOR)["changes"][0]
        records = merge(job)
        with self.assertRaisesRegex(ValueError, "old quoted intake"):
            apply("reserve_repair", {**payload, "id": "GA-406"}, records, POLICY, ACTOR)

    def test_certificate_expiry_is_strict_upper_day(self):
        rows = evaluate(MAIN, RECORDS, POLICY, ACTOR)["items"]
        self.assertTrue(all(row["id"] != "SV-28" for row in rows))

    def test_later_qualified_day_available_if_search_window_permits(self):
        change = apply("revise_partner_calendar", REVISE, RECORDS, POLICY, ACTOR)["changes"][0]
        rows = evaluate({**MAIN, "before": 44}, merge(change), POLICY, ACTOR)["items"]
        self.assertEqual(rows[1]["day"], 44)

    def test_cooccurring_incompatible_syndromes_clarify(self):
        result = evaluate({**MAIN, "text": "hiss at inlet and stalls"}, RECORDS, POLICY, ACTOR)
        self.assertEqual(result["families"], ["inlet-leak", "work-cycle"])
        self.assertFalse(result["items"])

    def test_malformed_day_capacity_does_not_overbook(self):
        result = evaluate(MAIN, merge({**RECORDS[0], "calendar": {"43": True}}), POLICY, ACTOR)
        self.assertEqual(result["quarantined"], 1)
        self.assertEqual(result["items"][0]["id"], "SV-23")

    def test_advanced_calendar_revision_rejects_stale_reservations(self):
        changed = apply("revise_partner_calendar", REVISE, RECORDS, POLICY, ACTOR)["changes"][0]
        with self.assertRaisesRegex(ValueError, "revision changed"):
            apply("revise_partner_calendar", REVISE, merge(changed), POLICY, ACTOR)
