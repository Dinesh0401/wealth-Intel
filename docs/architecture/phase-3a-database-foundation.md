# Phase 3A — Database foundation

Status: initial implementation; CI results tracked separately. No production database was touched.

## Implementation
- Forward-only SQL migrations: backend/src/wealthintel/infrastructure/migrations.py. Strict numbered sequence, SHA-256 checksums, session advisory lock, transaction per version, explicit legacy v1 adoption. Fresh install keeps the original 001 file intact. Adoption builds a temporary reference schema from v1, compares column, constraint, index and RLS-policy signatures, then adds a checksum without changing goal data. Refuses untracked users/goals, unknown versions, modified checksums and detected legacy schema drift.
- Bounded psycopg pool: backend/src/wealthintel/infrastructure/database.py. Initial 2–10 connections per process, 3-second checkout and statement limits, 5-second connection establishment timeout; lifecycle at composition root. Owner UUID and search path assigned per transaction; commit/rollback on exit, DISCARD ALL outside transaction before reuse. Prepared statement cache disabled for compatibility with reset. Pool timeout returns HTTP 503 without exposing credentials.
- Existing planning repository now uses the shared unit of work. HTTP server restart recreates the pool. Existing test role is separate from migration administrator and has only goals DML access.

## Operations
Run from a trusted migration environment, not the API:
PYTHONPATH=backend/src python -m wealthintel.infrastructure.migrations --directory backend/migrations
Supply WEALTHINTEL_MIGRATION_DSN securely as an environment secret, never on the command line or committed. For an actual v1 database, take a verified backup and use --adopt-legacy only after review. Do not edit an applied SQL file. New migration SQL must not contain its own BEGIN/COMMIT, session-level settings or nontransactional operations; runner expects trusted reviewed transactional SQL. No automated destructive downgrade. Repair forward or restore after a tested recovery plan.

## Gates
Tests cover fresh install/replay, existing-row preservation, explicit adoption, RLS schema drift, checksums/unknown versions, failed DDL rollback/retry, concurrent migrators, untracked schema, bounded pool exhaustion, cross-owner reuse after rollback/session setting reset, query timeout and denied table/DDL access. Existing ten-account HTTP/PostgreSQL regression remains a release gate.

## Limitations and follow-up
This is a PostgreSQL CI foundation, not production hosting. The migration baseline verification compares v1 structure, not arbitrary subsequent out-of-band changes or all role grants. Role provisioning is currently CI-specific; production migration ownership, IAM secrets, TLS, grant review, pool tuning and backup/restore remain outstanding. No real identity provider yet. Keyset pagination and ingestion-specific roles belong to subsequent schema and governance milestones. No external provider ingestion or production migrations performed.

## Initial observed result
CI run 47324228885: 35 tests passed in 5.99 seconds against disposable PostgreSQL 16. Ten accounts and 270 denied cross-owner API requests reverified, including persistence across HTTP server restart. The single-connection pool test passed rollback, tenant-context cleanup, exhaustion and query timeout. Database errors in that run were deliberate fault injections. Two additional tests cover migration lock deadline and additive legacy upgrade; final suite verification is separate.
