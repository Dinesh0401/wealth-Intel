"""Continuous synthetic ingestion rehearsal, never a live broker feed."""
import argparse
import json
import sqlite3
import threading
from synthetic_ingestion import replay

START_MS = 1770000000000

def ingest_next(db, count=10):
    """Serialize writers and resume from the last committed synthetic tick."""
    if db.in_transaction:
        raise ValueError("Scheduler requires a clean connection")
    if not 1 <= count <= 10000:
        raise ValueError("Invalid batch size")
    db.execute("BEGIN IMMEDIATE")
    try:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='synthetic_ticks'").fetchone()
        latest = db.execute("SELECT MAX(trade_ms) FROM synthetic_ticks").fetchone()[0] if exists else None
        start = START_MS if latest is None else latest + 1000
        return replay(db, count, start_ms=start)
    except BaseException:
        db.rollback()
        raise

def run(db, *, count=10, interval=10, cycles=None, stop=None, emit=print):
    """Run until stopped or the bounded cycle count is reached."""
    if not 1 <= interval <= 3600 or (cycles is not None and not 1 <= cycles <= 10000):
        raise ValueError("Invalid scheduler bounds")
    stop = threading.Event() if stop is None else stop
    completed = 0
    while not stop.is_set():
        result = ingest_next(db, count)
        emit(json.dumps(result))
        completed += 1
        if cycles is not None and completed >= cycles:
            break
        stop.wait(interval)
    return completed

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True)
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--interval", type=int, default=10)
    parser.add_argument("--cycles", type=int)
    args = parser.parse_args()
    if args.db == ":memory:":
        parser.error("Use a dedicated synthetic database file")
    db = sqlite3.connect(args.db, timeout=30)
    try:
        run(db, count=args.count, interval=args.interval, cycles=args.cycles)
    except KeyboardInterrupt:
        pass
    finally:
        db.close()

if __name__ == "__main__":
    main()
