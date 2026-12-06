import hashlib
import io
import json
import urllib.parse
import unittest
from fyers_auth import AuthError,REDIRECT,LOGIN,TOKEN,login_url,parse_callback,exchange

APP="EXAMPLE123-100"
STATE="a"*43

class FakeResponse:
    def __init__(self,payload):
        self.payload=payload
        self.request=None
    def open(self,request,timeout):
        self.request=request
        return io.BytesIO(json.dumps(self.payload).encode())

class AuthTests(unittest.TestCase):
    def callback(self,**overrides):
        return REDIRECT+"?"+urllib.parse.urlencode({"state":STATE,"auth_code":"fixture-code",**overrides})
    def test_login(self):
        url=urllib.parse.urlsplit(login_url(APP,STATE))
        self.assertEqual(url.scheme+"://"+url.netloc+url.path,LOGIN)
        self.assertEqual(urllib.parse.parse_qs(url.query)["redirect_uri"],[REDIRECT])
        self.assertEqual(urllib.parse.parse_qs(url.query)["state"],[STATE])
    def test_callback(self):
        self.assertEqual(parse_callback(self.callback(),STATE),"fixture-code")
    def test_wrong_state_and_duplicate(self):
        for callback in (self.callback(state="b"*43),self.callback()+"&state="+STATE):
            with self.assertRaisesRegex(AuthError,"STATE_MISMATCH"):
                parse_callback(callback,STATE)
    def test_wrong_origin_and_duplicate_code(self):
        for callback in (self.callback().replace("trade.fyers.in","example.com"),self.callback()+"&auth_code=other",self.callback()+"#fragment"):
            with self.assertRaisesRegex(AuthError,"INVALID_CALLBACK"):
                parse_callback(callback,STATE)
    def test_exchange(self):
        fake=FakeResponse({"s":"ok","code":200,"access_token":"fixture-token"})
        self.assertEqual(exchange(APP,"fixture-secret","fixture-code",fake),"fixture-token")
        self.assertEqual(fake.request.full_url,TOKEN)
        self.assertEqual(json.loads(fake.request.data),{"grant_type":"authorization_code","appIdHash":hashlib.sha256((APP+":fixture-secret").encode()).hexdigest(),"code":"fixture-code"})
        self.assertNotIn(b"fixture-secret",fake.request.data)
    def test_provider_error_redacted(self):
        fake=FakeResponse({"s":"error","code":-8,"message":"sensitive fixture"})
        with self.assertRaisesRegex(AuthError,"^TOKEN_NOT_ISSUED$"):
            exchange(APP,"fixture-secret","fixture-code",fake)
