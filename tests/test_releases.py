import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app import releases
from app.domain.contracts import RECORDS
from app.errors import Conflict
from app.inventory import ingest
from app.policies import stage
from app.postings import lookup
from tests.support import CatalogCase, EDITOR, VIEWER, nonempty_example


class ReleaseTests(CatalogCase):
    def snapshot(self, generation):
        with self.catalog.store.transaction() as db:
            return {key: (sequence, body) for key, sequence, body in releases.checked_snapshot(
                db, releases.get_release(db, generation))}

    def test_ingested_draft_does_not_change_published_search(self):
        generation = self.seed()
        query, _ = nonempty_example()
        active = self.catalog.search(EDITOR, query)
        self.edit("ingest", {"events": [{"id": RECORDS[0]["id"], "sequence": 2, "withdrawn": True}]}, "withdraw")
        unchanged = self.catalog.search(EDITOR, query)
        self.assertEqual(unchanged["generation"], generation)
        self.assertEqual(unchanged, active)

    def test_publish_compare_and_swap_and_noop_generation(self):
        generation = self.seed()
        with self.assertRaises(Conflict):
            self.edit("publish", {"expected_generation": 0, "revision": 1}, "stale")
        same = self.edit("publish", {"expected_generation": generation, "revision": 1}, "no-change")
        self.assertEqual(same["generation"], generation)

    def test_rollback_preserves_current_withdrawals_and_record_values(self):
        initial = self.seed()
        key = RECORDS[0]["id"]
        second = RECORDS[1]
        events = [{"id": key, "sequence": 2, "withdrawn": True},
                  {"id": second["id"], "sequence": 2, "record": second}]
        with self.catalog.store.transaction(write=True) as db:
            ingest(db, events)
            updated = releases.publish(db, 1, initial, "test")
        rollback = self.edit("rollback", {"expected_generation": updated["generation"], "target_generation": initial}, "restore")
        self.assertIn(key, self.snapshot(initial))
        self.assertNotIn(key, self.snapshot(rollback["generation"]))
        self.assertEqual(self.snapshot(rollback["generation"])[second["id"]], (2, second))
        self.assertEqual(rollback["reason"], "rollback")

    def test_publication_checksum_detects_storage_divergence(self):
        generation = self.seed()
        with self.catalog.store.transaction(write=True) as db:
            db.execute("UPDATE release_documents SET sequence=sequence+1 WHERE generation=?", (generation,))
        with self.assertRaisesRegex(Conflict, "checksum"):
            self.snapshot(generation)

    def test_republication_indexes_the_mutated_document_only_for_new_release(self):
        ids = ["one", "two"]
        with self.catalog.store.transaction(write=True) as db:
            revision = stage(db, {}, "test")["revision"]
            ingest(db, [{"id": key, "sequence": 1, "record": {"title": "shared " + key}} for key in ids])
            first = releases.publish(db, revision, 0, "test")["generation"]
            ingest(db, [{"id": "one", "sequence": 2, "record": {"title": "unique"}}])
            second = releases.publish(db, revision, first, "test")["generation"]
            self.assertEqual(lookup(db, first, "shared"), ids)
            self.assertEqual(lookup(db, second, "shared"), ["two"])
            self.assertEqual(lookup(db, second, "unique"), ["one"])


TEMP_STATION = {"id": "SV-99", "kind": "partner", "title": "Afternoon temp desk", "active": True,
                "revision": 1, "certificate_until": 80, "families": ["inlet-leak"],
                "brands": ["fawn"], "region": "east", "models": ["FW-11"], "start_day": 43,
                "calendar": {"43": 60}, "priority": 1}


