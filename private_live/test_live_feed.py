import unittest
from live_feed import FeedState
class TestFeed(unittest.TestCase):
    def setUp(self):
        self.now=1770000000
        self.k="NSE_EQ|TEST"
        self.s=FeedState({self.k:"TEST"},clock=lambda:self.now)
        self.s.connection("CONNECTED")
        self.packet("market_info",marketInfo={"segmentStatus":{"NSE_EQ":"NORMAL_OPEN"}})
    def packet(self,kind,**extra):
        self.s.ingest({"type":kind,"currentTs":str(int(self.now*1000)),**extra})
    def tick(self,kind="live_feed",price=100,age=0,previous=80):
        self.packet(kind,feeds={self.k:{"ltpc":{"ltp":price,"cp":previous,"ltt":str(int(self.now*1000-age))}}})
    def row(self):return self.s.snapshot()["quotes"][0]
    def test_live(self):
        self.tick();self.assertEqual(self.row()["status"],"INITIAL_SNAPSHOT");self.now+=1;self.tick();self.assertEqual(self.row()["status"],"LIVE_TICK");self.assertAlmostEqual(self.row()["change_pct"],25)
    def test_stale(self):
        self.tick();self.now+=31;self.assertEqual(self.row()["status"],"STALE_LAST_TRADE")
    def test_initial(self):
        self.tick("initial_feed");self.assertEqual(self.row()["status"],"INITIAL_SNAPSHOT")
    def test_close(self):
        self.tick();self.packet("market_info",marketInfo={"segmentStatus":{"NSE_EQ":"NORMAL_CLOSE"}});self.assertEqual(self.row()["status"],"SESSION_NOT_OPEN")
    def test_disconnect(self):
        self.tick();self.s.connection("DISCONNECTED");self.assertEqual(self.row()["status"],"DISCONNECTED")
    def test_reconnect(self):
        self.tick();self.s.connection("CONNECTED");self.assertEqual(self.row()["status"],"AWAITING_TICK")
    def test_bad_numbers(self):
        self.tick(price=float("nan"));self.assertEqual(self.s.snapshot()["rejected"],1);self.assertNotIn("price",self.row())
    def test_future(self):
        self.tick(age=-6000);self.assertEqual(self.s.snapshot()["rejected"],1)
    def test_out_of_order(self):
        self.tick();self.tick(age=1000);self.assertEqual(self.s.snapshot()["rejected"],1)
    def test_unknown(self):
        self.s.connection("CONNECTED");self.tick();self.assertEqual(self.row()["status"],"SESSION_UNKNOWN")
    def test_nonwatch(self):
        self.packet("live_feed",feeds={"OTHER":{"ltpc":{"ltp":10,"ltt":str(int(self.now*1000))}}});self.assertNotIn("price",self.row())
    def test_invalid_json(self):
        self.s.ingest("bad");self.assertEqual(self.s.snapshot()["rejected"],1)
    def test_bse_session_independent(self):
        key="BSE_EQ|TEST"
        self.s=FeedState({key:"BSE TEST"},clock=lambda:self.now)
        self.s.connection("CONNECTED")
        self.packet("market_info",marketInfo={"segmentStatus":{"NSE_EQ":"NORMAL_CLOSE","BSE_EQ":"NORMAL_OPEN"}})
        self.k=key
        self.tick("initial_feed")
        self.now+=1
        self.tick()
        self.assertEqual(self.row()["status"],"LIVE_TICK")
        self.packet("market_info",marketInfo={"segmentStatus":{"BSE_EQ":"NORMAL_CLOSE"}})
        self.assertEqual(self.row()["status"],"SESSION_NOT_OPEN")
    def test_bse_unknown_not_nse_open(self):
        self.k="BSE_EQ|TEST"
        self.s=FeedState({self.k:"BSE TEST"},clock=lambda:self.now)
        self.s.connection("CONNECTED")
        self.packet("market_info",marketInfo={"segmentStatus":{"NSE_EQ":"NORMAL_OPEN"}})
        self.tick()
        self.assertEqual(self.row()["status"],"SESSION_UNKNOWN")
    def test_duplicate_timestamp_not_live(self):
        self.tick("initial_feed")
        self.now+=1
        self.tick(age=1000)
        self.assertEqual(self.row()["status"],"INITIAL_SNAPSHOT")
        self.tick()
        self.assertEqual(self.row()["status"],"LIVE_TICK")
    def test_boolean_fractional_and_extreme_values(self):
        self.tick(price=True)
        self.tick(previous=1e-300)
        self.packet("live_feed",feeds={self.k:{"ltpc":{"ltp":100,"cp":80,"ltt":self.now*1000+.5}}})
        self.assertEqual(self.s.snapshot()["rejected"],3)
        self.assertNotIn("price",self.row())
if __name__=="__main__":unittest.main()
