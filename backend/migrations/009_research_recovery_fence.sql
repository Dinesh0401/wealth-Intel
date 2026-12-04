-- A recovery-only lease cannot publish a report after exhausting attempts.
ALTER TABLE research_jobs ADD COLUMN recovery_only boolean NOT NULL DEFAULT false;
ALTER TABLE research_jobs ADD CONSTRAINT recovery_lease_only CHECK(NOT recovery_only OR (state='leased' AND attempts=3));
