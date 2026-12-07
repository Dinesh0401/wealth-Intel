import unittest
import tempfile
import json
import base64
from pathlib import Path
from cloud_pairing import Pairing,mac,PATH,load_key,research_summary

class PairingTests(unittest.TestCase):
    def setUp(self):
        self.now=10000
        self.key=b"x"*32
        self.p=Pairing(self.key,lambda:self.now)
    def headers(self,nonce="1"*32,stamp="10000",epoch=None):
        epoch=epoch or self.p.epoch
        msg=f"wi-v1\nGET\n{PATH}\n{epoch}\n{stamp}\n{nonce}".encode()
        return {"X-WI-Epoch":epoch,"X-WI-Time":stamp,"X-WI-Nonce":nonce,"X-WI-Signature":mac(self.key,msg)}
    def test_replay_expiry_and_bad_signature(self):
        h=self.headers()
        self.assertEqual(self.p.verify(h),"1"*32)
        self.assertIsNone(self.p.verify(h))
        self.assertIsNone(self.p.verify(self.headers("2"*32,"9900")))
        self.assertIsNone(self.p.verify({**self.headers("3"*32),"X-WI-Signature":"0"*64}))
        self.assertIsNone(self.p.verify(self.headers("4"*32,epoch="0"*32)))
    def test_response_bound_to_request(self):
        payload={"source":"SYNTHETIC_ONLY"}
        envelope=self.p.envelope("1"*32,payload)
        raw=base64.b64decode(envelope["payload"])
        prefix=f"wi-v1-response\n{self.p.epoch}\n".encode()
        self.assertEqual(envelope["signature"],mac(self.key,prefix+b"1"*32+b"\n"+raw))
        self.assertNotEqual(envelope["signature"],mac(self.key,prefix+b"2"*32+b"\n"+raw))
    def test_key_file_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"pairing.key"
            self.assertIsNone(load_key(p))
            p.write_text("ab"*32)
            p.chmod(0o644)
            self.assertIsNone(load_key(p))
            p.chmod(0o600)
            self.assertEqual(load_key(p),bytes.fromhex("ab"*32))
    def test_research_missing_is_not_success(self):
        self.assertEqual(research_summary("/nonexistent")["status"],"UNAVAILABLE")
