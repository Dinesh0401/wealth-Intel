"""Transactional, source-gated NAV ingestion; no network calls inside transactions."""
from uuid import uuid4
from wealthintel.shared.domain import Invalid,utc,require_uuid,bounded_text
from wealthintel.modules.catalog.domain import Instrument,InstrumentKind,ProviderKey,FundDistribution
from ..domain import Observation,ObservationKind
from ..ingestion import parse_nav

class ObservationStore:
    def __init__(self,database):self.database=database
    def ingest_nav(self,raw,instrument,key,retrieved_at,*,attempt_id=None,http_attempts=0):
        batch=parse_nav(raw,instrument,key,retrieved_at)
        with self.database.reference(write=True) as c:
            # Serialize ingestion and review decisions for this source.
            c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,31004))",(key.source,))
            source=c.execute("SELECT rights_status,review_reference,reviewed_at,clock_timestamp() AS now FROM sources WHERE source_key=%s",(key.source,)).fetchone()
            if not source or source["rights_status"]!="approved" or not source["review_reference"] or source["reviewed_at"] is None or not source["reviewed_at"]<=batch.retrieved_at<=source["now"]:raise Invalid("Source not approved for this retrieval")
            row=c.execute("""SELECT i.* FROM instruments i JOIN instrument_sources s ON s.instrument_id=i.id
              WHERE s.source_key=%s AND s.external_key=%s AND i.id=%s""",(key.source,key.external_key,instrument.id)).fetchone()
            if not row or row["kind"]!="fund" or row["currency"]!=instrument.currency or row["distribution"]!=instrument.distribution.value or row["canonical_key"]!=instrument.canonical_key or row["name"]!=instrument.name:raise Invalid("Catalogue identity changed")
            old=c.execute("""SELECT * FROM ingestion_runs WHERE source_key=%s AND instrument_id=%s AND retrieved_at=%s AND payload_sha256=%s""",(key.source,instrument.id,batch.retrieved_at,batch.digest)).fetchone()
            if old:
                self._finish_success(c,attempt_id,old,http_attempts)
                return old
            # A duplicate-only batch still establishes a later retrieval.
            # Reject older or ambiguous batches instead of rewriting known history.
            last=c.execute("SELECT max(retrieved_at) AS at FROM ingestion_runs WHERE source_key=%s AND instrument_id=%s",(key.source,instrument.id)).fetchone()["at"]
            if last is not None:
                if batch.retrieved_at<last:raise Invalid("Out-of-order NAV retrieval")
                if batch.retrieved_at==last:raise Invalid("Conflicting NAV at same retrieval time")
            latest={r["exchange_date"]:r for r in c.execute("""SELECT DISTINCT ON(exchange_date) exchange_date,value,revision,retrieved_at
              FROM observations WHERE instrument_id=%s AND source_key=%s AND kind='nav' AND exchange_date=ANY(%s)
              ORDER BY exchange_date,revision DESC""",(instrument.id,key.source,[d for d,v in batch.values])).fetchall()}
            run_id=uuid4();rows=[];duplicates=0;revised=0
            for day,value in batch.values:
                previous=latest.get(day)
                if previous:
                    if previous["retrieved_at"]>batch.retrieved_at:raise Invalid("Out-of-order NAV retrieval")
                    if previous["value"]==value:duplicates+=1;continue
                    if previous["retrieved_at"]==batch.retrieved_at:raise Invalid("Conflicting NAV at same retrieval time")
                    revised+=1
                obs=Observation(uuid4(),instrument.id,key.source,ObservationKind.NAV,day,value,instrument.currency,batch.retrieved_at,batch.retrieved_at,previous["revision"]+1 if previous else 1)
                rows.append((obs.id,run_id,obs.instrument_id,obs.source,obs.kind.value,obs.day,obs.value,obs.currency,obs.available_at,obs.retrieved_at,obs.revision))
            result=c.execute("""INSERT INTO ingestion_runs(id,source_key,external_key,instrument_id,retrieved_at,payload_sha256,parser_version,review_reference,source_reviewed_at,parsed_count,inserted_count,duplicate_count,revised_count)
              VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",(run_id,key.source,key.external_key,instrument.id,batch.retrieved_at,batch.digest,batch.parser_version,source["review_reference"],source["reviewed_at"],len(batch.values),len(rows),duplicates,revised)).fetchone()
            if rows:
                with c.cursor() as cur:
                    cur.executemany("""INSERT INTO observations(id,ingestion_id,instrument_id,source_key,kind,exchange_date,value,currency,available_at,retrieved_at,revision)
                      VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",rows)
            self._finish_success(c,attempt_id,result,http_attempts)
            return result
    @staticmethod
    def _finish_success(c,attempt_id,result,http_attempts):
        if attempt_id is None:return
        updated=c.execute("""UPDATE ingestion_attempts SET status='succeeded',finished_at=clock_timestamp(),
            http_attempts=%s,payload_sha256=%s,ingestion_id=%s
            WHERE id=%s AND status='running' AND lease_until>clock_timestamp() AND source_key=%s AND instrument_id=%s AND external_key=%s""",
            (http_attempts,result["payload_sha256"],result["id"],attempt_id,result["source_key"],result["instrument_id"],result["external_key"]))
        if updated.rowcount!=1:raise Invalid("Attempt not running or identity mismatch")
    def history(self,instrument_id,source,as_of):
        require_uuid(instrument_id);source=bounded_text(source,80).lower();cutoff=utc(as_of)
        with self.database.reference() as c:
            rows=c.execute("""SELECT DISTINCT ON(o.kind,o.exchange_date) o.* FROM observations o JOIN sources s ON s.source_key=o.source_key
              WHERE o.instrument_id=%s AND o.source_key=%s AND s.rights_status='approved' AND s.reviewed_at<=clock_timestamp() AND o.available_at<=%s AND o.retrieved_at<=%s
              ORDER BY o.kind,o.exchange_date,o.revision DESC LIMIT 10001""",(instrument_id,source,cutoff,cutoff)).fetchall()
            if len(rows)>10000:raise Invalid("History exceeds initial query bound")
            return tuple(Observation(r["id"],r["instrument_id"],r["source_key"],ObservationKind(r["kind"]),r["exchange_date"],r["value"],r["currency"],r["available_at"],r["retrieved_at"],r["revision"]) for r in rows)

    def latest(self,instrument_id,source,kind,as_of):
        """Indexed single-observation lookup, with current source rights gate."""
        require_uuid(instrument_id);source=bounded_text(source,80).lower();cutoff=utc(as_of)
        if not isinstance(kind,ObservationKind):raise Invalid("Observation kind required")
        with self.database.reference() as c:
            r=c.execute("""SELECT o.* FROM observations o JOIN sources s ON s.source_key=o.source_key
              WHERE o.instrument_id=%s AND o.source_key=%s AND o.kind=%s
              AND s.rights_status='approved' AND s.reviewed_at<=clock_timestamp()
              AND o.available_at<=%s AND o.retrieved_at<=%s
              ORDER BY o.exchange_date DESC,o.revision DESC LIMIT 1""",(instrument_id,source,kind.value,cutoff,cutoff)).fetchone()
            return Observation(r["id"],r["instrument_id"],r["source_key"],ObservationKind(r["kind"]),r["exchange_date"],r["value"],r["currency"],r["available_at"],r["retrieved_at"],r["revision"]) if r else None
