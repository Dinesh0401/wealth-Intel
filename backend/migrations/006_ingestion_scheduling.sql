-- Durable ingestion scheduling and attempt fencing.
ALTER TABLE ingestion_attempts ADD COLUMN lease_until timestamptz;
UPDATE ingestion_attempts SET status='failed',reason='storage',finished_at=clock_timestamp() WHERE status='running';
ALTER TABLE ingestion_attempts ADD CONSTRAINT running_attempt_lease CHECK(status<>'running' OR lease_until IS NOT NULL);
CREATE UNIQUE INDEX one_running_ingestion_per_source ON ingestion_attempts(source_key) WHERE status='running';
ALTER TABLE ingestion_runs ADD CONSTRAINT ingestion_exact_identity UNIQUE(id,source_key,external_key,instrument_id,payload_sha256);
ALTER TABLE ingestion_attempts ADD CONSTRAINT attempt_success_identity FOREIGN KEY(ingestion_id,source_key,external_key,instrument_id,payload_sha256)
 REFERENCES ingestion_runs(id,source_key,external_key,instrument_id,payload_sha256);
ALTER TABLE ingestion_attempts ADD CONSTRAINT success_digest_required CHECK(status<>'succeeded' OR payload_sha256 IS NOT NULL);
CREATE TABLE ingestion_schedules (
 source_key varchar(80) NOT NULL,
 external_key varchar(128) NOT NULL,
 instrument_id uuid NOT NULL,
 enabled boolean NOT NULL DEFAULT false,
 interval_seconds integer NOT NULL CHECK(interval_seconds BETWEEN 60 AND 604800),
 next_due timestamptz NOT NULL,
 last_full_at timestamptz,
 lease_token uuid,
 lease_until timestamptz,
 failures integer NOT NULL DEFAULT 0 CHECK(failures>=0),
 PRIMARY KEY(source_key,instrument_id),
 FOREIGN KEY(source_key,external_key,instrument_id) REFERENCES instrument_sources(source_key,external_key,instrument_id),
 CHECK((lease_token IS NULL)=(lease_until IS NULL))
);
CREATE INDEX ingestion_schedule_due_idx ON ingestion_schedules(next_due) WHERE enabled;
CREATE TABLE ingestion_source_gate (
 source_key varchar(80) PRIMARY KEY REFERENCES sources(source_key),
 next_fetch_at timestamptz NOT NULL DEFAULT '-infinity',
 lease_token uuid,
 lease_until timestamptz,
 CHECK((lease_token IS NULL)=(lease_until IS NULL))
);
