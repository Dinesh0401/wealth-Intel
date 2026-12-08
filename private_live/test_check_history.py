import unittest
from contextlib import contextmanager
from datetime import date,datetime,timezone
from check_history import run_check

class HistoryAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.calls=0
        self.day=date(2026,12,4)
        self.now=datetime(2026,12,8,tzinfo=timezone.utc)
    @contextmanager
    def factory(self):
        self.calls+=1
        class Client:
            def history(self,**kwargs):
                stamp=int(datetime(2026,12,4,4,tzinfo=timezone.utc).timestamp())
                return {"s":"ok","code":200,"candles":[[stamp,10,12,9,11,100]]}
        yield Client()
    def run_check(self,**overrides):
        args=dict(symbol="NSE:SBIN-EQ",start=self.day,end=self.day,
                  calendar="2026-12-04",rights_confirmed=True,
                  client_factory=self.factory,now=self.now)
        args.update(overrides)
        return run_check(**args)
    def test_no_authorization_without_review(self):
        self.assertEqual(self.run_check(rights_confirmed=False)["status"],"RIGHTS_NOT_CONFIRMED")
        self.assertEqual(self.run_check(calendar="2026-12-04,2026-12-04")["status"],"INVALID_REVIEWED_CALENDAR")
        self.assertEqual(self.run_check(symbol="NSE:OTHER-EQ")["status"],"INVALID_SYMBOL")
        self.assertEqual(self.calls,0)
    def test_redacted_success(self):
        report=self.run_check()
        self.assertEqual(report,{"status":"HISTORY_CONTRACT_PASS","sessions":1,"retained":False,"point_in_time_verified":False,"real_model_validated":False})
        self.assertEqual(self.calls,1)
    def test_current_day_excluded_before_login(self):
        today=date(2026,12,8)
        self.assertEqual(self.run_check(start=today,end=today,calendar=today.isoformat())["status"],"INVALID_DATE_RANGE")
        self.assertEqual(self.calls,0)
    def test_error_redacted(self):
        @contextmanager
        def failure():
            raise RuntimeError("private fixture credential")
            yield
        self.assertEqual(self.run_check(client_factory=failure)["status"],"AUTHORIZATION_OR_PROVIDER_FAILURE")
