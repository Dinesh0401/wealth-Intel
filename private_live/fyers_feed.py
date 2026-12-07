"""Read-only FYERS V3 adapter. No order APIs and no automatic provider switching."""
import math
import threading
import time
import tempfile
from live_feed import FeedState, millis

SOURCE="FYERS V3 (personal use)"
# Provider symbols stay distinct from Upstox instrument IDs.
SYMBOLS={
    "NSE:SBIN-EQ":"NSE_EQ|FYERS:SBIN",
    "NSE:RELIANCE-EQ":"NSE_EQ|FYERS:RELIANCE",
    "NSE:TCS-EQ":"NSE_EQ|FYERS:TCS",
    "NSE:INFY-EQ":"NSE_EQ|FYERS:INFY",
    "BSE:SBIN-A":"BSE_EQ|FYERS:SBIN",
}
WATCH={key:symbol for symbol,key in SYMBOLS.items()}

class FyersState(FeedState):
    def __init__(self,clock=time.time):
        super().__init__(WATCH,clock)
        self.lock=threading.RLock()
        self.status_at=None
        self.generation=0

    def connection(self,state):
        with self.lock:
            super().connection(state)
            self.generation+=1
            self.status_at=None
            self.segments.clear()

    def status_generation(self):
        with self.lock:
            return self.generation if self.connected else None

    def update_status(self,payload,generation=None):
        # NSE cash, NORMAL session. Ambiguous/missing rows never open the gate.
        rows=payload.get("marketStatus",[]) if isinstance(payload,dict) and payload.get("code")==200 else []
        segments={}
        for exchange,segment in ((10,"NSE_EQ"),(12,"BSE_EQ")):
            matches=[r for r in rows if isinstance(r,dict) and r.get("exchange")==exchange
                     and r.get("segment")==10 and r.get("market_type")=="NORMAL"] if isinstance(rows,list) else []
            if len(matches)==1 and isinstance(matches[0].get("status"),str):
                segments[segment]=matches[0]["status"]
        with self.lock:
            if not self.connected or (generation is not None and generation!=self.generation):
                return
            self.status_at=int(self.clock()*1000)
            self.segments=segments

    def ingest_fyers(self,message):
        if not isinstance(message,dict) or message.get("type")!="sf":
            return
        key=SYMBOLS.get(message.get("symbol"))
        if key is None:
            return
        try:
            packet=millis(message["exch_feed_time"])*1000
            trade=millis(message["last_traded_time"])*1000
            # Per-symbol exchange feed timestamps can arrive out of global order.
            now=int(self.clock()*1000)
            if not 0<trade<=packet+5000 or not 0<packet<=now+5000:
                raise ValueError()
            raw=message["ltp"]
            cp=message.get("prev_close_price",0)
            if isinstance(raw,bool) or isinstance(cp,bool):
                raise ValueError()
            price,previous=float(raw),float(cp)
            if not math.isfinite(price) or not 1e-8<=price<=1e12 or not math.isfinite(previous) or not (previous==0 or 1e-8<=previous<=1e12):
                raise ValueError()
            with self.lock:
                if not self.connected:
                    return
                old=self.quotes.get(key)
                if old and (trade<old["trade_ms"] or packet<old["packet_ms"]):
                    self.rejected+=1
                    return
                if old and trade==old["trade_ms"]:
                    return
                self.quotes[key]={"key":key,"name":self.keys[key],"price":price,
                                  "previous":previous or None,
                                  "change_pct":100*(price/previous-1) if previous else None,
                                  "trade_ms":trade,"packet_ms":packet,"received_ms":now,
                                  "kind":"live_feed" if old else "initial_feed"}
        except (ValueError,TypeError,KeyError,OverflowError):
            with self.lock:
                self.rejected+=1

    def snapshot(self):
        with self.lock:
            result=super().snapshot()
            result["source"]=SOURCE
            fresh=self.status_at is not None and 0<=result["as_of_ms"]-self.status_at<=90000
            if not fresh:
                for row in result["quotes"]:
                    row["market_status"]="UNKNOWN"
                    if row["status"] in ("LIVE_TICK","INITIAL_SNAPSHOT","SESSION_NOT_OPEN"):
                        row["status"]="SESSION_UNKNOWN"
            return result


def connect_fyers(state,client_id,token,stop):
    """Official SDK only. Tokens supplied locally and never included in diagnostics."""
    from fyers_apiv3 import fyersModel
    from fyers_apiv3.FyersWebsocket import data_ws
    with tempfile.TemporaryDirectory(prefix="wealthintel-fyers-") as log_dir:
        rest=fyersModel.FyersModel(client_id=client_id,token=token,is_async=False,log_path=log_dir)
        try:
            response=rest.market_status()
            if not isinstance(response,dict) or response.get("code")!=200:
                state.connection("FYERS_AUTH_OR_STATUS_UNAVAILABLE")
                return
        except Exception:
            state.connection("FYERS_AUTH_OR_STATUS_UNAVAILABLE")
            return
        state.connection("CONNECTING")
        def opened():
            state.connection("CONNECTED")
            socket.subscribe(symbols=list(SYMBOLS),data_type="SymbolUpdate")
            socket.keep_running()
        def closed(*_):
            state.connection("DISCONNECTED")
        def failed(*_):
            state.connection("FYERS_FEED_ERROR")
        socket=data_ws.FyersDataSocket(access_token=client_id+":"+token,log_path=log_dir,
                    litemode=False,write_to_file=False,reconnect=True,reconnect_retry=5,
                    on_connect=opened,on_close=closed,on_error=failed,on_message=state.ingest_fyers)
        def poll():
            while not stop.is_set():
                generation=state.status_generation()
                if generation is not None:
                    try:
                        state.update_status(rest.market_status(),generation)
                    except Exception:
                        state.update_status({},generation)
                if stop.wait(30):
                    break
        monitor=threading.Thread(target=poll,daemon=True)
        monitor.start()
        try:
            socket.connect()
            # SDK may start a worker and return, so keep the adapter alive.
            stop.wait()
        finally:
            stop.set()
            try:
                socket.close_connection()
            except Exception:
                pass
            state.connection("STOPPED")
