import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from synthetic_service import Worker, read_password
from synthetic_api import latest

class TestSyntheticService(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"synthetic.db"
        self.now=0
        self.worker=Worker(self.path,interval=1,retain=3,clock=lambda:self.now)

    def test_readiness_and_staleness(self):
        self.assertFalse(self.worker.ready())
        self.worker.batch()
        self.assertTrue(self.worker.ready())
        self.now=31
        self.assertFalse(self.worker.ready())
        self.worker.batch()
        self.assertTrue(self.worker.ready())

    def test_retention_and_restart(self):
        for _ in range(6):
            self.worker.batch()
        old=latest(self.path)["quotes"][0]["simulated_ms"]
        restarted=Worker(self.path,retain=3)
        restarted.batch()
        self.assertEqual(latest(self.path)["quotes"][0]["simulated_ms"],old+1000)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM synthetic_ticks").fetchone(),(6,))

    def test_failure_and_recovery(self):
        self.worker.batch()
        with patch("synthetic_service.ingest_next",side_effect=RuntimeError("fixture")):
            with self.assertRaises(RuntimeError):
                self.worker.batch()
        self.assertFalse(self.worker.ready())
        self.worker.batch()
        self.assertTrue(self.worker.ready())

    def test_secret_validation(self):
        secret=self.path.with_name("secret")
        secret.write_text("a"*32+"\n")
        self.assertEqual(read_password(secret),"a"*32)
        secret.write_text("short")
        with self.assertRaises(ValueError):
            read_password(secret)

if __name__=="__main__":
    unittest.main()
