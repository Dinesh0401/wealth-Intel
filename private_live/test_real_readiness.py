import unittest
from real_readiness import readiness,GATES
class ReadinessTests(unittest.TestCase):
    def test_no_attestation_bypass(self):
        for evidence in ({},{k:True for k in GATES},{k:"true" for k in GATES}):
            r=readiness(evidence)
            self.assertFalse(r["cloud_feed_enabled"])
            self.assertFalse(r["real_recommendation_enabled"])
            self.assertEqual(r["decision"],"ABSTAIN")
        self.assertTrue(readiness({k:True for k in GATES})["attestations_complete"])
        self.assertEqual(len(readiness({})["missing"]),len(GATES))
