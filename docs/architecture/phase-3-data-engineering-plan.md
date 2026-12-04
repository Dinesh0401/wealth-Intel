# Phase 3 — Data engineering design review and execution plan

Status: proposed, not implemented or approved by an external team. Five simulated senior engineering perspectives reviewed the existing V2 planning slice and domain modules at commit 15c2af83f1d3a9cebf3514362587b151fa86bc69. Phase 1 real-user validation remains pending. Phase 2 has initial domain contracts, not all complete integration policies.

## 1. Review findings and decisions

| Perspective | Proposal | Challenge / decision |
|---|---|---|
| Principal data architect | Separate public reference data, private OLTP and operational metadata logically | One PostgreSQL database first; bounded contexts and explicit cross-context contracts, not separate database services |
| Senior database engineer | Native SQL constraints, typed repositories, bounded connection pools | Retain psycopg and checksummed forward SQL migrations; revise earlier ORM/Alembic proposal through ADR rather than dual migration systems. Review Alembic if SQLAlchemy adoption is justified |
| Senior pipeline engineer | Raw -> validated -> serving, incremental ingestion | Start with small licensed/approved provider scope, no streaming or distributed framework; do not call a provider a licensed feed without review |
| Senior reliability engineer | Immutable revisions, reproducible point-in-time snapshots, independent data gates | Publication is blocked on invalid identity, timestamps, units and missing evidence; successful execution is not completeness |
| Senior security engineer | Explicit ownership, default-deny private data, scoped service roles | Use composite owner-aware FKs, FORCE RLS, separate migration/ingest/runtime roles, privacy-safe logs and owner deletion; never trust client-supplied owner |

First principles: source observation is distinct from a calculated metric, which is distinct from an AI claim. Only deterministic validation can create a canonical observation. A model cannot write financial facts or authorize access. Keep the smallest architecture meeting correctness and recovery needs. No Kafka, Spark, warehouse, vector database, or Kubernetes until measured need.

## 2. Target architecture
Provider adapters -> fetch/run ledger -> restricted raw payload staging (only where source terms allow) -> schema/identity/time/unit validation -> quarantine or normalization -> transactional append-only canonical observations -> point-in-time read model -> deterministic metric engine -> evidence snapshots -> research/report read model -> API.
Private workspace/goal/watchlist/request data enters through authorized application use cases, not ingestion. Research and ingestion job types use a PostgreSQL queue/outbox; separate worker roles and quotas; no on-demand model implementation in Phase 3.
Public reference data is shared internally only if licensing permits. No market stream redistribution or client-side broker secrets. Raw payloads can be omitted when rights do not permit retention; retain allowed metadata and explicitly mark reproducibility limitations.

## 3. Logical model, source of truth and grain
Names are planned; preserve existing users/goals IDs and schema_migrations v1. Expand using additive migrations; do not reset databases.
- users: one user per identity issuer/subject pair (current external_subject must be migrated only after provider mapping is defined).
- workspaces: one workspace per id/owner, UNIQUE(owner_id,id).
- goals: existing goal + version, workspace link only after backfill; retain current one-scenario model initially. Historical scenarios are a later additive extension, not duplicate mutable truth.
- watchlists: one list per workspace/owner; items one (owner,list,instrument), unique; owner-aware FK (owner_id,workspace_id) and (owner_id,watchlist_id).
- instruments: one stable UUID per canonical key, kind/currency/distribution; do not use display name as sole key. Provider identity map unique(source_id,external_key); effective date/alias history if provider renames or reuses codes. No automatic merge on fuzzy match.
- sources: one source per stable ID with approved purpose, license/retention review, limits, freshness policy and provenance metadata.
- ingestion_runs: source, scope, requested window, attempts/status, started/finished times, parser version, counts and safe errors.
- raw_payloads: source, run, retrieved_at, SHA256, optional approved storage reference, retention expiry; hash exact bytes before transformation. No personal payloads.
- observations: immutable row per (instrument,source,kind,exchange_date,revision), positive numeric(20,8) with max 1e12, explicit currency, available_at/retrieved_at, raw provenance or allowed metadata, unique natural revision key. Index (instrument,source,kind,exchange_date DESC,revision DESC); separate indexes driven by explain plans.
- research_requests: owner/workspace/instrument/question, UNIQUE(owner,idempotency_key); exact same payload returns same run, changed payload conflicts.
- research_runs: owner/request, version, state, coverage, model/policy version, timestamps. Start with one run per request to match current contract; retries are job attempts, not accidental extra runs.
- evidence: (owner_id,run_id,evidence_id,revision) composite key, source, optional observation revision FK, URI, observed_at/retrieved_at, digest; bind evidence to exact run.
- claims: (owner_id,run_id,claim_id), text, verifier result/version; claim_evidence composite FKs must match owner AND run AND evidence revision; no cross-run citation.
- reports: one immutable publication version per owner/run, calculation version and input snapshot/hash, explicit completeness. Transactionally publish run state, evidence, claims and report together; domain verifies transition, database enforces structural integrity. No report for failed/cancelled runs.
- paper_registrations: owner/instrument/source/registration timestamp, immutable strategy and virtual capital; evaluation as_of and observation references in separate results, never actual trades.
- jobs: one idempotent work item, type, owner where applicable, status, attempts, next_available_at, lease_until, fencing token; explicit failure/dead-letter.
- outbox: event id, aggregate, event type, version, safe payload, created_at, delivered_at. Same transaction as originating domain write; consumers deduplicate. No claim of exactly-once network execution.

