"""Trusted worker queue adapter. Global claim role sees job metadata only."""
from dataclasses import dataclass
from uuid import UUID,uuid4
from wealthintel.shared.domain import Invalid,require_uuid
@dataclass(frozen=True)
class Lease:
    owner_id:UUID
    run_id:UUID
    token:UUID
    attempts:int
    recovery_only:bool
class ResearchQueue:
    def __init__(self,database):self.database=database
    def claim(self):
        with self.database.reference(write=True) as c:
            row=c.execute("""SELECT * FROM research_jobs WHERE
                (state='queued' AND next_due<=clock_timestamp()) OR
                (state='leased' AND lease_until<=clock_timestamp())
                ORDER BY next_due,owner_id,run_id LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()
            if not row:return None
            recovery=row["attempts"]>=3
            token=uuid4()
            attempts=min(3,row["attempts"]+1)
            c.execute("""UPDATE research_jobs SET state='leased',attempts=%s,lease_token=%s,
                lease_until=clock_timestamp()+interval '180 seconds',recovery_only=%s
                WHERE owner_id=%s AND run_id=%s""",(attempts,token,recovery,row["owner_id"],row["run_id"]))
            return Lease(row["owner_id"],row["run_id"],token,attempts,recovery)
    def retry(self,lease):
        if lease.recovery_only:raise Invalid("Recovery lease cannot retry")
        with self.database.reference(write=True) as c:
            result=c.execute("""UPDATE research_jobs SET state='queued',lease_token=NULL,lease_until=NULL,
              recovery_only=false,next_due=clock_timestamp()+make_interval(secs=>60*power(2,attempts-1)::integer)
              WHERE owner_id=%s AND run_id=%s AND state='leased' AND lease_token=%s AND lease_until>clock_timestamp() AND NOT recovery_only""",
              (lease.owner_id,lease.run_id,lease.token))
            if result.rowcount!=1:raise Invalid("Lease expired or cancelled")
class Outbox:
    """Owner-scoped at-least-once reads; consumers must deduplicate event IDs."""
    def __init__(self,database):self.database=database
    def pending(self,owner,limit=50):
        if type(limit) is not int or not 1<=limit<=100:raise Invalid("Invalid event limit")
        with self.database.transaction(owner) as c:
            return c.execute("SELECT * FROM research_outbox WHERE owner_id=%s AND delivered_at IS NULL ORDER BY created_at,id LIMIT %s",(owner,limit)).fetchall()
    def acknowledge(self,owner,event_id):
        require_uuid(event_id)
        with self.database.transaction(owner) as c:
            return c.execute("UPDATE research_outbox SET delivered_at=clock_timestamp() WHERE owner_id=%s AND id=%s AND delivered_at IS NULL",(owner,event_id)).rowcount==1
