-- Research job metadata and outbox. Existing private research is preserved.
CREATE TABLE research_jobs (
 owner_id uuid NOT NULL,
 run_id uuid NOT NULL,
 state text NOT NULL DEFAULT 'queued' CHECK(state IN ('queued','leased','done','dead','cancelled')),
 attempts integer NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 3),
 next_due timestamptz NOT NULL DEFAULT clock_timestamp(),
 lease_token uuid,
 lease_until timestamptz,
 PRIMARY KEY(owner_id,run_id),
 FOREIGN KEY(owner_id,run_id) REFERENCES research_runs(owner_id,id) ON DELETE CASCADE,
 CHECK((state='leased' AND lease_token IS NOT NULL AND lease_until IS NOT NULL) OR (state<>'leased' AND lease_token IS NULL AND lease_until IS NULL))
);
INSERT INTO research_jobs(owner_id,run_id,state)
 SELECT owner_id,id,CASE WHEN state IN ('completed','partial') THEN 'done' WHEN state='failed' THEN 'dead' WHEN state='cancelled' THEN 'cancelled' ELSE 'queued' END FROM research_runs;
CREATE INDEX research_jobs_due_idx ON research_jobs(next_due) WHERE state IN ('queued','leased');
CREATE TABLE research_outbox (
 id uuid PRIMARY KEY,
 owner_id uuid NOT NULL,
 run_id uuid NOT NULL,
 run_version integer NOT NULL CHECK(run_version>0),
 event_type text NOT NULL CHECK(event_type IN ('queued','running','completed','partial','failed','cancelled')),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 delivered_at timestamptz,
 UNIQUE(owner_id,run_id,run_version),
 FOREIGN KEY(owner_id,run_id) REFERENCES research_runs(owner_id,id) ON DELETE CASCADE
);
CREATE INDEX research_outbox_pending_idx ON research_outbox(owner_id,created_at,id) WHERE delivered_at IS NULL;
CREATE TABLE paper_registrations (
 id uuid PRIMARY KEY,
 owner_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 instrument_id uuid NOT NULL,
 source_key varchar(80) NOT NULL,
 external_key varchar(128) NOT NULL,
 registered_at timestamptz NOT NULL,
 capital numeric NOT NULL CHECK(capital>=0.01 AND capital<=1000000000 AND capital=round(capital,2)),
 strategy text NOT NULL CHECK(strategy IN ('fixed','cash')),
 FOREIGN KEY(source_key,external_key,instrument_id) REFERENCES instrument_sources(source_key,external_key,instrument_id)
);
CREATE INDEX paper_registrations_owner_idx ON paper_registrations(owner_id,id);
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['research_jobs','research_outbox','paper_registrations'] LOOP
 EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',t);
 EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',t);
 EXECUTE format('CREATE POLICY owner_only ON %I USING (owner_id=nullif(current_setting(''wealthintel.owner_id'',true),'''')::uuid) WITH CHECK (owner_id=nullif(current_setting(''wealthintel.owner_id'',true),'''')::uuid)',t);
 END LOOP;
END $$;
