"""Exercise the FYERS state machine through authenticated HTTP with fixture data."""
import base64
import json
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from app import make_handler
from fyers_feed import FyersState
from session_health import compare_health

class DashboardAcceptance(unittest.TestCase):
    def test_authenticated_live_and_disconnect(self):
        now=[1796700000]
        state=FyersState(lambda:now[0])
        state.connection("CONNECTED")
        state.update_status({"code":200,"marketStatus":[{"exchange":e,"segment":10,"market_type":"NORMAL","status":"OPEN"} for e in (10,12)]})
        def ticks():
            for symbol in ("NSE:SBIN-EQ","BSE:SBIN-A"):
                state.ingest_fyers({"type":"sf","symbol":symbol,"ltp":123.45,
                                    "prev_close_price":120,"last_traded_time":now[0],"exch_feed_time":now[0]})
        server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(state,"fixture-password"))
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        auth="Basic "+base64.b64encode(b"owner:fixture-password").decode()
        def read(path,authorized=True):
            conn=HTTPConnection("127.0.0.1",server.server_port,timeout=3)
            try:
                conn.request("GET",path,headers={"Authorization":auth} if authorized else {})
                resp=conn.getresponse()
                return resp.status,resp.read()
            finally:conn.close()
        try:
            self.assertEqual(read("/api/snapshot",False)[0],401)
            self.assertEqual(read("/api/health",False)[0],401)
            ticks()
            self.assertEqual(json.loads(read("/api/health")[1])["exchanges"]["NSE"]["live"],0)
            now[0]+=1
            ticks()
            first=json.loads(read("/api/health")[1])
            now[0]+=10
            ticks()
            status,raw=read("/api/health")
            self.assertEqual(status,200)
            self.assertTrue(compare_health(first,json.loads(raw))["both_exchanges_advanced"])
            self.assertNotIn(b"123.45",raw)
            self.assertIn(b"123.45",read("/api/snapshot")[1])
            state.connection("DISCONNECTED")
            self.assertEqual(json.loads(read("/api/health")[1])["exchanges"]["BSE"]["live"],0)
            self.assertEqual(read("/api/history")[0],404)
        finally:
            server.shutdown()
            server.server_close()
            worker.join()
