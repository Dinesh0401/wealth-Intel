"""Bounded incremental NAV job; no automatic scheduling or external approval."""
from datetime import datetime,timedelta,timezone
from uuid import uuid4
import hashlib
from wealthintel.shared.domain import Invalid
from ..ingestion import parse_nav
from .mfapi import RetrievalError

class NavPipeline:
    def __init__(self,database,store,client,*,overlap_days=14):
        if type(overlap_days) is not int or not 1<=overlap_days<=90:raise Invalid("Invalid overlap")
        self.db=database;self.store=store;self.client=client;self.overlap=overlap_days
    def run(self,instrument,key,*,full=False,schedule_token=None):
        # A running row is durable before outbound I/O. Source approval is
        # checked again inside the canonical write transaction.
        with self.db.reference(write=True) as c:
            c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,31004))",(key.source,))
            if schedule_token is not None:
                gate=c.execute("SELECT 1 FROM ingestion_source_gate WHERE source_key=%s AND lease_token=%s AND lease_until>clock_timestamp()+interval '180 seconds'",(key.source,schedule_token)).fetchone()
                if not gate:raise Invalid("Invalid schedule lease")
            c.execute("UPDATE ingestion_attempts SET status='failed',reason='storage',finished_at=clock_timestamp() WHERE source_key=%s AND status='running' AND lease_until<=clock_timestamp()",(key.source,))
            if c.execute("SELECT 1 FROM ingestion_attempts WHERE source_key=%s AND status='running'",(key.source,)).fetchone():raise Invalid("Source already has a running ingestion")
            source=c.execute("SELECT rights_status,reviewed_at,clock_timestamp() AS now FROM sources WHERE source_key=%s",(key.source,)).fetchone()
            if not source:raise Invalid("Unknown source")
            mapping=c.execute("SELECT 1 FROM instrument_sources WHERE source_key=%s AND external_key=%s AND instrument_id=%s",(key.source,key.external_key,instrument.id)).fetchone()
            if not mapping:raise Invalid("Unknown provider identity")
            now=source["now"]
            end=(now+timedelta(hours=5,minutes=30)).date()
            watermark=c.execute("SELECT max(exchange_date) AS day FROM observations WHERE instrument_id=%s AND source_key=%s AND kind='nav'",(instrument.id,key.source)).fetchone()["day"]
            start=watermark-timedelta(days=self.overlap) if watermark and not full else None
            attempt=uuid4()
            c.execute("INSERT INTO ingestion_attempts(id,source_key,external_key,instrument_id,window_start,window_end,lease_until) VALUES(%s,%s,%s,%s,%s,%s,clock_timestamp()+interval '180 seconds')",(attempt,key.source,key.external_key,instrument.id,start,end))
            allowed=source["rights_status"]=="approved" and source["reviewed_at"] is not None and source["reviewed_at"]<=now
        if not allowed:
            self.finish(attempt,"blocked","rights",0)
            return self.result(attempt)
        attempts=0;digest=None
        try:
            response=self.client.fetch(key,start,end)
            attempts=response.attempts
            digest=hashlib.sha256(response.raw).hexdigest()
            try:batch=parse_nav(response.raw,instrument,key,response.retrieved_at)
            except Invalid:
                self.finish(attempt,"quarantined","invalid_payload",attempts,digest)
                return self.result(attempt)
            if any(day>end or (start is not None and day<start) for day,_ in batch.values):
                self.finish(attempt,"quarantined","window",attempts,digest)
                return self.result(attempt)
            self.store.ingest_nav(response.raw,instrument,key,response.retrieved_at,attempt_id=attempt,http_attempts=attempts)
        except RetrievalError as exc:
            self.finish(attempt,"failed",exc.reason,exc.attempts)
        except Invalid:
            self.finish(attempt,"quarantined","storage",attempts,digest)
        except Exception:
            # Safe categorical reason only; do not store payloads or DSNs.
            self.finish(attempt,"failed","storage",attempts,digest)
            raise
        return self.result(attempt)
    def finish(self,attempt,status,reason,attempts,digest=None):
        with self.db.reference(write=True) as c:
            r=c.execute("""UPDATE ingestion_attempts SET status=%s,reason=%s,http_attempts=%s,
              payload_sha256=%s,finished_at=clock_timestamp() WHERE id=%s AND status='running' AND lease_until>clock_timestamp()""",(status,reason,attempts,digest,attempt))
            if r.rowcount!=1:raise Invalid("Attempt already terminal")
    def result(self,attempt):
        with self.db.reference() as c:
            return c.execute("SELECT * FROM ingestion_attempts WHERE id=%s",(attempt,)).fetchone()
