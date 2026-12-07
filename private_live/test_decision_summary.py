import unittest
import tempfile
import json
from datetime import datetime,timezone
from pathlib import Path
from decision_summary import decision_summary

class DecisionSummaryTests(unittest.TestCase):
    def test_fails_closed_even_when_report_claims_approval(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report"
            now=datetime(2026,12,7,tzinfo=timezone.utc)
            valid=dict(generated=now.isoformat(),scope="PUBLIC_RESEARCH_ONLY",decision="ABSTAIN",review="BLOCKED",executionAllowed=False,modelApproval=False)
            p.write_text(json.dumps(valid))
            self.assertEqual(decision_summary(p,now)["report_status"],"CURRENT")
            for bad in ({**valid,"decision":"BUY"},{**valid,"executionAllowed":True},{**valid,"generated":"2025-01-01T00:00:00Z"}):
                p.write_text(json.dumps(bad))
                result=decision_summary(p,now)
                self.assertEqual(result["report_status"],"UNAVAILABLE")
                self.assertEqual(result["decision"],"ABSTAIN")
                self.assertFalse(result["execution_allowed"])