class HandoverRosterTests(CatalogCase):
    """Shift change on the east desk: 120 bench minutes, three 15-minute tickets."""

    def setUp(self):
        super().setUp()
        self.query = {"text": "hiss at inlet", "brand": "fawn", "model": "FW-11",
                      "region": "east", "day": 43, "before": 43}
        self.seed()
        events = [{"id": "GA-404", "sequence": 2, "withdrawn": True}]
        events += [{"id": tid, "sequence": 1, "record": self.ticket(tid)}
                   for tid in ("GA-501", "GA-502", "GA-503")]
        events.append({"id": "SV-99", "sequence": 1, "record": TEMP_STATION})
        self.edit("ingest", {"events": events}, "morning-ingest")
        self.morning = self.edit("publish", {"expected_generation": 1, "revision": 1},
                                 "morning-publish")["generation"]

    @staticmethod
    def ticket(tid):
        return {"id": tid, "kind": "job", "partner": "SV-21", "state": "reserved",
                "day": 43, "minutes": 15}

    def live_generation(self):
        return self.catalog.status()["generation"]

    def listed(self, result, pid):
        return next((row for row in result["items"] if row["id"] == pid), None)

    def free_minutes(self, pid="SV-21"):
        item = self.listed(self.catalog.search(VIEWER, self.query), pid)
        return item["available_minutes"] if item else None

    def renumber(self, old, new, tag):
        # Same station, day and minutes; only the ticket identifier changes.
        self.edit("ingest", {"events": [{"id": old, "sequence": 2, "withdrawn": True},
                                        {"id": new, "sequence": 1, "record": self.ticket(new)}]},
                  f"renumber-{tag}")
        self.edit("publish", {"expected_generation": self.live_generation(), "revision": 1},
                  f"renumber-publish-{tag}")

    def switch_back(self, key, body=None):
        body = body or {"expected_generation": self.live_generation(),
                        "target_generation": self.morning}
        return self.edit("rollback", body, key)

    def test_renumbered_tickets_keep_their_minutes_after_each_switch_back(self):
        self.assertEqual(self.free_minutes(), 75)
        for tag, (old, new) in enumerate([("GA-501", "GA-511"), ("GA-502", "GA-512"),
                                          ("GA-503", "GA-513")], 1):
            self.renumber(old, new, tag)
            self.switch_back(f"switch-back-{tag}")
            self.assertEqual(self.free_minutes(), 75)

    def test_withdrawn_temp_station_stays_hidden_after_switch_back(self):
        result = self.catalog.search(VIEWER, self.query)
        self.assertIsNotNone(self.listed(result, "SV-99"))
        self.edit("ingest", {"events": [{"id": "SV-99", "sequence": 2, "withdrawn": True}]},
                  "temp-close")
        self.edit("publish", {"expected_generation": self.live_generation(), "revision": 1},
                  "temp-close-publish")
        self.switch_back("switch-back-close")
        result = self.catalog.search(VIEWER, self.query)
        self.assertIsNone(self.listed(result, "SV-99"))
        self.assertEqual(self.free_minutes(), 75)

    def test_unsigned_reduction_draft_does_not_change_dispatch_answer(self):
        reduced = {**RECORDS[0], "calendar": {"43": 75, "44": 80}}
        self.edit("ingest", {"events": [{"id": "SV-21", "sequence": 2, "record": reduced}]},
                  "reduction-draft")
        # Receipt not signed: the 40-minute tool is still accepted today.
        self.assertEqual(self.free_minutes(), 75)
        # Station master signs the receipt: 75 - 45 = 30 minutes left, tool no longer fits.
        self.edit("publish", {"expected_generation": self.live_generation(), "revision": 1},
                  "reduction-signed")
        self.assertIsNone(self.listed(self.catalog.search(VIEWER, self.query), "SV-21"))

    def test_lost_switch_receipt_retry_does_not_repeat_the_switch(self):
        self.renumber("GA-501", "GA-511", 1)
        body = {"expected_generation": self.live_generation(), "target_generation": self.morning}
        first = self.switch_back("switch-retry", body)
        second = self.switch_back("switch-retry", body)
        self.assertEqual(first, second)
        self.assertEqual(self.live_generation(), first["generation"])
        self.assertEqual(self.free_minutes(), 75)

    def test_concurrent_dispatch_queries_stay_consistent_and_fast(self):
        workers = 8
        gate = Barrier(workers)

        def query(_):
            gate.wait(timeout=5)
            start = time.monotonic()
            result = self.catalog.search(VIEWER, self.query)
            return result, time.monotonic() - start

        with ThreadPoolExecutor(max_workers=workers) as pool:
            outcomes = list(pool.map(query, range(workers)))
        for result, elapsed in outcomes:
            self.assertEqual(self.listed(result, "SV-21")["available_minutes"], 75)
            self.assertLess(elapsed, 0.150)
