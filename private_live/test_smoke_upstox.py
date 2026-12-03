import io
import json
import time
import unittest
from smoke_upstox import authorized_uri, classify, SafeFailure, KEY, quote_probe, safe_http_detail
class Response(io.BytesIO):
    pass
class Fake:
    def __init__(self,uri): self.uri=uri
    def open(self,req,timeout):
        assert req.full_url=="https://api.upstox.com/v3/feed/market-data-feed/authorize"
        assert req.get_header("Authorization")=="Bearer fake"
        return Response(json.dumps({"status":"success","data":{"authorized_redirect_uri":self.uri}}).encode())
class SmokeTests(unittest.TestCase):
    def test_valid_host(self):
        self.assertEqual(authorized_uri("fake",Fake("wss://feed.upstox.com/path?code=one")),"wss://feed.upstox.com/path?code=one")
    def test_reject_bad_host(self):
        for u in ["wss://upstox.com.evil.example/path","ws://feed.upstox.com/","wss://user@feed.upstox.com/","wss://feed.upstox.com:444/"]:
            with self.assertRaises(SafeFailure): authorized_uri("fake",Fake(u))
    def test_no_secret(self):
        with self.assertRaises(SafeFailure): authorized_uri("",Fake(""))
    def test_status_only(self):
        self.assertEqual(classify({"type":"market_info"}),"MARKET_STATUS_RECEIVED")
    def test_valid_snapshot(self):
        now=int(time.time()*1000)
        self.assertEqual(classify({"currentTs":now,"feeds":{KEY:{"ltpc":{"ltp":100,"ltt":now}}}}),"VALID_MARKET_SNAPSHOT_RECEIVED")
    def test_invalid_snapshot(self):
        self.assertIsNone(classify({"currentTs":1,"feeds":{KEY:{"ltpc":{"ltp":"NaN","ltt":1}}}}))

class QuoteProbeTests(unittest.TestCase):
    def test_quote_success(self):
        class FakeQuote:
            def open(self, req, timeout):
                assert req.full_url.startswith("https://api.upstox.com/v3/market-quote/ltp?")
                assert req.get_header("Authorization")=="Bearer fake"
                return Response(json.dumps({"status":"success","data":{"Nifty":{"instrument_token":KEY,"last_price":100}}}).encode())
        self.assertEqual(quote_probe("fake",FakeQuote()),"QUOTE_AUTHORIZATION_ACCEPTED")
    def test_quote_no_secret(self):
        self.assertEqual(quote_probe(""),"QUOTE_SECRET_MISSING")
    def test_quote_forbidden(self):
        import urllib.error
        class Forbidden:
            def open(self, req, timeout):
                raise urllib.error.HTTPError(req.full_url,403,"Forbidden",None,None)
        self.assertEqual(quote_probe("fake",Forbidden()),"QUOTE_HTTP_403 DETAIL_UNAVAILABLE")

class SafeDetailTests(unittest.TestCase):
    def test_known_api_code_only(self):
        import urllib.error
        body=Response(b'{"errors":[{"errorCode":"UDAPI100067","message":"private body"}]}')
        exc=urllib.error.HTTPError("https://api.upstox.com/",403,"Forbidden",None,body)
        self.assertEqual(safe_http_detail(exc),"DETAIL_UDAPI100067")
    def test_unknown_code_is_not_echoed(self):
        import urllib.error
        body=Response(b'{"errors":[{"errorCode":"private-secret"}]}')
        exc=urllib.error.HTTPError("https://api.upstox.com/",403,"Forbidden",None,body)
        self.assertEqual(safe_http_detail(exc),"DETAIL_JSON_OTHER")
    def test_cloudflare(self):
        import urllib.error
        body=Response(b"<html>Cloudflare Error 1010</html>")
        exc=urllib.error.HTTPError("https://api.upstox.com/",403,"Forbidden",None,body)
        self.assertEqual(safe_http_detail(exc),"DETAIL_CLOUDFLARE_1010")
