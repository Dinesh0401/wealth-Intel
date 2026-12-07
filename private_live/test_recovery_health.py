import unittest
from session_health import sanitized_health
from test_session_health import snapshot
from recovery_health import recovery_summary

def sample(now,connection="CONNECTED"):
    return sanitized_health(snapshot(now,now-1000,connection))

class RecoveryTests(unittest.TestCase):
    def test_recovery_requires_baseline_outage_and_two_fresh_samples(self):
        s=[sample(100000),sample(110000),sample(120000,"DISCONNECTED"),sample(130000),sample(140000)]
        self.assertFalse(recovery_summary(s[:-1])["recovery_observed"])
        self.assertTrue(recovery_summary(s)["recovery_observed"])
    def test_initial_healthy_is_not_recovery(self):
        r=recovery_summary([None,sample(100000),sample(110000)])
        self.assertEqual(r["status"],"NO_IMPAIRMENT_OBSERVED")
        self.assertFalse(r["recovery_observed"])
    def test_local_failure_and_second_outage(self):
        s=[sample(100000),sample(110000),None,sample(130000),sample(140000)]
        self.assertTrue(recovery_summary(s)["recovery_observed"])
        self.assertFalse(recovery_summary(s+[None])["recovery_observed"])
    def test_stale_or_single_exchange_cannot_recover(self):
        bad=sample(140000)
        bad["exchanges"]["BSE"]["live"]=0
        s=[sample(100000),sample(110000),None,sample(130000),bad]
        self.assertEqual(recovery_summary(s)["status"],"IMPAIRMENT_NOT_RECOVERED")
    def test_budget(self):
        with self.assertRaises(ValueError):recovery_summary([None]*61)