## 4. Time, revisions and precision
Exchange date uses Asia/Kolkata trading calendar; store actual instants as timestamptz/UTC. Distinguish event date, provider publication time (when verifiable), first observed/retrieved time, ingestion completion and report as_of. If publication time unknown, use retrieval timestamp as conservative available_at with a flag; never invent a historical availability time. Require both available_at <= as_of AND retrieved_at <= as_of; select highest visible revision. Backfilled histories are valid for retrospective analysis today, not proof of what the system knew in the past. Correction uses transaction/lock on natural key or atomic revision allocation; duplicate hash/value replay is no-op; changed canonical value appends, conflicts quarantine. No mutable overwrites of accepted facts. Record per-source units, decimal scale, currency and adjustment semantics; growth NAV change differs from distribution/total return. Unknown data remains null/unavailable.

## 5. Migration and repository strategy
Use one PostgreSQL 16 CI baseline, existing psycopg adapter style. Implement a checksum-tracked SQL migration runner with advisory lock, transaction per migration, refuse altered applied checksums and unknown versions. Existing v1 lacks checksum; baseline by checking expected schema and explicit verified adoption, not silently marking arbitrary DB correct. Test fresh install, upgrade with existing goal records, second run no-op, interrupted migration rollback, two migrators contention and schema drift rejection. Forward repair or tested backup/restore for irreversible changes; do not auto-down migration that deletes data.
Add pool lifecycle at composition root, bounded wait timeout, transaction-scoped owner setting, rollback/reset before reuse, max connections budget (API replicas * pool cap + workers + admin headroom). No network calls inside transaction. Read-only reference access and owner-scoped private repositories; compare-and-swap writes and atomic idempotency. Do not use owner-session variables as an identity provider or claim RLS defeats a compromised application credential.
Proposed starting limits: pool 2–10 per API process, configurable; query timeout 3s for interactive reads, explicit worker timeout; tune against real host budget. Test pool reuse after error and owner switch. Keyset pagination instead of unbounded list reads.

