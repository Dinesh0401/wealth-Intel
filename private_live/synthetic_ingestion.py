"""Offline synthetic tick ingestion rehearsal. Never contacts a broker."""
import argparse
import json
import sqlite3
from live_feed import FeedState

KEYS = {"NSE_EQ|SYNTHETIC": "SIMULATED NSE", "BSE_EQ|SYNTHETIC": "SIMULATED BSE"}

def replay(db, count=60, start_ms=1770000000000):
    if not 1 <= count <= 10000 or start_ms <= 0:
        raise ValueError("Invalid replay bounds")
    now = [start_ms]
    state = FeedState(KEYS, clock=lambda: now[0] / 1000)
    state.connection("CONNECTED")
    state.ingest({"type":"market_info","currentTs":start_ms,
                  "marketInfo":{"segmentStatus":{"NSE_EQ":"NORMAL_OPEN","BSE_EQ":"NORMAL_OPEN"}}})
    db.execute("""CREATE TABLE IF NOT EXISTS synthetic_ticks (
        instrument TEXT NOT NULL, trade_ms INTEGER NOT NULL,
        price REAL NOT NULL CHECK(price > 0),
        source TEXT NOT NULL CHECK(source = 'SYNTHETIC_ONLY'),
        PRIMARY KEY(instrument, trade_ms))""")
    inserted = 0
    for i in range(count):
        now[0] = start_ms + i * 1000
        feeds = {key: {"ltpc":{"ltp":100+j*10+((now[0]//1000)%1000)/100,"cp":100+j*10,"ltt":now[0]}}
                 for j,key in enumerate(KEYS)}
        state.ingest({"type":"initial_feed" if i==0 else "live_feed",
                      "currentTs":now[0],"feeds":feeds})
        for row in state.snapshot()["quotes"]:
            if row["status"] not in ("LIVE_TICK","INITIAL_SNAPSHOT"):
                raise RuntimeError("Unexpected fixture status")
            cursor = db.execute("INSERT OR IGNORE INTO synthetic_ticks VALUES(?,?,?,?)",
                       (row["key"],row["trade_ms"],row["price"],"SYNTHETIC_ONLY"))
            inserted += cursor.rowcount
    total=db.execute("SELECT count(*) FROM synthetic_ticks").fetchone()[0]
    db.commit()
    return {"source":"SYNTHETIC_ONLY","inserted":inserted,
            "total":total,"rejected":state.snapshot()["rejected"]}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",default=":memory:")
    parser.add_argument("--count",type=int,default=60)
    args=parser.parse_args()
    with sqlite3.connect(args.db) as db:
        print(json.dumps(replay(db,args.count)))

if __name__=="__main__":
    main()
