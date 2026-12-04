-- Phase 3C first increment: successful batch ledger and immutable canonical observations.
-- Raw payload content is not stored. The SHA-256 digest identifies exact input bytes.
ALTER TABLE instrument_sources ADD CONSTRAINT instrument_source_identity UNIQUE(source_key,external_key,instrument_id);
CREATE TABLE ingestion_runs (
 id uuid PRIMARY KEY,
 source_key varchar(80) NOT NULL,
 external_key varchar(128) NOT NULL,
 instrument_id uuid NOT NULL,
 retrieved_at timestamptz NOT NULL,
 payload_sha256 char(64) NOT NULL CHECK(payload_sha256 ~ '^[0-9a-f]{64}$'),
 parser_version varchar(80) NOT NULL CHECK(length(trim(parser_version))>0),
 review_reference varchar(500) NOT NULL CHECK(length(trim(review_reference))>0),
 source_reviewed_at timestamptz NOT NULL CHECK(source_reviewed_at<=retrieved_at),
 parsed_count integer NOT NULL CHECK(parsed_count BETWEEN 1 AND 10000),
 inserted_count integer NOT NULL CHECK(inserted_count>=0),
 duplicate_count integer NOT NULL CHECK(duplicate_count>=0),
 revised_count integer NOT NULL CHECK(revised_count>=0 AND revised_count<=inserted_count),
 CHECK(inserted_count+duplicate_count=parsed_count),
 UNIQUE(source_key,instrument_id,retrieved_at,payload_sha256),
 UNIQUE(id,source_key,instrument_id,retrieved_at),
 FOREIGN KEY(source_key,external_key,instrument_id) REFERENCES instrument_sources(source_key,external_key,instrument_id)
);
CREATE TABLE observations (
 id uuid PRIMARY KEY,
 ingestion_id uuid NOT NULL,
 instrument_id uuid NOT NULL,
 source_key varchar(80) NOT NULL,
 kind text NOT NULL CHECK(kind IN ('nav','close')),
 exchange_date date NOT NULL,
 value numeric NOT NULL CHECK(value>0 AND value<=1000000000000 AND value=round(value,8)),
 currency char(3) NOT NULL CHECK(currency='INR'),
 available_at timestamptz NOT NULL,
 retrieved_at timestamptz NOT NULL,
 revision integer NOT NULL CHECK(revision>0),
 CHECK(available_at<=retrieved_at),
 CHECK(exchange_date<=(available_at AT TIME ZONE 'Asia/Kolkata')::date),
 FOREIGN KEY(ingestion_id,source_key,instrument_id,retrieved_at) REFERENCES ingestion_runs(id,source_key,instrument_id,retrieved_at),
 UNIQUE(instrument_id,source_key,kind,exchange_date,revision)
);
CREATE INDEX observations_series_idx ON observations(instrument_id,source_key,kind,exchange_date DESC,revision DESC);
-- Append-only enforced for the normal writer by explicit INSERT/SELECT grants;
-- protect against accidental privileged mutations too.
CREATE FUNCTION reject_observation_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 RAISE EXCEPTION 'Canonical observation revisions are immutable' USING ERRCODE='55000';
END $$;
CREATE TRIGGER observations_immutable BEFORE UPDATE OR DELETE ON observations
FOR EACH ROW EXECUTE FUNCTION reject_observation_mutation();
