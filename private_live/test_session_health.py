import unittest
import json
import threading
import base64
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from app import make_handler
from session_health import sanitized_health,compare_health

def snapshot(now=100000,trade=99000,connection="CONNECTED",status="LIVE_TICK"):
    return {"source":"FYERS V3 (personal use)","connection":connection,
            "as_of_ms":now,"rejected":0,"quotes":[
                {"key":exchange+"_EQ|PRIVATE","name":"PRIVATE_NAME","price":123.45,
                 "previous":120,"change_pct":2,"market_status":"OPEN",
                 "status":status,"trade_ms":trade,"token":"SECRET"}
                for exchange in ("NSE","BSE")]}

class HealthTests(unittest.TestCase):
    def test_redaction_and_advancement(self):
        first=sanitized_health(snapshot())
        second=sanitized_health(snapshot(131000,130000))
        raw=json.dumps(first)
        for value in ("PRIVATE","SECRET","123.45","change_pct","previous","token"):
            self.assertNotIn(value,raw)
        self.assertFalse(first["archive_enabled"])
        self.assertTrue(compare_health(first,second)["both_exchanges_advanced"])

    def test_fail_closed_on_stale_or_disconnected(self):
        first=sanitized_health(snapshot())
        for second in (snapshot(131000,99000),snapshot(131000,130000,"DISCONNECTED"),
                       snapshot(131000,130000,status="INITIAL_SNAPSHOT"),
                       snapshot(131000,132000)):
            self.assertFalse(compare_health(first,sanitized_health(second))["both_exchanges_advanced"])

    def test_one_exchange_not_enough(self):
        first=sanitized_health(snapshot())
        raw=snapshot(131000,130000)
        raw["quotes"][1]["status"]="SESSION_UNKNOWN"
        self.assertEqual(compare_health(first,sanitized_health(raw))["advanced"],{"NSE":True,"BSE":False})

    def test_health_requires_auth_and_is_not_cached(self):
        class State:
            def snapshot(self):return snapshot()
        server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(State(),"fixture-password"))
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try:
            def get(headers):
                conn=HTTPConnection("127.0.0.1",server.server_port,timeout=3)
                try:
                    conn.request("GET","/api/health",headers=headers)
                    res=conn.getresponse()
                    return res.status,res.getheader("Cache-Control"),res.read()
                finally:conn.close()
            self.assertEqual(get({})[0],401)
            auth="Basic "+base64.b64encode(b"owner:fixture-password").decode()
            code,cache,body=get({"Authorization":auth})
            self.assertEqual((code,cache),(200,"no-store"))
            self.assertNotIn(b"123.45",body)
            self.assertEqual(json.loads(body)["exchanges"]["NSE"]["live"],1)
        finally:
            server.shutdown()
            server.server_close()
            worker.join()
