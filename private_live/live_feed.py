"""Personal, read-only Upstox V3 stream. Never publish the feed."""
import json
import math
import threading
import time

WATCH = {"NSE_INDEX|Nifty 50": "NIFTY 50", "NSE_INDEX|Nifty Bank": "BANK NIFTY",
         "NSE_EQ|INE002A01018": "RELIANCE", "NSE_EQ|INE467B01029": "TCS",
         "NSE_EQ|INE009A01021": "INFY", "NSE_EQ|INE062A01020": "SBIN",
         "BSE_EQ|INE002A01018": "RELIANCE (BSE)", "BSE_EQ|INE467B01029": "TCS (BSE)"}

def millis(value):
    if type(value) is int:
        return value
    if isinstance(value,str) and value.isascii() and value.isdecimal() and len(value)<=16:
        return int(value)
    raise ValueError("Invalid timestamp")

class FeedState:
    def __init__(self, keys=WATCH, clock=time.time):
        self.keys = dict(keys)
        self.clock = clock
        self.lock = threading.Lock()
        self.connected = False
        self.state = "WAITING_FOR_CONNECTION"
        self.quotes = {}
        self.segments = {}
        self.last_packet = None
        self.rejected = 0

    def connection(self, state):
        with self.lock:
            self.connected = state == "CONNECTED"
            self.state = state
            if self.connected:
                self.last_packet = None
                self.quotes.clear()
                self.segments.clear()

    def ingest(self, message):
        now = int(self.clock() * 1000)
        try:
            data = json.loads(message) if isinstance(message, (str, bytes)) else message
            if not isinstance(data, dict):
                raise ValueError()
            kind = data.get("type")
            if kind not in ("initial_feed", "live_feed", "market_info"):
                raise ValueError()
            packet = millis(data["currentTs"])
            if packet <= 0 or packet > now + 5000:
                raise ValueError()
        except (ValueError, TypeError, KeyError, OverflowError):
            with self.lock:
                self.rejected += 1
            return
        with self.lock:
            if not self.connected:
                return
            if self.last_packet is not None and packet < self.last_packet:
                self.rejected += 1
                return
            self.last_packet = packet
            if kind == "market_info":
                info = data.get("marketInfo", {})
                status = info.get("segmentStatus", {}) if isinstance(info, dict) else {}
                if isinstance(status, dict):
                    self.segments.update({k:v for k,v in status.items() if k in ("NSE_EQ","NSE_INDEX","BSE_EQ","BSE_INDEX") and isinstance(v,str)})
                return
            feeds = data.get("feeds", {})
            if not isinstance(feeds, dict):
                self.rejected += 1
                return
            for key, feed in feeds.items():
                if key not in self.keys:
                    continue
                try:
                    q = feed["ltpc"]
                    if isinstance(q["ltp"],bool) or isinstance(q.get("cp"),bool):
                        raise ValueError()
                    price, previous, traded = float(q["ltp"]), float(q.get("cp", 0)), millis(q["ltt"])
                    if not math.isfinite(price) or not 1e-8 <= price <= 1e12 or not math.isfinite(previous) or not (previous == 0 or 1e-8 <= previous <= 1e12) or not 0 < traded <= packet + 5000:
                        raise ValueError()
                    old = self.quotes.get(key)
                    if old and traded < old["trade_ms"]:
                        raise ValueError()
                    # A repeated trade timestamp does not prove a new market trade.
                    if old and traded == old["trade_ms"]:
                        continue
                    self.quotes[key] = {"key":key,"name":self.keys[key],"price":price,
                        "previous":previous or None,"change_pct":100*(price/previous-1) if previous else None,
                        "trade_ms":traded,"packet_ms":packet,"received_ms":now,"kind":kind if old else "initial_feed"}
                except (ValueError, TypeError, KeyError, OverflowError):
                    self.rejected += 1

    def snapshot(self):
        now = int(self.clock()*1000)
        with self.lock:
            rows = []
            for key,name in self.keys.items():
                row = dict(self.quotes.get(key, {"key":key,"name":name}))
                segment = key.split("|",1)[0]
                # Index session may follow NSE_EQ if no separate index status exists.
                market = self.segments.get(segment, self.segments.get(segment.replace("_INDEX","_EQ")) if segment in ("NSE_INDEX","BSE_INDEX") else None)
                row["market_status"] = market or "UNKNOWN"
                if not self.connected:
                    status = "DISCONNECTED"
                elif "trade_ms" not in row:
                    status = "AWAITING_TICK"
                elif market and market not in ("NORMAL_OPEN", "OPEN"):
                    status = "SESSION_NOT_OPEN"
                elif now-row["trade_ms"]>30000 or now-row["packet_ms"]>30000 or now-row["received_ms"]>30000:
                    status = "STALE_LAST_TRADE"
                elif market not in ("NORMAL_OPEN","OPEN"):
                    status = "SESSION_UNKNOWN"
                elif row["kind"] != "live_feed":
                    status = "INITIAL_SNAPSHOT"
                else:
                    status = "LIVE_TICK"
                row["status"]=status
                rows.append(row)
            return {"connection":self.state,"source":"Upstox V3 LTPC (personal use)",
                    "as_of_ms":now,"rejected":self.rejected,"quotes":rows}

def connect(state, token, stop=None):
    """Connect to a one-use authorized socket with TLS certificate verification."""
    import ssl
    import uuid
    import websocket
    from google.protobuf.json_format import MessageToDict
    from upstox_client.feeder.proto.MarketDataFeedV3_pb2 import FeedResponse
    from smoke_upstox import authorized_uri, SafeFailure
    stop = stop or threading.Event()
    for attempt in range(6):
        if stop.is_set():
            state.connection("STOPPED")
            return
        sock = None
        try:
            state.connection("CONNECTING" if attempt == 0 else "RECONNECTING")
            uri = authorized_uri(token)
            sock = websocket.create_connection(uri, timeout=30, redirect_limit=0,
                sslopt={"cert_reqs": ssl.CERT_REQUIRED, "check_hostname": True})
            state.connection("CONNECTED")
            request = {"guid": str(uuid.uuid4()), "method": "sub",
                       "data": {"mode": "ltpc", "instrumentKeys": list(state.keys)}}
            sock.send_binary(json.dumps(request).encode())
            while not stop.is_set():
                frame = sock.recv()
                if not frame:
                    raise ConnectionError()
                if isinstance(frame, bytes):
                    state.ingest(MessageToDict(FeedResponse.FromString(frame)))
        except SafeFailure as exc:
            state.connection(str(exc))
            return
        except Exception:
            state.connection("FEED_ERROR")
        finally:
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
        if stop.is_set():
            state.connection("STOPPED")
            return
        if attempt < 5 and stop.wait(min(60,5 * 2**attempt)):
            state.connection("STOPPED")
            return
    state.connection("RECONNECT_STOPPED")
