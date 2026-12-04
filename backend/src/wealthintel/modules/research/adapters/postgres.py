"""Owner-scoped research persistence. Structural evidence only, not semantic verification."""
from hashlib import sha256
import json
from uuid import uuid4
from wealthintel.shared.domain import Invalid,require_uuid
from ..domain import ResearchRequest,ResearchRun,RunState,Coverage,Evidence,Claim,EvidenceRef,Verification

class ResearchConflict(Invalid):pass

def snapshot_digest(run):
    payload={"run":str(run.id),"owner":str(run.request.owner_id),"request":str(run.request.id),
      "instrument":str(run.request.instrument_id),"question":run.request.question,"version":run.version,
      "state":run.state.value,"coverage":run.coverage.value,"finished_at":run.finished_at.isoformat(),
      "evidence":[[str(e.id),e.revision,e.source,e.uri,e.observed_at.isoformat(),e.retrieved_at.isoformat(),e.digest]+([str(e.observation_id)] if e.observation_id is not None else []) for e in run.evidence],
      "claims":[[str(c.id),c.text,c.verification.value,[[str(r.id),r.revision] for r in c.references]] for c in run.claims]}
    return sha256(json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

class PostgresResearchRepository:
    def __init__(self,database):self.database=database
    def create_or_get(self,run):
        if not isinstance(run,ResearchRun) or run.state!=RunState.QUEUED or run.version!=1:raise Invalid("New research must be queued")
        req=run.request
        with self.database.transaction(req.owner_id) as c:
            row=c.execute("""INSERT INTO research_requests(id,owner_id,instrument_id,question,idempotency_key,created_at)
              VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(owner_id,idempotency_key) DO NOTHING RETURNING id""",
              (req.id,req.owner_id,req.instrument_id,req.question,req.idempotency_key,req.created_at)).fetchone()
            if row:
                c.execute("INSERT INTO research_runs(id,owner_id,request_id,state,coverage,version) VALUES(%s,%s,%s,'queued','unknown',1)",(run.id,req.owner_id,req.id))
                c.execute("INSERT INTO research_jobs(owner_id,run_id) VALUES(%s,%s)",(req.owner_id,run.id))
                self._event(c,run)
                return run
            existing=c.execute("""SELECT r.id FROM research_runs r JOIN research_requests q ON (q.owner_id,q.id)=(r.owner_id,r.request_id)
              WHERE q.owner_id=%s AND q.idempotency_key=%s""",(req.owner_id,req.idempotency_key)).fetchone()
            if not existing:raise ResearchConflict("Existing request missing its run")
            result=self._load(c,req.owner_id,existing["id"])
            if result.request.instrument_id!=req.instrument_id or result.request.question!=req.question:raise ResearchConflict("Idempotency key conflicts with existing request")
            return result
    def get(self,owner,run_id):
        require_uuid(run_id)
        with self.database.transaction(owner) as c:
            # All aggregate reads share one snapshot, including child records.
            # A row lock also ensures a terminal publication cannot interleave.
            return self._load(c,owner,run_id)
    @staticmethod
    def _load(c,owner,run_id):
        row=c.execute("""SELECT r.*,q.instrument_id,q.question,q.idempotency_key,q.created_at
          FROM research_runs r JOIN research_requests q ON (q.owner_id,q.id)=(r.owner_id,r.request_id)
          WHERE r.owner_id=%s AND r.id=%s FOR SHARE OF r""",(owner,run_id)).fetchone()
        if row is None:return None
        req=ResearchRequest(row["request_id"],owner,row["instrument_id"],row["question"],row["idempotency_key"],row["created_at"])
        args=(owner,run_id)
        es=tuple(Evidence(e["id"],run_id,e["source"],e["uri"],e["observed_at"],e["retrieved_at"],e["digest"],e["revision"],e["observation_id"])
            for e in c.execute("SELECT * FROM research_evidence WHERE owner_id=%s AND run_id=%s ORDER BY ordinal",args).fetchall())
        refs={}
        for r in c.execute("SELECT * FROM research_claim_evidence WHERE owner_id=%s AND run_id=%s ORDER BY claim_id,ordinal",args).fetchall():
            refs.setdefault(r["claim_id"],[]).append(EvidenceRef(r["evidence_id"],r["evidence_revision"]))
        claims=tuple(Claim(r["id"],r["claim_text"],Verification(r["verification"]),tuple(refs.get(r["id"],[])))
            for r in c.execute("SELECT * FROM research_claims WHERE owner_id=%s AND run_id=%s ORDER BY ordinal",args).fetchall())
        run=ResearchRun(run_id,req,RunState(row["state"]),Coverage(row["coverage"]),row["started_at"],row["finished_at"],es,claims,row["version"])
        report=c.execute("SELECT * FROM research_reports WHERE owner_id=%s AND run_id=%s",args).fetchone()
        if run.state in (RunState.COMPLETED,RunState.PARTIAL):
            if not report or report["run_version"]!=run.version or report["published_at"]!=run.finished_at or report["snapshot_digest"]!=snapshot_digest(run):raise Invalid("Research report integrity mismatch")
        elif report:raise Invalid("Unpublished run has report")
        return run
    @staticmethod
    def _event(c,run):
        c.execute('INSERT INTO research_outbox(id,owner_id,run_id,run_version,event_type) VALUES(%s,%s,%s,%s,%s)',(uuid4(),run.request.owner_id,run.id,run.version,run.state.value))
    def compare_and_swap(self,run,expected_version,*,lease_token=None):
        if not isinstance(run,ResearchRun) or type(expected_version) is not int or run.version!=expected_version+1:raise Invalid("Invalid research version")
        owner=run.request.owner_id
        with self.database.transaction(owner) as c:
            # Lock before loading children; concurrent writers cannot both upgrade a shared lock.
            locked=c.execute("SELECT version FROM research_runs WHERE owner_id=%s AND id=%s FOR UPDATE",(owner,run.id)).fetchone()
            if not locked or locked["version"]!=expected_version:raise ResearchConflict("Research version changed or missing")
            job=c.execute("SELECT *,clock_timestamp() AS now FROM research_jobs WHERE owner_id=%s AND run_id=%s FOR UPDATE",(owner,run.id)).fetchone()
            if not job:raise ResearchConflict("Research job missing")
            if run.state!=RunState.CANCELLED:
                if lease_token is None or job["state"]!="leased" or job["lease_token"]!=lease_token or job["lease_until"]<=job["now"]:raise ResearchConflict("Valid research lease required")
            if job["recovery_only"] and run.state not in (RunState.RUNNING,RunState.FAILED,RunState.CANCELLED):raise ResearchConflict("Recovery lease cannot publish")
            old=self._load(c,owner,run.id)
            if run.state==RunState.RUNNING:expected=old.start(run.started_at)
            elif run.state==RunState.CANCELLED:expected=old.cancel(run.finished_at)
            elif run.state==RunState.FAILED:expected=old.fail(run.finished_at)
            elif run.state in (RunState.COMPLETED,RunState.PARTIAL):expected=old.publish(run.coverage,run.evidence,run.claims,run.finished_at)
            else:raise Invalid("Illegal research transition")
            if expected!=run:raise Invalid("Research request or lifecycle changed")
            c.execute("""UPDATE research_runs SET state=%s,coverage=%s,started_at=%s,finished_at=%s,version=%s
                WHERE owner_id=%s AND id=%s AND version=%s""",(run.state.value,run.coverage.value,run.started_at,run.finished_at,run.version,owner,run.id,expected_version))
            if run.state in (RunState.COMPLETED,RunState.PARTIAL):
                for i,e in enumerate(run.evidence,1):
                    if e.observation_id is not None:
                        c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,31004))",(e.source,))
                        o=c.execute("""SELECT o.instrument_id,o.source_key,o.available_at,o.retrieved_at,r.payload_sha256,s.rights_status
                            FROM observations o JOIN ingestion_runs r ON r.id=o.ingestion_id JOIN sources s ON s.source_key=o.source_key WHERE o.id=%s""",(e.observation_id,)).fetchone()
                        if not o or o["instrument_id"]!=run.request.instrument_id or o["source_key"]!=e.source or o["available_at"]!=e.observed_at or o["retrieved_at"]!=e.retrieved_at or o["payload_sha256"]!=e.digest or o["rights_status"]!="approved":raise Invalid("Observation evidence provenance mismatch or blocked source")
                    c.execute("""INSERT INTO research_evidence(owner_id,run_id,id,revision,ordinal,source,uri,observed_at,retrieved_at,digest,observation_id)
                    VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",(owner,run.id,e.id,e.revision,i,e.source,e.uri,e.observed_at,e.retrieved_at,e.digest,e.observation_id))
                for i,claim in enumerate(run.claims,1):
                    c.execute("INSERT INTO research_claims(owner_id,run_id,id,ordinal,claim_text,verification) VALUES(%s,%s,%s,%s,%s,%s)",(owner,run.id,claim.id,i,claim.text,claim.verification.value))
                    for j,ref in enumerate(claim.references,1):
                        c.execute("INSERT INTO research_claim_evidence(owner_id,run_id,claim_id,evidence_id,evidence_revision,ordinal) VALUES(%s,%s,%s,%s,%s,%s)",(owner,run.id,claim.id,ref.id,ref.revision,j))
                c.execute("INSERT INTO research_reports(owner_id,run_id,run_version,published_at,snapshot_digest,policy_version) VALUES(%s,%s,%s,%s,%s,'structural-v1')",(owner,run.id,run.version,run.finished_at,snapshot_digest(run)))
            self._event(c,run)
            terminal={RunState.COMPLETED:"done",RunState.PARTIAL:"done",RunState.FAILED:"dead",RunState.CANCELLED:"cancelled"}.get(run.state)
            if terminal:
                if run.state==RunState.CANCELLED:
                    c.execute("UPDATE research_jobs SET state=%s,lease_token=NULL,lease_until=NULL,recovery_only=false WHERE owner_id=%s AND run_id=%s",(terminal,owner,run.id))
                else:
                    changed=c.execute("UPDATE research_jobs SET state=%s,lease_token=NULL,lease_until=NULL,recovery_only=false WHERE owner_id=%s AND run_id=%s AND lease_token=%s AND lease_until>clock_timestamp()",(terminal,owner,run.id,lease_token))
                    if changed.rowcount!=1:raise ResearchConflict("Lease expired before publication")
            elif lease_token is not None:
                if not c.execute("SELECT 1 FROM research_jobs WHERE owner_id=%s AND run_id=%s AND lease_token=%s AND lease_until>clock_timestamp()",(owner,run.id,lease_token)).fetchone():raise ResearchConflict("Lease expired before transition")
