-- Operational attempts, including failed and quarantined batches.
CREATE TABLE ingestion_attempts (
 id uuid PRIMARY KEY,
 source_key varchar(80) NOT NULL,
 external_key varchar(128) NOT NULL,
 instrument_id uuid NOT NULL,
 started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 finished_at timestamptz,
 window_start date,
 window_end date NOT NULL,
 status text NOT NULL DEFAULT 'running' CHECK(status IN ('running','succeeded','failed','quarantined','blocked')),
 reason text CHECK(reason IN ('rights','http','timeout','rate_limit','payload_size','invalid_payload','storage','window','no_data')),
 http_attempts integer NOT NULL DEFAULT 0 CHECK(http_attempts BETWEEN 0 AND 3),
 payload_sha256 char(64) CHECK(payload_sha256 ~ '^[0-9a-f]{64}$'),
 ingestion_id uuid REFERENCES ingestion_runs(id),
 FOREIGN KEY(source_key,external_key,instrument_id) REFERENCES instrument_sources(source_key,external_key,instrument_id),
 CHECK(window_start IS NULL OR window_start<=window_end),
 CHECK(finished_at IS NULL OR finished_at>=started_at),
 CHECK((status='running' AND finished_at IS NULL AND reason IS NULL AND ingestion_id IS NULL)
 OR (status='succeeded' AND finished_at IS NOT NULL AND reason IS NULL AND ingestion_id IS NOT NULL)
 OR (status IN ('failed','quarantined','blocked') AND finished_at IS NOT NULL AND reason IS NOT NULL AND ingestion_id IS NULL))
);
CREATE INDEX ingestion_attempts_series_idx ON ingestion_attempts(source_key,instrument_id,started_at DESC);
CREATE INDEX ingestion_runs_watermark_idx ON ingestion_runs(source_key,instrument_id,retrieved_at DESC);
