"""Read-only operational quality checks. No raw payloads or personal records."""
from wealthintel.shared.domain import utc
class MarketQuality:
    def __init__(self,db):self.db=db
    def snapshot(self,as_of):
        cutoff=utc(as_of)
        with self.db.reference() as c:
            rows=c.execute("""SELECT s.source_key,s.instrument_id,p.rights_status,p.freshness_days,
                max(o.exchange_date) FILTER(WHERE o.available_at<=%s AND o.retrieved_at<=%s) AS latest_day
                FROM ingestion_schedules s JOIN sources p ON p.source_key=s.source_key
                LEFT JOIN observations o ON o.instrument_id=s.instrument_id AND o.source_key=s.source_key AND o.kind='nav'
                WHERE s.enabled GROUP BY s.source_key,s.instrument_id,p.rights_status,p.freshness_days
                ORDER BY s.source_key,s.instrument_id""",(cutoff,cutoff)).fetchall()
            day=c.execute("SELECT (%s::timestamptz AT TIME ZONE 'Asia/Kolkata')::date AS day",(cutoff,)).fetchone()["day"]
            counts={"current":0,"stale":0,"missing":0,"blocked":0}
            for r in rows:
                status="blocked" if r["rights_status"]!="approved" else "missing" if r["latest_day"] is None else "stale" if (day-r["latest_day"]).days>r["freshness_days"] else "current"
                counts[status]+=1
            # Compare committed ledger counts with actual immutable rows.
            mismatches=c.execute("""SELECT count(*) AS n FROM (
              SELECT r.id FROM ingestion_runs r LEFT JOIN observations o ON o.ingestion_id=r.id
              GROUP BY r.id,r.inserted_count,r.revised_count
              HAVING count(o.id)<>r.inserted_count OR count(o.id) FILTER(WHERE o.revision>1)<>r.revised_count
              ) bad""").fetchone()["n"]
            attempts=c.execute("SELECT status,count(*) AS n FROM ingestion_attempts GROUP BY status").fetchall()
            expired=c.execute("SELECT count(*) AS n FROM ingestion_attempts WHERE status='running' AND lease_until<=clock_timestamp()").fetchone()["n"]
            return {"as_of":cutoff.isoformat(),"expected_series":len(rows),"coverage":counts,
                    "ledger_mismatches":mismatches,"attempt_status_counts":{r["status"]:r["n"] for r in attempts},"expired_attempts":expired}
