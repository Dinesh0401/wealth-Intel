"""Synthetic fixtures only; these tests are not user study observations."""
import importlib.util
import pathlib
import unittest
from copy import deepcopy
P=pathlib.Path(__file__).resolve().parents[1]/"scripts"/"evaluate_discovery.py"
spec=importlib.util.spec_from_file_location("evaluate_discovery",P)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
def fixture(n=10):
    return {"schemaVersion":1,"criticalIncidents":0,"participants":[{"id":f"P{i+1:02d}","consented":True,"interviewComplete":True,"recentRecurringPain":i<6,"tasks":{t:{"outcome":"independent","seconds":90} for t in m.TASKS},"comprehension":i<8,"followup":"yes" if i<3 else "no"} for i in range(n)]}
class DiscoveryTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(m.evaluate(fixture(0))["status"],"BLOCKED_NO_PARTICIPANTS")
    def test_good_synthetic_still_review_required(self):
        self.assertEqual(m.evaluate(fixture())["status"],"REVIEW_REQUIRED")
    def test_missing_research_journey(self):
        d=fixture()
        for p in d["participants"]:p["tasks"]["T2"]={"outcome":"not-tested","seconds":None}
        self.assertFalse(m.evaluate(d)["gates"]["tasks"])
    def test_assisted_not_independent(self):
        d=fixture()
        for p in d["participants"][:3]:p["tasks"]["T1"]["outcome"]="assisted"
        self.assertFalse(m.evaluate(d)["tasks"]["T1"]["pass"])
    def test_pending_followup_blocks(self):
        d=fixture();d["participants"][0]["followup"]="pending"
        self.assertFalse(m.evaluate(d)["gates"]["return"])
    def test_critical_incident_stops(self):
        d=fixture();d["criticalIncidents"]=1
        self.assertEqual(m.evaluate(d)["status"],"STOP_INVESTIGATE")
    def test_privacy_and_duplicates(self):
        for change in ("email","duplicate","consent"):
            d=fixture()
            if change=="email":d["participants"][0]["email"]="synthetic"
            elif change=="duplicate":d["participants"][1]["id"]=d["participants"][0]["id"]
            else:d["participants"][0]["consented"]=False
            with self.assertRaises(ValueError):m.evaluate(d)
    def test_slow_tasks(self):
        d=fixture()
        for p in d["participants"]:p["tasks"]["T3"]["seconds"]=180
        self.assertFalse(m.evaluate(d)["tasks"]["T3"]["pass"])
if __name__=="__main__":unittest.main()
