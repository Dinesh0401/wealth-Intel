import unittest
from datetime import date,datetime,timezone
from fyers_history import diagnostic

class Client:
    def __init__(self,response):self.response=response;self.calls=[]
    def history(self,**kwargs):self.calls.append(kwargs);return self.response

class HistoryTests(unittest.TestCase):
    def test_contract(self):
        day=date(2026,12,4);now=datetime(2026,12,7,tzinfo=timezone.utc)
        stamp=int(datetime(2026,12,4,4,tzinfo=timezone.utc).timestamp())
        valid={"s":"ok","code":200,"candles":[[stamp,10,12,9,11,100]]}
        def run(c):return diagnostic(c,"NSE:TEST-EQ",day,day,[day],now=now)
        c=Client(valid)
        self.assertEqual(run(c)["status"],"HISTORY_CONTRACT_PASS")
        self.assertEqual(c.calls[0]["data"]["resolution"],"D")
        for response in [{"s":"error","code":401},{**valid,"candles":[]},{**valid,"candles":[[stamp,10,8,9,11,100]]},{**valid,"candles":[[stamp,10,12,9,float("nan"),100]]},{**valid,"candles":[[stamp+86400,10,12,9,11,100]]}]:
            self.assertNotEqual(run(Client(response))["status"],"HISTORY_CONTRACT_PASS")
        self.assertFalse(run(c)["point_in_time_verified"])
        self.assertFalse(run(c)["retained"])
    def test_future_no_request(self):
        day=date(2026,12,7);c=Client({})
        self.assertEqual(diagnostic(c,"NSE:TEST-EQ",day,day,[day],now=datetime(2026,12,7,tzinfo=timezone.utc))["status"],"INVALID_DATE_RANGE")
        self.assertEqual(c.calls,[])
