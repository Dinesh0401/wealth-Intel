"""Read-only authorization and WebSocket smoke test. Never log response data."""
import argparse
import getpass
import json
import math
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

AUTH_URL = "https://api.upstox.com/v3/feed/market-data-feed/authorize"
KEY = "NSE_INDEX|Nifty 50"

class SafeFailure(Exception):
    """Only predefined public diagnostics."""

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def safe_http_detail(exc):
    """Return fixed diagnostic labels only; never echo a response body."""
    try:
        body = exc.read(16384)
        if not body:
            return "DETAIL_UNAVAILABLE"
        try:
            data = json.loads(body)
        except (ValueError, TypeError):
            lower = body.lower()
            if b"cloudflare" in lower:
                return "DETAIL_CLOUDFLARE_1010" if b"1010" in lower else "DETAIL_CLOUDFLARE"
            if b"<html" in lower or b"<!doctype html" in lower:
                return "DETAIL_HTML_BLOCK"
            return "DETAIL_NON_JSON"
        known = {"UDAPI100050", "UDAPI100067", "UDAPI100073", "UDAPI100016",
                 "UDAPI10000", "UDAPI100015", "UDAPI10005", "UDAPI100500"}
        if isinstance(data, dict):
            for item in data.get("errors", []) or []:
                if not isinstance(item, dict):
                    continue
                for key in ("errorCode", "error_code", "code"):
                    code = item.get(key)
                    if isinstance(code, str) and code in known:
                        return "DETAIL_" + code
        return "DETAIL_JSON_OTHER"
    except Exception:
        return "DETAIL_UNAVAILABLE"

def authorized_uri(token, opener=None):
    if not token or "\n" in token or "\r" in token:
        raise SafeFailure("SECRET_MISSING_OR_INVALID")
    opener = opener or urllib.request.build_opener(
        NoRedirect(), urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    req = urllib.request.Request(AUTH_URL, headers={
        "Authorization": "Bearer " + token, "Accept": "application/json"}, method="GET")
    try:
        with opener.open(req, timeout=15) as response:
            payload = json.loads(response.read(65536))
    except urllib.error.HTTPError as exc:
        raise SafeFailure("AUTH_HTTP_" + str(exc.code) + " " + safe_http_detail(exc)) from None
    except Exception:
        raise SafeFailure("AUTH_NETWORK_OR_RESPONSE_FAILURE") from None
    try:
        uri = payload["data"]["authorized_redirect_uri"]
        u = urllib.parse.urlsplit(uri)
        host = u.hostname or ""
        if payload["status"] != "success" or u.scheme != "wss" or not (host == "upstox.com" or host.endswith(".upstox.com")) or u.username or u.password or u.port not in (None, 443):
            raise ValueError()
    except Exception:
        raise SafeFailure("AUTH_RESPONSE_INVALID") from None
    return uri

def classify(packet):
    if not isinstance(packet, dict):
        return None
    if packet.get("type") == "market_info":
        return "MARKET_STATUS_RECEIVED"
    try:
        q = packet["feeds"][KEY]["ltpc"]
        price = float(q["ltp"])
        timestamp = int(q["ltt"])
        server_timestamp = int(packet["currentTs"])
        if not math.isfinite(price) or price <= 0 or not 0 < timestamp <= server_timestamp + 5000:
            return None
        if server_timestamp > int(time.time()*1000)+5000:
            return None
        return "VALID_MARKET_SNAPSHOT_RECEIVED"
    except (KeyError, ValueError, TypeError, OverflowError):
        return None

def quote_probe(token, opener=None):
    """A separate read-only endpoint diagnostic; never prints prices or response bodies."""
    if not token or "\n" in token or "\r" in token:
        return "QUOTE_SECRET_MISSING"
    opener = opener or urllib.request.build_opener(
        NoRedirect(), urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    url = "https://api.upstox.com/v3/market-quote/ltp?" + urllib.parse.urlencode({"instrument_key": KEY})
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token,
        "Accept": "application/json"}, method="GET")
    try:
        with opener.open(req, timeout=15) as response:
            payload = json.loads(response.read(65536))
        if payload.get("status") != "success" or not isinstance(payload.get("data"), dict):
            return "QUOTE_RESPONSE_INVALID"
        for item in payload["data"].values():
            if item.get("instrument_token") == KEY and math.isfinite(float(item["last_price"])) and float(item["last_price"]) > 0:
                return "QUOTE_AUTHORIZATION_ACCEPTED"
        return "QUOTE_RESPONSE_INVALID"
    except urllib.error.HTTPError as exc:
        return "QUOTE_HTTP_" + str(exc.code) + " " + safe_http_detail(exc)
    except Exception:
        return "QUOTE_NETWORK_OR_RESPONSE_FAILURE"

def run(token=None):
    if token is None:
        token = os.environ.pop("UPSTOX_ANALYTICS_TOKEN", "").strip()
    try:
        uri = authorized_uri(token)
    except SafeFailure as exc:
        print(str(exc), flush=True)
        if str(exc).split()[0] in ("AUTH_HTTP_401", "AUTH_HTTP_403"):
            print(quote_probe(token), flush=True)
        return 1
    finally:
        del token
    print("AUTHORIZATION_ACCEPTED", flush=True)
    try:
        import websocket
        from google.protobuf.json_format import MessageToDict
        from upstox_client.feeder.proto.MarketDataFeedV3_pb2 import FeedResponse
    except Exception:
        print("DECODER_DEPENDENCY_UNAVAILABLE", flush=True)
        return 1
    sock = None
    status_seen = snapshot_seen = False
    try:
        sock = websocket.create_connection(uri, timeout=8, redirect_limit=0,
            sslopt={"cert_reqs": ssl.CERT_REQUIRED, "check_hostname": True})
        print("WEBSOCKET_CONNECTED", flush=True)
        request = {"guid": str(uuid.uuid4()), "method": "sub",
                   "data": {"mode": "ltpc", "instrumentKeys": [KEY]}}
        sock.send_binary(json.dumps(request).encode())
        deadline = time.monotonic()+35
        while time.monotonic()<deadline:
            try:
                frame = sock.recv()
            except websocket.WebSocketTimeoutException:
                continue
            if not isinstance(frame, bytes):
                continue
            packet = MessageToDict(FeedResponse.FromString(frame))
            result = classify(packet)
            if result == "MARKET_STATUS_RECEIVED" and not status_seen:
                status_seen = True
                print(result, flush=True)
            if result == "VALID_MARKET_SNAPSHOT_RECEIVED":
                snapshot_seen = True
                print(result, flush=True)
                break
        if not snapshot_seen:
            print("NO_VALID_SNAPSHOT_WITHIN_TEST_WINDOW", flush=True)
            return 1
        print("PASS_READ_ONLY_STREAM", flush=True)
        return 0
    except Exception:
        print("WEBSOCKET_OR_DECODER_FAILURE", flush=True)
        return 1
    finally:
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description="Private read-only diagnostic; never prints token, URI or price")
    parser.add_argument("--local",action="store_true",help="Enter the token in a hidden prompt on your trusted device")
    args=parser.parse_args()
    raise SystemExit(run(getpass.getpass("Analytics Token: ").strip() if args.local else None))
