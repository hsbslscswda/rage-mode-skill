from pathlib import Path
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

from scripts.relay import Refused, step


class SoloTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.db = Path(d.name) / "solo.sqlite"
        self.s("mode", "solo")

    def s(self, verb, *args, **kwargs):
        return step(self.db, verb, *args, now=100, **kwargs)

    def queue(self):
        return self.s("queue", "A01", "primary", "pending:unique-A01")

    def test_no_delegate_on_queue_advance_or_skip(self):
        with self.assertRaises(Refused):
            self.s("queue", "A01", "delegate", "pending:unique-A01")
        self.queue()
        with self.assertRaises(Refused):
            self.s("claim", "A01", "delegate", "helper")
        t = self.s("claim", "A01", "primary", "dot")["token"]
        self.s("block", t, "device offline")
        with self.assertRaises(Refused):
            self.s("skip", "A01", "cloud alternative", "A02", "delegate", "pending:unique-A02")
        self.s("resume", "A01", "device verified online")
        t = self.s("claim", "A01", "primary", "dot")["token"]
        self.s("submit", t, "proof.md")
        with self.assertRaises(Refused):
            self.s("advance", "A01", "verified", "A02", "delegate", "pending:unique-A02")
        self.assertEqual(self.s("advance", "A01", "verified", "A02", "primary",
                                "pending:unique-A02")["state"], "queued")

    def test_pause_retires_bound_wake_even_after_unpause(self):
        self.queue()
        self.s("bind", "pending:unique-A01", "old-id")
        p = self.s("pause", "user asked to wait")
        self.assertEqual((p["retired_wake"], p["paused"], p["wake"]), ("old-id", 1, None))
        with self.assertRaises(Refused):
            self.s("claim", "A01", "primary", "worker")
        self.s("unpause", "user asked to continue")
        with self.assertRaises(Refused):
            self.s("claim", "A01", "primary", "worker", wake="old-id")
        self.s("reserve", "A01", "pending:new-request")
        self.s("bind", "pending:new-request", "new-id")
        self.assertEqual(self.s("claim", "A01", "primary", "worker", wake="new-id")["state"], "working")

    def test_pending_create_cannot_bind_after_pause(self):
        self.queue()
        self.s("pause", "user went offline")
        self.s("unpause", "user returned")
        with self.assertRaises(Refused):
            self.s("bind", "pending:unique-A01", "late-id")
        self.assertIsNone(self.s("status")["wake"])

    def test_pause_current_worker_allows_evidence_not_next_work(self):
        self.queue()
        t = self.s("claim", "A01", "primary", "dot")["token"]
        self.s("pause", "user asked to stop")
        with self.assertRaises(Refused):
            self.s("beat", t)
        self.s("submit", t, "checkpoint.md")
        with self.assertRaises(Refused):
            self.s("advance", "A01", "verified", "A02", "primary", "pending:unique-A02")
        self.s("unpause", "user resumed")
        self.assertEqual(self.s("finish", "A01", "verified")["state"], "finished")

    def test_no_mode_switch_midrun(self):
        self.queue()
        with self.assertRaises(Refused):
            self.s("mode", "team")
        self.assertEqual(self.s("status")["mode"], "solo")

    def test_pause_claim_race_never_leaves_a_second_worker(self):
        self.queue()
        self.s("bind", "pending:unique-A01", "callback")
        def wake():
            try:
                return self.s("claim", "A01", "primary", "dot", wake="callback")
            except Refused:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            x=pool.submit(wake)
            y=pool.submit(self.s, "pause", "explicit stop")
            y.result()
            x.result()
        with self.assertRaises(Refused):
            self.s("claim", "A01", "primary", "second-dot", wake="callback")
        result = self.s("status")
        self.assertEqual(result["paused"], 1)
        self.assertIsNone(result["wake"])


if __name__ == "__main__":
    unittest.main()
