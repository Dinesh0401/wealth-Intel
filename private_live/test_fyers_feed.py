import unittest
from fyers_feed import FyersState,SOURCE,SYMBOLS

class FyersTests(unittest.TestCase):
    def setUp(self):
        self.now=1796600000
        self.state=FyersState(lambda:self.now)
        self.state.connection("CONNECTED")
        self.state.update_status({"code":200,"marketStatus":[{"exchange":10,"segment":10,"market_type":"NORMAL","status":"OPEN"},{"exchange":12,"segment":10,"market_type":"NORMAL","status":"CLOSED"}]})
    def tick(self,symbol="NSE:SBIN-EQ",**kwargs):
        self.state.ingest_fyers({"type":"sf","symbol":symbol,"ltp":100,"prev_close_price":80,"last_traded_time":self.now,"exch_feed_time":self.now,**kwargs})
    def row(self,symbol="NSE:SBIN-EQ"):
        return next(x for x in self.state.snapshot()["quotes"] if x["key"]==SYMBOLS[symbol])
    def test_initial_and_live(self):
        self.tick()
        self.assertEqual(self.row()["status"],"INITIAL_SNAPSHOT")
        self.now+=1
        self.tick()
        self.assertEqual(self.row()["status"],"LIVE_TICK")
        self.assertEqual(self.state.snapshot()["source"],SOURCE)
    def test_duplicate_future_and_wrong_symbol(self):
        self.tick()
        self.tick()
        self.assertEqual(self.row()["status"],"INITIAL_SNAPSHOT")
        self.tick(last_traded_time=self.now+60)
        self.tick(ltp=True)
        self.tick("OTHER")
        self.assertEqual(self.state.snapshot()["rejected"],2)
    def test_bse_independent(self):
        self.tick("BSE:SBIN-A")
        self.assertEqual(self.row("BSE:SBIN-A")["status"],"SESSION_NOT_OPEN")
    def test_expired_session_gate(self):
        self.now+=91
        self.tick()
        self.assertEqual(self.row()["status"],"SESSION_UNKNOWN")
    def test_reconnect_clears_gate(self):
        self.tick()
        self.state.connection("CONNECTED")
        self.tick()
        self.assertEqual(self.row()["status"],"SESSION_UNKNOWN")
