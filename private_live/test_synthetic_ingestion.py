import sqlite3
import unittest
from synthetic_ingestion import replay

class TestSyntheticIngestion(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

    def test_both_exchanges_and_labels(self):
        result=replay(self.db,3)
        self.assertEqual(result,{"source":"SYNTHETIC_ONLY","inserted":6,"total":6,"rejected":0})
        self.assertEqual(self.db.execute("SELECT DISTINCT source FROM synthetic_ticks").fetchall(),[("SYNTHETIC_ONLY",)])
        self.assertEqual(self.db.execute("SELECT count(DISTINCT instrument) FROM synthetic_ticks").fetchone(),(2,))

    def test_idempotent_replay(self):
        replay(self.db,3)
        self.assertEqual(replay(self.db,3)["inserted"],0)
        self.assertEqual(replay(self.db,5)["total"],10)

    def test_invalid_bounds(self):
        for count in (0,-1,10001):
            with self.assertRaises(ValueError):
                replay(self.db,count)

    def test_storage_rejects_broker_label(self):
        replay(self.db,1)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO synthetic_ticks VALUES(?,?,?,?)",("OTHER",1,100,"LIVE"))

    def test_partition_invariant_prices(self):
        from synthetic_scheduler import START_MS, ingest_next
        replay(self.db, 5, start_ms=START_MS)
        expected=self.db.execute("SELECT * FROM synthetic_ticks ORDER BY instrument,trade_ms").fetchall()
        other=sqlite3.connect(":memory:")
        try:
            for _ in range(5):
                ingest_next(other,1)
            actual=other.execute("SELECT * FROM synthetic_ticks ORDER BY instrument,trade_ms").fetchall()
            self.assertEqual(actual,expected)
            self.assertEqual(len({row[2] for row in actual if row[0]=="NSE_EQ|SYNTHETIC"}),5)
        finally:
            other.close()

if __name__=="__main__":
    unittest.main()
