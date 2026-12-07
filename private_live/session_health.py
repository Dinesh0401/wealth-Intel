"""Redacted, in-memory evidence of session health; no quotes or persistence."""

SOURCES={"FYERS V3 (personal use)","Upstox V3 LTPC (personal use)"}
CONNECTIONS={"WAITING_FOR_CONNECTION","CONNECTING","CONNECTED","DISCONNECTED",
             "RECONNECTING","FEED_ERROR","FYERS_FEED_ERROR","STOPPED",
             "STARTUP_FAILED","RECONNECT_STOPPED","FYERS_AUTH_OR_STATUS_UNAVAILABLE"}
STATUSES={"LIVE_TICK","INITIAL_SNAPSHOT","STALE_LAST_TRADE","SESSION_UNKNOWN",
          "SESSION_NOT_OPEN","AWAITING_TICK","DISCONNECTED"}
MARKETS={"OPEN","NORMAL_OPEN","CLOSED","NORMAL_CLOSE","UNKNOWN"}

def sanitized_health(snapshot):
    """Only allowlisted metadata. Never expose prices, names, tokens or raw errors."""
    now=snapshot["as_of_ms"]
    exchanges={}
    for row in snapshot["quotes"]:
        segment=row["key"].split("|",1)[0]
        exchange=segment.split("_",1)[0]
        if exchange not in ("NSE","BSE"):
            continue
        status=row.get("status")
        market=row.get("market_status")
        trade=row.get("trade_ms")
        age=now-trade if type(trade) is int else None
        entry=exchanges.setdefault(exchange,{"instruments":0,"live":0,"statuses":{},
                                              "latest_live_trade_ms":None,"markets":{}})
        entry["instruments"]+=1
        label=status if status in STATUSES else "UNKNOWN"
        session=market if market in MARKETS else "UNKNOWN"
        entry["statuses"][label]=entry["statuses"].get(label,0)+1
        entry["markets"][session]=entry["markets"].get(session,0)+1
        if (snapshot.get("connection")=="CONNECTED" and label=="LIVE_TICK"
                and session in ("OPEN","NORMAL_OPEN") and age is not None and 0<=age<=30000):
            entry["live"]+=1
            entry["latest_live_trade_ms"]=max(entry["latest_live_trade_ms"] or 0,trade)
    source=snapshot.get("source")
    connection=snapshot.get("connection")
    return {"schema":1,"source":source if source in SOURCES else "UNKNOWN",
            "connection":connection if connection in CONNECTIONS else "UNKNOWN",
            "as_of_ms":now,"rejected":snapshot["rejected"],"exchanges":exchanges,
            "archive_enabled":False if source=="FYERS V3 (personal use)" else None,
            "scope":"redacted session metadata only; no quote values"}

def compare_health(first,second):
    """Two observations establish advancement, not uninterrupted capture."""
    result={}
    valid=(first.get("source")==second.get("source")=="FYERS V3 (personal use)"
           and first.get("connection")==second.get("connection")=="CONNECTED"
           and 1000<=second["as_of_ms"]-first["as_of_ms"]<=120000)
    for exchange in ("NSE","BSE"):
        a=first["exchanges"].get(exchange,{})
        b=second["exchanges"].get(exchange,{})
        t1,t2=a.get("latest_live_trade_ms"),b.get("latest_live_trade_ms")
        result[exchange]=bool(valid and a.get("live",0)>0 and b.get("live",0)>0
                              and type(t1) is int and type(t2) is int and t2>t1)
    return {"advanced":result,"both_exchanges_advanced":all(result.values()),
            "scope":"two sampled observations; not proof of uninterrupted streaming"}