## 6. Work packages (nonoverlapping ownership)
3A — Database foundation (DB engineer): migration runner, checksum adoption, roles, pooling and UoW, preserve planning. Tests: fresh/upgrade/replay/failure/lock, rollback and pool isolation.
3B — Catalog + workspace (architect): catalog, sources, provider keys, workspaces/watchlists and owner composite FKs; repository round-trips, identity collision, pagination, invalid FKs and cross-owner tests.
3C — Market ingestion (pipeline engineer): provider contracts, bounded HTTP, source registry and rights review, raw metadata, ingest ledger, normalization, retry, incremental watermark with overlap, observation revisions. Start with one verified growth scheme then controlled catalogue subset; fixtures for CI, opt-in bounded live smoke separately; reject malformed or mismatched provider data, 429 and 503 handled without retry storm. No NSE streaming while Upstox authorization/license unresolved.
3D — Research storage + jobs (architect + DB engineer with distinct files): request/run/evidence/claim/report transactions, durable queue/outbox, lease/fencing, retry backoff, cancellation and idempotency, paper registration persistence. Queue infrastructure only, no agent claims generated. SELECT FOR UPDATE SKIP LOCKED only for queue claims; stale workers cannot publish after lease reclaimed. Contract tests for exact citations, race, duplicate delivery and rollback.
3E — Reliability and observability (reliability engineer): reconciliation, deterministic risk snapshot, missing/stale/partial visibility, ingestion coverage and error metrics, replay by as_of and parser version, EXPLAIN ANALYZE, index tuning, controlled load, backup/restore. Audit metadata not raw private payloads. Test source outage/recovery, revision ordering, crash before and after commit, restart and restore.
3F — Data governance and readiness (security engineer): role grants review, RLS tests on every owned table, owner-aware FK bypass attempts, cross-tenant pool reuse, deletion/export design and test with dummy data, retention schedule and provider rights. Verify no secrets/private rows in public reports/logs. Human/independent review remains required before production.

Dependency order: 3A -> 3B -> 3C; 3D can proceed after 3B and observation FK contract freeze; 3E/3F continuous gates, final after integration. Parallel tasks may only edit assigned files; shared migration ordering, schema contracts and merge managed by integrator.

## 7. Data quality contracts
Hard reject: wrong identity/units/currency, nonpositive NAV, invalid dates, future timestamps, conflicting revisions, orphaned evidence, cross-owner associations. Quarantine records with safe reason, source/run and digest; never expose invalid values.
Warn/partial: stale NAV (initial policy 7 calendar days), insufficient continuity, unavailable source, insufficient return window; do not impute. Thresholds are provisional and source/calendar-specific.
Ingestion telemetry: counts fetched/accepted/rejected/duplicate/revised; coverage = accepted expected instruments/dates (denominator explicit), age, error classes, retry count, duration. Reconcile accepted + rejected + duplicate with parsed input; no hidden skips. Redact sensitive payloads from logs.
Research coverage calculated from explicit required data components; verified label requires independent semantic verifier in Phase 5. Phase 3 only enforces metadata and atomic storage.

## 8. Workload and acceptance gates
Planning assumptions, not measured demand: 500 daily instruments x 365 days x 10 years = 1,825,000 base observations upper illustration before revisions; actual trading days and instruments vary. With 10k instruments this grows to 36.5M. Begin unpartitioned and benchmark; partitioning or external object storage only if size/query/recovery/licensing justify. Public raw data storage cost measured before enabling retention.
Targets for controlled staging test, not guarantees: 10, 50, 100 simulated concurrent authenticated clients; ramp and sustained 10-minute sample at 50; zero cross-owner successes, zero silent wrong-fund/duplicate or future data, no lost acknowledged committed writes, >=99% successful valid requests excluding injected faults, p95 indexed snapshot <300ms and planning reads/writes <500ms under declared resource budget. Report actual QPS, p50/p95/p99, error classes, pool saturation, dataset and runner spec. No public provider load tests. No max supported user claim from a bounded run.
Recovery targets initially RPO <=24h, RTO <=60min in staging; measure restore with synthetic data and validate row counts/hashes/RLS. Production targets and backup encryption depend on hosting and review. Verify retry/lease idempotency, duplicate races, migration rollback, and point-in-time replay. Existing ten-account backend regression must remain green.
Exit: documented migrations and schema/ERD, real PostgreSQL repository/integration tests, deterministic ingestion fixtures plus approved bounded live verification where available, quality/recovery and security checks, reviewed constraints, explicit unresolved provider/hosting/privacy blockers. Only after exit start Phase 4 production identity and service deployment. Human PMF gate remains independent.

## 9. References
- PostgreSQL 16 row security: https://www.postgresql.org/docs/16/ddl-rowsecurity.html
- PostgreSQL 16 SELECT locking: https://www.postgresql.org/docs/16/sql-select.html
- Psycopg pools: https://www.psycopg.org/psycopg3/docs/advanced/pool.html

No deployment, real users, data-provider rights or migration execution is claimed by this design document.
