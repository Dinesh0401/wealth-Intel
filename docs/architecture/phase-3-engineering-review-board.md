# Phase 3 engineering review board — 2026-12-04

Baseline c76b705256dd222d9b164022fc984e83060d318b. This is a simulated cross-functional review by the assistant, not independent human sign-off. The plan, code and prior CI evidence are real. No production readiness or product-market fit claim.

## Standing team and ownership

- M1 Principal solution architect: integration contracts, ADRs, risk and exit decision.
- M2 Senior data architect: schema, revision lineage, evidence and workspace models.
- M3 Senior data engineer: provider contracts, approved ingestion scope, quotas and scheduling.
- M4 Senior database engineer: migrations, pool, SQL transactions and query plans.
- M5 Senior data reliability engineer: reconciliation, freshness, performance, restoration and alerts.
- M6 Senior data security engineer: least privilege, ownership, source rights, privacy and retention.
- M7 Senior backend engineer: actual application paths, HTTP, workers, deployment contracts.
- M8 Senior QA engineer: negative tests, concurrent workloads, reproducible evidence and release gate.

Work packages must have nonoverlapping file ownership and reviewed migration order. These roles are perspectives, not separately executed autonomous agents. Do not let the implementer alone declare a release safe; actual external review remains required before production.

## Review conversation and decisions

M1: What fails if the product succeeds in attracting users? M4: Previous 100-client p95 journey was 981.65 ms, and throughput plateaued. Avoid extra database transactions before adding infrastructure. M7: Move goal revision into a single owner-scoped transaction with row lock and domain version checks. M8: Race the same version and require exactly one success.

M3: The fast latest-observation adapter exists but MarketService still calls history. M2: Resolve the exact catalogue mapping, observation kind and reviewed freshness policy, and use the indexed latest lookup. M8: Test that history is never loaded and mismatched data cannot pass.

M5: Earlier 6337 journeys had no errors, but individual endpoint latencies and acknowledged write reconciliation were not measured. M4: Record GET and PUT latency separately; compare persisted goal versions with all successful acknowledgements. M8: Add cross-owner probes under load, and independent 30s and 600s runs. A workflow launch is not a pass.

M6: The synthetic source approval is not permission to redistribute real market data. Queue roles still rely on trusted application identity; production grants and deletion/export are unresolved. M1: Keep live ingestion and production release blocked, but advance internal testing. M2: Exact observation-linked research evidence and publication policy remain required; structural labels do not prove claim truth.

## Review risk register

| Priority | Failure mode | Evidence/impact | Owner | Resolution/status |
|---|---|---|---|---|
| P0 production | Unapproved provider data | No reviewed real source scope | M3/M6 | Block external production ingestion until documented permission and scoped smoke |
| P0 production | Excessive service grants / private data access | CI grants, trusted owner context, no production auth | M6/M7 | Explicit production role matrix, default-deny tests, privacy review |
| P0 production | Misleading AI claims | Structural evidence only | M2/M1 | Exact observation revision link; Phase 5 independent verifier; abstain |
| P1 | Unnecessary goal transactions | Service read then write separately | M4/M7 | Atomic revision in one transaction; concurrent race test |
| P1 | Snapshot still scans full history | MarketService called history | M3/M7 | Wire latest lookup, exact source mapping, kind and freshness |
| P1 | Endurance/latency not established | Prior 30s only, journey not endpoint | M5/M8 | Instrument per endpoint; 30/600s matrix; acknowledge reconciliation |
| P1 | Incomplete restoration scope | Six selected table fingerprints, 10 owner checks | M5 | Seed all private aggregates and queues; verify full schema, restore and recovery policy |
| P1 | Outage/retry amplification | Scheduler cooldown not per HTTP request | M3 | Explicit provider quotas, long Retry-After and worker recovery tests |
| P1 | Missing privacy lifecycle | No owner export/deletion workflow or backup retention | M6 | Design and test deletion/export; retention and backup policy |
| P1 | Unknown customer demand | No verified human pilot | M1 | Independent product discovery; no PMF claim |
| P2 | Goal/workspace backfill | Existing goals independent of workspace | M2 | Add nullable owner-aware link only with explicit policy; preserve existing records |
| P2 | Query/monitor cost at larger scale | 100k synthetic rows only; quality scan unbounded | M4/M5 | Measure larger fixture, plans, pool saturation and reconciliation cadence |

## Implementation in this review

Goal repository revise now locks and reads the owner-scoped goal, invokes domain revise, updates with expected version, and returns the aggregate within a single transaction. Missing/foreign goals still return NotFound; stale writes conflict. MarketService snapshot now uses indexed latest, validates mapped source and kind, rejects mismatched observations and applies source freshness days. Current rights remain gated by the repository; no historical rights reconstruction is claimed.

Benchmark records successful endpoint latency samples separately, cross-owner GET probes, and verifies final versions against all acknowledged updates. Failed journeys remain counted separately; endpoint sample distributions are for successful operations, not a full failure latency distribution. Two independent CI workloads are triggered by the revised workflow (short 30s and 600s sustained at 50 clients); wait for actual results before declaring any target met.

## Phase 3 exit matrix

3A verified core migrations/pool; production role provisioning open.
3B verified catalogue/workspaces; goal backfill and provider alias history deferred.
3C fixture-tested ingestion/scheduling; actual permission, live smoke and strict request quotas open.
3D fixture-tested research persistence/queue/paper registration; observation-linked evidence, actual worker deployment and semantic verifier open.
3E short benchmark and limited restore verified previously; improved benchmark and 600s run require verification; full restore, RPO and production observability open.
3F governance/security is not complete. Prior CI isolation is necessary but insufficient for release.

Decision: GO for controlled internal engineering and governance implementation; NO-GO for public V2 production, live market ingestion or financial recommendation claims. Do not mark Phase 3 complete solely because the short workflow passes. Next: inspect new benchmark evidence, profile remaining bottleneck, implement 3F role/retention/export/deletion contracts and verify. Keep the public static beta separate.

## Observed verification
Regression run 47334160392 completed successfully: 72 passed in 9.18s. Includes atomic goal revision race, indexed market use-case contract and existing PostgreSQL security/research/ingestion regressions. Independent benchmark matrix run 47334238656 was triggered; neither duration was verified when this entry was recorded. Do not substitute prior benchmark results for this revised code.
