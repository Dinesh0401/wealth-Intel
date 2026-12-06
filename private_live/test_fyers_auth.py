import urllib.parse
import unittest
from fyers_auth import AuthError,REDIRECT,LOGIN,TOKEN,login_url,parse_callback,exchange

APP="EXAMPLE123-100"
STATE="a"*43

class FakeSession:
    def __init__(self,payload,kwargs):
        self.payload=payload
        self.kwargs=kwargs
        self.code=None
    def set_token(self,code):
        self.code=code
    def generate_token(self):
        return self.payload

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
        sessions=[]
        def factory(**kwargs):
            session=FakeSession({"s":"ok","code":200,"access_token":"fixture-token"},kwargs)
            sessions.append(session)
            return session
        self.assertEqual(exchange(APP,"fixture-secret","fixture-code",factory),"fixture-token")
        self.assertEqual(sessions[0].kwargs,{"client_id":APP,"secret_key":"fixture-secret","redirect_uri":REDIRECT,"response_type":"code","grant_type":"authorization_code"})
        self.assertEqual(sessions[0].code,"fixture-code")
    def test_provider_error_redacted(self):
        def factory(**kwargs):
            return FakeSession({"s":"error","code":-8,"message":"sensitive fixture"},kwargs)
        with self.assertRaisesRegex(AuthError,"^TOKEN_NOT_ISSUED_CODE_-8$"):
            exchange(APP,"fixture-secret","fixture-code",factory)
    def test_sdk_exception_redacted(self):
        def factory(**kwargs):
            raise RuntimeError("secret fixture")
        with self.assertRaisesRegex(AuthError,"^FYERS_SDK_TOKEN_REQUEST_FAILED$"):
            exchange(APP,"fixture-secret","fixture-code",factory)
