from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from scripts.relay import Refused, budget, step


class RelayTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "relay.sqlite3"

    def run_step(self, verb, *args, now=100, **kw):
        return step(self.db, verb, *args, now=now, **kw)

    def queue(self):
        return self.run_step("queue", "A01", "primary", "pending:task-001")

    def claim(self):
        self.queue()
        return self.run_step("claim", "A01", "primary", "worker")["token"]

    def test_duplicate_and_stale_callback(self):
        self.queue()
        with self.assertRaises(Refused):
            self.run_step("claim", "A01", "primary", "worker", wake="pending:task-001")
        self.run_step("bind", "pending:task-001", "active-id")
        with self.assertRaises(Refused):
            self.run_step("claim", "A01", "primary", "worker", wake="old-id")
        with self.assertRaises(Refused):
            self.run_step("claim", "A01", "delegate", "worker", wake="active-id")
        got = self.run_step("claim", "A01", "primary", "worker", wake="active-id")
        self.assertEqual(got["consumed_wake"], "active-id")
        with self.assertRaises(Refused):
            self.run_step("claim", "A01", "primary", "worker", wake="active-id")

    def test_competing_workers(self):
        self.queue()
        def compete(i):
            try:
                self.run_step("claim", "A01", "primary", f"worker-{i}")
                return True
            except Refused:
                return False
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(compete, range(8))), 1)

    def test_recovery_and_expired_token(self):
        first = self.claim()
        self.run_step("beat", first, now=200)
        with self.assertRaises(Refused):
            self.run_step("recover", "A01", "verified stopped", now=1099)
        with self.assertRaises(Refused):
            self.run_step("recover", "A01", "", now=1100)
        self.run_step("recover", "A01", "verified process exited", now=1100)
        second = self.run_step("claim", "A01", "primary", "worker", now=1101)["token"]
        self.assertNotEqual(first, second)
        with self.assertRaises(Refused):
            self.run_step("submit", first, "evidence.md", now=1102)

    def test_advance_is_durable_and_finish(self):
        t = self.claim()
        with self.assertRaises(Refused):
            self.run_step("submit", t, "")
        self.run_step("submit", t, "evidence.md")
        snapshot = self.run_step("advance", "A01", "partial, route verified", "A02",
                                 "primary", "pending:task-002")
        self.assertEqual((snapshot["task"], snapshot["wake"]), ("A02", "pending:task-002"))
        with closing(sqlite3.connect(self.db)) as c:
            self.assertIn("evidence.md", c.execute(
                "SELECT payload FROM events WHERE verb='advance'").fetchone()[0])
        with self.assertRaises(Refused):
            self.run_step("reserve", "A02", "pending:duplicate")
        t2 = self.run_step("claim", "A02", "primary", "worker")["token"]
        self.run_step("submit", t2, "second.md")
        self.assertEqual(self.run_step("finish", "A02", "verified")["state"], "finished")

    def test_block_skip_and_reconcile_rejected_wake(self):
        t = self.claim()
        self.run_step("block", t, "input offline")
        s = self.run_step("skip", "A01", "separate next task", "A02",
                          "primary", "pending:task-002")
        self.run_step("reject-wake", s["wake"], "scheduler explicitly refused")
        self.run_step("reserve", "A02", "pending:task-003")
        with self.assertRaises(Refused):
            self.run_step("bind", "pending:task-002", "late-id")
        self.run_step("bind", "pending:task-003", "new-id")
        self.assertEqual(self.run_step("status")["wake"], "new-id")

    def test_budget_fails_closed(self):
        for bad in ("unknown", "NaN", "Infinity", "-1", "101", "55"):
            self.assertFalse(budget(bad, "55", "0"))
        self.assertTrue(budget("90", "55", "4"))
        self.assertFalse(budget("58", "55", "4"))


if __name__ == "__main__":
    unittest.main()
