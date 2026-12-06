"""Owner-operated, local-only sampled market observations. No export or upload."""
import math
import os
import sqlite3
from pathlib import Path

SOURCE="Upstox V3 LTPC (personal use)"
REPO=Path(__file__).resolve().parents[1]
SCHEMA="""CREATE TABLE IF NOT EXISTS observations (
 instrument TEXT NOT NULL,
 trade_ms INTEGER NOT NULL,
 received_ms INTEGER NOT NULL,
 sampled_ms INTEGER NOT NULL,
 price REAL NOT NULL CHECK(price>0),
 source TEXT NOT NULL CHECK(source='UPSTOX_PRIVATE'),
 PRIMARY KEY(instrument,trade_ms)
)"""

def open_archive(directory):
    directory=Path(directory).expanduser().resolve()
    if directory==REPO or REPO in directory.parents:
        raise ValueError("Archive must be outside the repository")
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    if os.name=="posix" and (directory.stat().st_uid!=os.getuid() or directory.stat().st_mode&0o077):
        raise ValueError("Archive directory must be owner-only (chmod 700)")
    path=directory/"observations.sqlite3"
    flags=os.O_CREAT|os.O_RDWR|getattr(os,"O_NOFOLLOW",0)
    fd=os.open(path,flags,0o600)
    try:
        st=os.fstat(fd)
        if os.name=="posix" and (st.st_uid!=os.getuid() or st.st_mode&0o077):
            raise ValueError("Archive file must be owner-only")
    finally:
        os.close(fd)
    db=sqlite3.connect(path,timeout=5)
    try:
        db.execute(SCHEMA)
        db.commit()
        return db
    except BaseException:
        db.close()
        raise

def record_snapshot(db,snapshot,keys):
    if snapshot.get("source")!=SOURCE or snapshot.get("connection")!="CONNECTED":
        return 0
    sampled=snapshot.get("as_of_ms")
    if type(sampled) is not int or sampled<=0:
        return 0
    rows=[]
    for q in snapshot.get("quotes",[]):
        if q.get("status")!="LIVE_TICK" or q.get("key") not in keys:
            continue
        trade,received,price=q.get("trade_ms"),q.get("received_ms"),q.get("price")
        if type(trade) is not int or type(received) is not int or not 0<trade<=received+5000 or not 0<received<=sampled:
            continue
        if sampled-trade>30000 or sampled-received>30000:
            continue
        if type(price) not in (float,int) or not math.isfinite(price) or not 1e-8<=price<=1e12:
            continue
        rows.append((q["key"],trade,received,sampled,price,"UPSTOX_PRIVATE"))
    with db:
        before=db.total_changes
        db.executemany("INSERT OR IGNORE INTO observations VALUES(?,?,?,?,?,?)",rows)
        return db.total_changes-before
