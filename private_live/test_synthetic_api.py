import base64
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from http.server import ThreadingHTTPServer
from synthetic_scheduler import ingest_next
from synthetic_api import handler, latest

class TestSyntheticAPI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "synthetic.db"
        self.ready = True
        self.server = ThreadingHTTPServer(("127.0.0.1",0),handler(self.path,"fixture-password",ready=lambda:self.ready))
        thread = threading.Thread(target=self.server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join,2)
        self.addCleanup(self.server.shutdown)
        self.url = "http://127.0.0.1:%d" % self.server.server_port

    def seed(self):
        db = sqlite3.connect(self.path)
        try:
            ingest_next(db,2)
        finally:
            db.close()

    def request(self, path="/api/synthetic/latest", password="fixture-password"):
        headers={}
        if password is not None:
            headers["Authorization"]="Basic "+base64.b64encode(("owner:"+password).encode()).decode()
        try:
            response=urlopen(Request(self.url+path,headers=headers),timeout=3)
        except HTTPError as error:
            response=error
        with response:
            return response.code,json.loads(response.read()),response.headers

    def test_snapshot(self):
        self.seed()
        status,data,headers=self.request()
        self.assertEqual(status,200)
        self.assertEqual(data["source"],"SYNTHETIC_ONLY")
        self.assertIs(data["is_live"],False)
        self.assertEqual(len(data["quotes"]),2)
        self.assertEqual(headers["Cache-Control"],"no-store")
        self.assertEqual(data,latest(self.path))

    def test_authentication(self):
        for password in (None,"incorrect"):
            status,data,headers=self.request(password=password)
            self.assertEqual(status,401)
            self.assertNotIn("quotes",data)
            self.assertIn("WWW-Authenticate",headers)

    def test_missing_storage(self):
        self.assertEqual(self.request()[0],503)
        self.assertFalse(self.path.exists())

    def test_unknown_path(self):
        self.assertEqual(self.request("/api/live")[0],404)

    def test_updated_snapshot_after_restart(self):
        self.seed()
        old=self.request()[1]["quotes"][0]["simulated_ms"]
        self.seed()
        self.assertEqual(self.request()[1]["quotes"][0]["simulated_ms"],old+2000)

    def test_unhealthy_and_partial_snapshot(self):
        self.seed()
        self.ready=False
        self.assertEqual(self.request()[0],503)
        self.assertEqual(self.request(password=None)[0],401)
        self.ready=True
        with sqlite3.connect(self.path) as db:
            db.execute("DELETE FROM synthetic_ticks WHERE instrument='NSE_EQ|SYNTHETIC'")
        self.assertEqual(self.request()[0],503)

if __name__=="__main__":
    unittest.main()
