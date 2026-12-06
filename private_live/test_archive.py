import os
import tempfile
import unittest
from pathlib import Path
from archive import open_archive,record_snapshot,REPO,SOURCE

class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=open_archive(self.tmp.name)
        self.addCleanup(self.db.close)
        self.q={"key":"NSE_EQ|TEST","status":"LIVE_TICK","trade_ms":999000,
                "received_ms":999100,"price":100}
        self.snapshot={"source":SOURCE,"connection":"CONNECTED","as_of_ms":1000000,"quotes":[self.q]}
    def test_dedupe_and_first_received(self):
        self.assertEqual(record_snapshot(self.db,self.snapshot,{"NSE_EQ|TEST"}),1)
        self.q["price"]=200
        self.assertEqual(record_snapshot(self.db,self.snapshot,{"NSE_EQ|TEST"}),0)
        self.assertEqual(self.db.execute("SELECT price,received_ms FROM observations").fetchone(),(100,999100))
    def test_nonlive_rejected(self):
        for status in ("INITIAL_SNAPSHOT","STALE_LAST_TRADE","DISCONNECTED","SESSION_NOT_OPEN"):
            self.q["status"]=status
            self.assertEqual(record_snapshot(self.db,self.snapshot,{"NSE_EQ|TEST"}),0)
        self.q["status"]="LIVE_TICK"
        self.snapshot["source"]="SYNTHETIC_ONLY"
        self.assertEqual(record_snapshot(self.db,self.snapshot,{"NSE_EQ|TEST"}),0)
    def test_stale_and_unknown_instrument(self):
        self.assertEqual(record_snapshot(self.db,self.snapshot,{"OTHER"}),0)
        self.snapshot["as_of_ms"]+=31000
        self.assertEqual(record_snapshot(self.db,self.snapshot,{"NSE_EQ|TEST"}),0)
    def test_repository_path_rejected(self):
        with self.assertRaises(ValueError):
            open_archive(REPO/"data")
    @unittest.skipUnless(os.name=="posix","POSIX permissions")
    def test_permissions(self):
        self.assertEqual((Path(self.tmp.name)/"observations.sqlite3").stat().st_mode&0o777,0o600)
