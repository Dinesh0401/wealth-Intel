# Phase 3A/3B cross-team review gate

Review baseline: af7a0a9f7d8e9fa79d378a8a2d1a015770a38aa9.
Method: simulated senior data architect, database/pipeline/reliability/security engineers plus software architecture, backend and QA perspectives. This is a code and CI review by the assistant, not sign-off by independent human engineers.

## Findings and corrective implementation
| Review | Finding | Severity | Resolution |
|---|---|---|---|
| Data governance | Catalogue registration could supply approved status and raw-retention permission. | P0 before live ingestion | Migration 003 requires review reference/time for nonpending sources; registration only pending; separate reviewer adapter and column-level CI role grants; revocation and future/old decision checks. |
| Data identity | Multiple provider keys could hydrate in a different order than the original aggregate. | P1 | Canonical ordering in Instrument; round-trip test. |
| Database consistency | Catalogue hydration performs two queries at default read-committed isolation. | P1 | Read-only repeatable-read transaction for reference reads. |
| Backend completeness | Watchlist creation/change existed but no paginated list or version-checked independent deletion. | P1 | Repository port, application use cases, owner check, keyset list, CAS deletion, conflict type in domain. |
| Security | Existing owner FKs, FORCE RLS, restricted runtime grants and pool context reset. | Pass with existing scope | Retest existing cross-owner and rollback tests. |
| Product architecture | Goal/workspace association not implemented. | Explicit deferred integration | Preserve existing goals; design nullable/additive owner-aware association and reviewed backfill before enabling workspace deletion semantics for goals. Do not guess users' intended grouping. |
| Reliability | Real source approval, historical rights decisions, recovery and load not established. | Open milestone dependencies | Phase 3C only ingests reviewed scope; Phase 3E/3F handle recovery, performance, production grants and governance history. |

Migration 003 is additive; never alter applied 001/002 checksums. If an existing source has undocumented approval, migration rejects it rather than fabricating a review. Source review reference is an administrative provenance field, not independently verified legal permission. Tests use synthetic review decisions only. Production roles are not provisioned by this change. Catalogue key ordering has no financial semantics. Watchlist deletion does not delete goals.

## Gate
Run full PostgreSQL CI with migrations 001–003 and distinct app, catalogue writer and source-review roles. Verify source self-approval denied, approved fixture round-trip, revocation, stale/future review rejection, multi-provider identity, cross-owner list/delete, stale version deletion, existing ten-account planning regression, and prior migration/transaction tests. Proceed to Phase 3C only if these gates pass. No live provider approval or data ingestion is implied.

Phase 3C must evaluate source rights before ingesting, retain raw bytes only when explicitly allowed, store hashes/ledger metadata, validate identity, timestamps and values, append revisions rather than overwrite facts, and enforce point-in-time queries. Do not introduce Kafka, Spark or paid APIs without a measured requirement.
