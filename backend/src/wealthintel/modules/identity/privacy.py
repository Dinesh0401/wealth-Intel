"""Trusted privacy operations. Authentication/reauthentication belongs to the future API."""
from wealthintel.shared.domain import require_uuid,Invalid
from psycopg import sql
# Explicit export allowlist. Never expose credentials, lease tokens or raw source payloads.
FIELDS={
 "goals":"id,owner_id,name,target_amount,currency,monthly_amount,months,annual_return,version",
 "workspaces":"id,owner_id,name",
 "watchlists":"id,owner_id,workspace_id,name,version",
 "watchlist_items":"owner_id,watchlist_id,instrument_id,position",
 "research_requests":"id,owner_id,instrument_id,question,created_at",
 "research_runs":"id,owner_id,request_id,state,coverage,started_at,finished_at,version",
 "research_evidence":"owner_id,run_id,id,revision,source,uri,observed_at,retrieved_at,digest,observation_id",
 "research_claims":"owner_id,run_id,id,claim_text,verification",
 "research_claim_evidence":"owner_id,run_id,claim_id,evidence_id,evidence_revision",
 "research_reports":"owner_id,run_id,run_version,published_at,snapshot_digest,policy_version",
 "research_jobs":"owner_id,run_id,state,attempts,next_due",
 "research_outbox":"id,owner_id,run_id,run_version,event_type,created_at,delivered_at",
 "paper_registrations":"id,owner_id,instrument_id,source_key,external_key,registered_at,capital,strategy",
}
class PrivacyRepository:
    def __init__(self,database):self.db=database
    def export(self,owner):
        require_uuid(owner)
        # Use a dedicated restricted role and a consistent read snapshot.
        with self.db.transaction(owner) as c:
            # Database.transaction already ran statements; use one SELECT for a
            # single MVCC statement snapshot, not a sequence of separate reads.
            parts=[sql.SQL("'account', (SELECT jsonb_build_object('id',id) FROM users WHERE id=%s)")]
            args=[owner]
            for table,fields in FIELDS.items():
                cols=sql.SQL(",").join(sql.SQL("{}::text AS {}").format(sql.Identifier(f),sql.Identifier(f)) if f in {"target_amount","monthly_amount","annual_return","capital"} else sql.Identifier(f) for f in fields.split(","))
                parts.append(sql.SQL("{}, (SELECT coalesce(jsonb_agg(to_jsonb(x)), '[]'::jsonb) FROM (SELECT {} FROM {} WHERE owner_id=%s LIMIT 10001) x)").format(sql.Literal(table),cols,sql.Identifier(table)))
                args.append(owner)
            result=c.execute(sql.SQL("SELECT jsonb_build_object({}) AS data").format(sql.SQL(",").join(parts)),args).fetchone()["data"]
            if result["account"] is None:raise LookupError("Account not found")
            if any(len(result[t])>10000 for t in FIELDS):raise Invalid("Export exceeds initial bound; use reviewed bulk export")
            return {"schema_version":1,**result}
    def erase(self,owner,*,confirmed=False):
        require_uuid(owner)
        if confirmed is not True:raise Invalid("Explicit deletion confirmation required")
        with self.db.transaction(owner) as c:
            # All private roots cascade by FK. Global market observations remain.
            return c.execute("DELETE FROM users WHERE id=%s",(owner,)).rowcount==1
