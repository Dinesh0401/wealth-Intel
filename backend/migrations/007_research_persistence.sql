-- Phase 3D: owner-bound research requests and atomic report publication.
CREATE TABLE research_requests (
 id uuid PRIMARY KEY,
 owner_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 instrument_id uuid NOT NULL REFERENCES instruments(id),
 question varchar(1000) NOT NULL CHECK(length(trim(question))>0),
 idempotency_key varchar(128) NOT NULL CHECK(length(trim(idempotency_key))>0),
 created_at timestamptz NOT NULL,
 UNIQUE(owner_id,id),
 UNIQUE(owner_id,idempotency_key)
);
CREATE TABLE research_runs (
 id uuid PRIMARY KEY,
 owner_id uuid NOT NULL,
 request_id uuid NOT NULL,
 state text NOT NULL CHECK(state IN ('queued','running','completed','partial','failed','cancelled')),
 coverage text NOT NULL CHECK(coverage IN ('unknown','complete','partial','unavailable')),
 started_at timestamptz,
 finished_at timestamptz,
 version integer NOT NULL CHECK(version>0),
 UNIQUE(owner_id,id),
 UNIQUE(owner_id,request_id),
 FOREIGN KEY(owner_id,request_id) REFERENCES research_requests(owner_id,id) ON DELETE CASCADE,
 CHECK(finished_at IS NULL OR started_at IS NULL OR finished_at>=started_at),
 CHECK((state='queued' AND coverage='unknown' AND started_at IS NULL AND finished_at IS NULL)
 OR (state='running' AND coverage='unknown' AND started_at IS NOT NULL AND finished_at IS NULL)
 OR (state='completed' AND coverage='complete' AND started_at IS NOT NULL AND finished_at IS NOT NULL)
 OR (state='partial' AND coverage='partial' AND started_at IS NOT NULL AND finished_at IS NOT NULL)
 OR (state='failed' AND coverage='unavailable' AND started_at IS NOT NULL AND finished_at IS NOT NULL)
 OR (state='cancelled' AND coverage='unavailable' AND finished_at IS NOT NULL))
);
CREATE TABLE research_evidence (
 owner_id uuid NOT NULL,
 run_id uuid NOT NULL,
 id uuid NOT NULL,
 revision integer NOT NULL CHECK(revision>0),
 ordinal integer NOT NULL CHECK(ordinal>0),
 source varchar(80) NOT NULL CHECK(length(trim(source))>0),
 uri varchar(2048) NOT NULL CHECK(uri LIKE 'https://%'),
 observed_at timestamptz NOT NULL,
 retrieved_at timestamptz NOT NULL CHECK(retrieved_at>=observed_at),
 digest char(64) NOT NULL CHECK(digest ~ '^[0-9a-f]{64}$'),
 PRIMARY KEY(owner_id,run_id,id,revision),
 UNIQUE(owner_id,run_id,ordinal),
 FOREIGN KEY(owner_id,run_id) REFERENCES research_runs(owner_id,id) ON DELETE CASCADE
);
CREATE TABLE research_claims (
 owner_id uuid NOT NULL,
 run_id uuid NOT NULL,
 id uuid NOT NULL,
 ordinal integer NOT NULL CHECK(ordinal>0),
 claim_text varchar(2000) NOT NULL CHECK(length(trim(claim_text))>0),
 verification text NOT NULL CHECK(verification IN ('verified','unsupported')),
 PRIMARY KEY(owner_id,run_id,id),
 UNIQUE(owner_id,run_id,ordinal),
 FOREIGN KEY(owner_id,run_id) REFERENCES research_runs(owner_id,id) ON DELETE CASCADE
);
CREATE TABLE research_claim_evidence (
 owner_id uuid NOT NULL,
 run_id uuid NOT NULL,
 claim_id uuid NOT NULL,
 evidence_id uuid NOT NULL,
 evidence_revision integer NOT NULL,
 ordinal integer NOT NULL CHECK(ordinal>0),
 PRIMARY KEY(owner_id,run_id,claim_id,evidence_id,evidence_revision),
 UNIQUE(owner_id,run_id,claim_id,ordinal),
 FOREIGN KEY(owner_id,run_id,claim_id) REFERENCES research_claims(owner_id,run_id,id) ON DELETE CASCADE,
 FOREIGN KEY(owner_id,run_id,evidence_id,evidence_revision) REFERENCES research_evidence(owner_id,run_id,id,revision) ON DELETE CASCADE
);
CREATE TABLE research_reports (
 owner_id uuid NOT NULL,
 run_id uuid NOT NULL,
 run_version integer NOT NULL CHECK(run_version>0),
 published_at timestamptz NOT NULL,
 snapshot_digest char(64) NOT NULL CHECK(snapshot_digest ~ '^[0-9a-f]{64}$'),
 policy_version text NOT NULL CHECK(policy_version='structural-v1'),
 PRIMARY KEY(owner_id,run_id),
 FOREIGN KEY(owner_id,run_id) REFERENCES research_runs(owner_id,id) ON DELETE CASCADE
);
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['research_requests','research_runs','research_evidence','research_claims','research_claim_evidence','research_reports'] LOOP
 EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',t);
 EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',t);
 EXECUTE format('CREATE POLICY owner_only ON %I USING (owner_id=nullif(current_setting(''wealthintel.owner_id'',true),'''')::uuid) WITH CHECK (owner_id=nullif(current_setting(''wealthintel.owner_id'',true),'''')::uuid)',t);
 END LOOP;
END $$;
