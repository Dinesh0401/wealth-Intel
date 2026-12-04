# WealthIntel — Architecture v0.6

## Product scope
Read-only, anonymous financial research and personal planning. Public data snapshots are shared; personal scenario inputs and paper experiments stay in the browser. The beta is not a trading, advisory, account-custody, or real-time brokerage product.

## Domain boundaries
| Context | Entities / values | Invariants |
|---|---|---|
| Market research | Scheme identity, NAV observation, dated return, drawdown | Positive NAV; matching scheme/date; no future data; missing metric is null, never zero |
| Company research | Company, headline lead, source, coverage status | Indexed headlines are not audited financial statements; each lead carries timestamp and provenance |
| Intelligence | Research run, tool action, evidence record, availability | Unique evidence IDs; bounded tools; no trade actions; successful execution does not imply full coverage |
| Planning | Goal, contribution scenario, projected cash coverage | Hypothetical assumptions; no actual balance or guaranteed return |
| Paper experiment | Registration date, virtual capital, strategy | No orders; evaluation only after registration; local persistence is not independent proof |

## Architecture decisions
- ADR-001: Modular monolith, not premature microservices. Existing browser calculations and scheduled public-data jobs remain isolated from the private broker service.
- ADR-002: Separate domain projection from rendering. `src/research-domain.js` is a pure read-model boundary with explicit missing/stale/partial states. Browser view consumes validated snapshots; provider payloads are not trusted as financial conclusions.
- ADR-003: Keep mobile navigation in TypeScript with a shipped JS counterpart. Inline release bundles prevent mixed-version assets. Regression tests enforce bundle parity.
- ADR-004: Public read-only repository reports, local user inputs, no client broker secrets. Shared report requests are deduplicated for 30 seconds; refresh and failure paths are explicit.
- ADR-005: Progressive disclosure. Overview, Markets, Research, Plan and More are primary destinations; advanced research and diagnostics stay secondary.
- ADR-006: CI-gated prerelease. Unit/domain tests, strict TypeScript, Python integrity checks and mobile browser checks must pass before creating a GitHub prerelease.

## Runtime flow
Provider → scheduled ingestion → evidence validation → bounded model/tool execution → public JSON report → research-domain projection → UI.
User inputs → local calculators / paper experiment → local rendering or explicit export.
Broker streaming → separate private Python service (authorization still blocked).

## Next architecture increment
Before a multi-user production launch, introduce authenticated API boundaries and a relational store with tenant isolation. Candidate tables: users, goals, scenarios, instruments, observations, sources, research_runs, evidence, tool_events and experiments. Use decimal numeric types for persisted financial values, UTC timestamps plus exchange dates, unique instrument/date constraints, immutable evidence revisions, idempotent jobs, retention and access controls. This database/authentication design is planned, not implemented. No account signup or user financial information should be collected until privacy and security controls are independently reviewed.

## Operational launch gates
Provider licensing and jurisdictional compliance; source coverage and rate-limit monitoring; threat model and independent security review; backups/restore, telemetry consent, abuse limits; real-device usability and accessibility testing; load tests; support and incident response. The current beta does not satisfy all of these gates.
