import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from synthetic_scheduler import START_MS, ingest_next, run

class TestSyntheticScheduler(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

    def test_resume(self):
        self.assertEqual(ingest_next(self.db, 2)["total"], 4)
        self.assertEqual(ingest_next(self.db, 3)["total"], 10)
        self.assertEqual(self.db.execute("SELECT MAX(trade_ms) FROM synthetic_ticks").fetchone()[0], START_MS + 4000)

    def test_restart_and_concurrent_writers(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "synthetic.db"
            def worker(_):
                db = sqlite3.connect(path, timeout=10)
                try:
                    return ingest_next(db, 2)["inserted"]
                finally:
                    db.close()
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(list(pool.map(worker, range(2))), [4, 4])
            db = sqlite3.connect(path)
            try:
                self.assertEqual(ingest_next(db, 1)["total"], 10)
            finally:
                db.close()

    def test_failure_rolls_back(self):
        ingest_next(self.db, 1)
        def fail(db, *args, **kwargs):
            db.execute("DELETE FROM synthetic_ticks")
            raise RuntimeError("fixture failure")
        with patch("synthetic_scheduler.replay", side_effect=fail):
            with self.assertRaises(RuntimeError):
                ingest_next(self.db, 2)
        self.assertFalse(self.db.in_transaction)
        self.assertEqual(ingest_next(self.db, 1)["total"], 4)

    def test_bounded_run_and_stop(self):
        messages = []
        self.assertEqual(run(self.db, count=1, cycles=1, emit=messages.append), 1)
        self.assertIn("SYNTHETIC_ONLY", messages[0])
        stop = threading.Event()
        stop.set()
        self.assertEqual(run(self.db, stop=stop, emit=messages.append), 0)
        self.assertEqual(len(messages), 1)

    def test_invalid_bounds(self):
        for count in (0, 10001):
            with self.assertRaises(ValueError):
                ingest_next(self.db, count)
        with self.assertRaises(ValueError):
            run(self.db, interval=0)
        with self.assertRaises(ValueError):
            run(self.db, cycles=0)

if __name__ == "__main__":
    unittest.main()
