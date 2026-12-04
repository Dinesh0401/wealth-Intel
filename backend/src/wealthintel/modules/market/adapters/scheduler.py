"""Durable schedule ticks. Run from a trusted worker, not a public API."""
from dataclasses import dataclass
from uuid import UUID,uuid4
from wealthintel.shared.domain import Invalid
from wealthintel.modules.catalog.domain import ProviderKey

@dataclass(frozen=True)
class Ticket:
    token:UUID
    source:str
    instrument_id:UUID
    external_key:str
    full:bool

class Scheduler:
    def __init__(self,db,*,cooldown=15):
        if type(cooldown) is not int or not 1<=cooldown<=3600:raise Invalid("Invalid source cooldown")
        self.db=db;self.cooldown=cooldown
    def claim(self):
        with self.db.reference(write=True) as c:
            # A scheduler-wide advisory lock serializes only the short claim transaction.
            c.execute("SELECT pg_advisory_xact_lock(3100601)")
            r=c.execute("""SELECT s.*,clock_timestamp() AS now FROM ingestion_schedules s
                JOIN sources p ON p.source_key=s.source_key
                LEFT JOIN ingestion_source_gate g ON g.source_key=s.source_key
                WHERE s.enabled AND p.rights_status='approved' AND p.reviewed_at<=clock_timestamp()
                AND s.next_due<=clock_timestamp() AND (s.lease_until IS NULL OR s.lease_until<=clock_timestamp())
                AND (g.source_key IS NULL OR (g.next_fetch_at<=clock_timestamp() AND (g.lease_until IS NULL OR g.lease_until<=clock_timestamp())))
                ORDER BY s.next_due,s.source_key,s.instrument_id LIMIT 1 FOR UPDATE OF s SKIP LOCKED""").fetchone()
            if not r:return None
            token=uuid4()
            c.execute("""INSERT INTO ingestion_source_gate(source_key,next_fetch_at,lease_token,lease_until)
                VALUES(%s,clock_timestamp(),%s,clock_timestamp()+interval '240 seconds')
                ON CONFLICT(source_key) DO UPDATE SET lease_token=excluded.lease_token,lease_until=excluded.lease_until""",(r["source_key"],token))
            c.execute("""UPDATE ingestion_schedules SET lease_token=%s,lease_until=clock_timestamp()+interval '240 seconds'
                WHERE source_key=%s AND instrument_id=%s""",(token,r["source_key"],r["instrument_id"]))
            full=r["last_full_at"] is None or (r["now"]-r["last_full_at"]).total_seconds()>=7*86400
            return Ticket(token,r["source_key"],r["instrument_id"],r["external_key"],full)
    def finish(self,ticket,success):
        with self.db.reference(write=True) as c:
            c.execute("SELECT pg_advisory_xact_lock(3100601)")
            r=c.execute("""UPDATE ingestion_schedules SET
                failures=CASE WHEN %s THEN 0 ELSE failures+1 END,
                next_due=clock_timestamp()+make_interval(secs=>CASE WHEN %s THEN interval_seconds ELSE least(86400,60*power(2,least(failures,10)))::integer END),
                last_full_at=CASE WHEN %s AND %s THEN clock_timestamp() ELSE last_full_at END,
                lease_token=NULL,lease_until=NULL
                WHERE source_key=%s AND instrument_id=%s AND lease_token=%s AND lease_until>clock_timestamp() RETURNING instrument_id""",
                (success,success,success,ticket.full,ticket.source,ticket.instrument_id,ticket.token)).fetchone()
            if not r:raise Invalid("Schedule lease expired or replaced")
            g=c.execute("""UPDATE ingestion_source_gate SET next_fetch_at=clock_timestamp()+make_interval(secs=>%s),lease_token=NULL,lease_until=NULL
                WHERE source_key=%s AND lease_token=%s AND lease_until>clock_timestamp()""",(self.cooldown,ticket.source,ticket.token))
            if g.rowcount!=1:raise Invalid("Source lease expired or replaced")
    def tick(self,catalogue,pipeline):
        ticket=self.claim()
        if ticket is None:return None
        try:
            instrument=catalogue.get(ticket.instrument_id)
            if instrument is None:raise Invalid("Scheduled instrument missing")
            result=pipeline.run(instrument,ProviderKey(ticket.source,ticket.external_key),full=ticket.full,schedule_token=ticket.token)
        except Exception:
            self.finish(ticket,False)
            raise
        self.finish(ticket,result["status"]=="succeeded")
        return result
