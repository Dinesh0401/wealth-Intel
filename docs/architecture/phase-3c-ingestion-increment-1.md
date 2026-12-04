# Phase 3C — Increment 1: controlled NAV ingestion foundation

Implemented after the Phase 3A/3B review gate passed (46 tests, run 47325854905). Migration 004 adds a successful batch ledger, exact provider mapping FK, canonical observation revisions, immutable-row trigger, and point-in-time index. MFapi-shaped input is validated from bytes; no network call, no real provider approval, no raw bytes retained.

- A trusted retrieval adapter must supply actual retrieval time; this increment uses synthetic fixtures only. Provider availability time is unknown and conservatively equals retrieval time.
- Exact scheme code/name, canonical DB identity, source rights and review metadata are checked before storage. Source review and ingestion adapters share a transaction advisory lock. This convention depends on trusted role usage; production grants and database-side governance enforcement remain pending.
- SHA-256 identifies exact input bytes. Same input at the same timestamp is idempotent. A later unchanged batch records duplicate counts; a changed value appends a revision. Older or ambiguous retrievals are rejected for the instrument/source, including after duplicate-only batches. Accepted batches and observations commit atomically.
- Current source revocation prevents repository serving and further ingestion. This is not a licensing determination or comprehensive historical rights audit. Raw SQL access by trusted roles must remain restricted.
- CI uses separate synthetic catalogue, source review, ingestion and API roles. Tests cover malformed values/identity/date, concurrent replay, revision history, both time cutoffs, out-of-order data, direct mutation denial and source revocation.
- Initial CI 47326420109: 56 passed in 7.52s. A further monotonic batch guard has been added; its final CI is 47326503153.

Remaining Phase 3C: review actual provider terms and permitted purpose/retention; bounded HTTP retrieval adapter with retry/backoff; actual approved-source smoke; incremental watermarks and overlap; failed-run/quarantine ledger; source-specific freshness/coverage reconciliation; timestamp provenance and multi-instrument batch policies. No paid API, public provider load test, production deployment or live ingestion claimed.
