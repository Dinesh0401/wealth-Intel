# WealthIntel V2 — Product and architecture blueprint

Status: proposed target architecture. The currently deployed beta is a static-first PWA with scheduled public research and local user state. This document does not claim that a multi-user backend, PostgreSQL, authentication or on-demand AI has been deployed.

## 1. Product discovery (first principles + YC)
Problem hypothesis: beginner Indian investors struggle to turn fragmented, dated and sometimes misleading information into understandable investment research and realistic financial plans.
Initial user: a self-directed beginner investor; not an active trader or a regulated advisor.
Core jobs: understand a fund; request evidence-backed research; create and revisit a savings goal.
Interview 10–20 prospective users about actual recent decisions, current tools, recurring frustrations and alternatives. Test the three journeys before broad launch. Do not treat signup counts or AI-generated output as validation.
Proposed pilot measures: task completion, time to first useful result, repeat use after seven days, source coverage, factual error rate, reported usability issues. Collect telemetry only with appropriate disclosure and consent. Targets are hypotheses, not observed results.
Non-goals: order execution, guaranteed returns, personalized buy/sell advice, always-on real-time quotes without licensing, and a marketplace of agents.

References:
- YC essential startup advice: https://www.ycombinator.com/library/4D-yc-s-essential-startup-advice
- YC MVP planning: https://www.ycombinator.com/library/6f-how-to-plan-an-mvp
- Alistair Cockburn, Ports & Adapters: https://alistair.cockburn.us/hexagonal-architecture/

## 2. Architecture decisions
- ADR-V2-001: DDD for bounded contexts and domain language; hexagonal (ports and adapters) architecture for dependency boundaries within the backend.
- ADR-V2-002: Modular monolith deployed as HTTP API and separate background worker processes from one codebase. No per-agent microservice. Split only with measured load, availability or ownership requirements.
- ADR-V2-003: React + TypeScript mobile-first PWA; FastAPI + Python; PostgreSQL; SQLAlchemy and Alembic. Use a component design system and generated OpenAPI client. Hosting and cost require separate validation. Existing Pages deployment remains a beta during migration.
- ADR-V2-004: PostgreSQL job table and transactional outbox first, not Kafka. Lease jobs, retry with bounded backoff, use idempotency keys, reclaim expired leases, record terminal failures. Add an external queue or cache only after measuring a bottleneck.
- ADR-V2-005: Provider adapters, deterministic financial computation and model-independent evidence validation. The LLM plans and explains; it cannot write canonical observations or execute orders.
- ADR-V2-006: Server-authorized owner-scoped commands and queries; no browser broker secrets; no financial details sent to a model by default.
- ADR-V2-007: Explicit stale, partial and unavailable states. Never promote an old report to fresh or replace absent metrics with zero.

## 3. System context and containers
Mobile PWA -> HTTPS API -> application use cases -> domain + outbound ports.
API -> PostgreSQL through repository adapters.
Research worker -> same application use cases -> public data provider adapters, LLM adapter, evidence repository.
Worker publishes job state and results; clients initially poll owner-authorized endpoints. SSE may be added if measured UX requires it.
Public reference observations can be shared; personal goals, watchlists, requests and reports are owner-scoped. Broker integration stays separate and private, disabled until authorization and licensing requirements are met.

## 4. Domain model
Bounded contexts:
- Identity & Workspace: User, Workspace, Watchlist, WatchlistItem; authentication provider is external.
- Instrument Catalog: Instrument, SchemeIdentity, Source; canonical identity is independent of vendor identifiers.
- Market Data: Observation, ObservationRevision, DataAvailability. Dates, units, currency, source and availability time are explicit.
- Financial Planning: Goal aggregate, Scenario, Projection; hypothetical projections are not balances or promises. Monetary values are Decimal; rounding at output boundary.
- Research Intelligence: ResearchRequest, ResearchRun aggregate, ToolEvent, Evidence, Claim, Report. Status transitions queued -> running -> completed/partial/failed/cancelled. Completion requires validated evidence; coverage remains a separate dimension.
- Portfolio Analysis: Allocation, ReturnSeries, RiskMetric, Experiment; dates aligned, benchmark explicit and training/holdout separated.
- Paper Tracking: VirtualExperiment and immutable Registration; no orders; evaluate only future observations relative to registration.

Value objects: Money(amount,currency), Percent, InstrumentId, SourceRef, ExchangeDate, EvidenceRef, AsOf, OwnerId. Domain invariants: positive NAV; no future observation; missing != zero; no cross-date metric mixing; claim cites an existing evidence revision; no cross-owner access; weights sum to one; no hypothetical result represented as actual balance.

## 5. Logical PostgreSQL model
UUID PKs unless otherwise stated. All owned tables include owner_id; composite owner-aware foreign keys or equivalent enforced repository and RLS constraints protect ownership. Public reference data is separated from private rows.

users(id, external_subject UNIQUE, created_at)
workspaces(id, owner_id, created_at)
goals(id, owner_id, workspace_id, name, target_amount NUMERIC(24,8), currency, target_date, created_at, version)
scenarios(id, owner_id, goal_id, monthly_contribution NUMERIC(24,8), annual_return NUMERIC(16,10), assumptions_json, created_at)
instruments(id, kind, canonical_key UNIQUE, display_name, currency)
instrument_sources(instrument_id, source_id, external_key, UNIQUE(source_id,external_key))
sources(id, name, terms_review_status, origin)
observations(id, instrument_id, source_id, observation_date, kind, value NUMERIC(28,12), retrieved_at, available_at, revision, payload_hash, UNIQUE(instrument_id,source_id,observation_date,kind,revision))
watchlists(id, owner_id, workspace_id, name)
watchlist_items(watchlist_id, owner_id, instrument_id, UNIQUE(watchlist_id,instrument_id))
research_requests(id, owner_id, workspace_id, instrument_id, question, idempotency_key, created_at, UNIQUE(owner_id,idempotency_key))
research_runs(id, owner_id, request_id, status, coverage_state, model_version, policy_version, started_at, completed_at)
tool_events(id, owner_id, run_id, sequence, tool_name, status, duration_ms, UNIQUE(run_id,sequence))
evidence(id, owner_id, run_id, source_id, observation_id nullable, source_uri, observed_at, retrieved_at, content_hash, revision)
claims(id, owner_id, run_id, text, verification_state)
claim_evidence(claim_id,evidence_id,owner_id, UNIQUE(claim_id,evidence_id))
reports(id, owner_id, run_id, version, published_at, report_json, UNIQUE(run_id,version))
jobs(id, kind, owner_id nullable, request_id nullable, status, attempts, available_at, lease_until, idempotency_key UNIQUE)
outbox(id, event_type, aggregate_id, payload, created_at, delivered_at)
paper_experiments(id,owner_id,instrument_id,registered_at,strategy,virtual_capital,currency,status)

Indexes: owner/date on owned tables; instrument/date/source on observations; status/available_at on jobs; run/sequence on events; run/version on reports. Store UTC timestamps separately from exchange observation dates. Raw payload retention follows source license and privacy constraints. Corrections append revisions instead of overwriting source facts. Schema is logical design, not a deployed migration.

## 6. Ports and API contracts
Inbound use cases: CreateGoal, UpdateGoal, AddWatchlistItem, SearchInstruments, GetInstrumentSnapshot, RequestResearch, GetResearchStatus, GetResearchReport, CancelResearch.
Outbound ports: GoalRepository, InstrumentRepository, ObservationRepository, ResearchRepository, JobQueue, MarketDataProvider, FilingProvider, NewsProvider, LanguageModel, Clock, UnitOfWork.
Adapters: HTTP controllers, PostgreSQL persistence, MFapi, approved filings/news providers, Ollama/approved hosted inference, worker scheduler and test doubles.
Core imports no FastAPI, ORM, network SDK or LLM client.

REST v1 examples:
POST /v1/goals; GET/PATCH /v1/goals/{id}; DELETE /v1/goals/{id}
GET /v1/instruments?q=; GET /v1/instruments/{id}/observations
GET/POST /v1/watchlists; POST/DELETE /v1/watchlists/{id}/items/{instrument_id}
POST /v1/research/requests -> 202 + job ID; GET /v1/research/requests/{id}; GET /v1/research/requests/{id}/report; POST /v1/research/requests/{id}/cancel
All private endpoints authenticate and authorize owner access, use schema validation, structured errors and bounded page sizes. Research submissions require idempotency keys and quotas.

## 7. Agent workflow
User question -> scope/policy validation -> persisted request -> enqueue -> worker lease -> bounded plan -> read-only tools -> normalize and validate evidence -> deterministic metrics -> draft claims -> citation verification -> publish report or partial/abstain -> client observes status. Each tool has explicit input/output schema, timeout, budget and permission. External content is untrusted. No arbitrary code execution or trade tools. No fabricated fallback output. Model completion is not a proof of correctness.

## 8. Code organization
apps/web/ (features, pages, components, API client)
backend/src/wealthintel/modules/{identity,catalog,market,planning,research,portfolio}/
Each module: domain/, application/ (use cases + ports), adapters/ (HTTP, persistence, providers).
backend/src/wealthintel/bootstrap/ (dependency wiring), worker/, migrations/
tests/{unit,contract,integration,e2e,security,architecture}/
Architecture tests prohibit forbidden imports and cross-context repository access.

## 9. Incremental delivery
1. Domain and contract tests plus PostgreSQL migrations and isolated integration tests.
2. Authenticated goals/watchlists vertical slice; migrate local state only on explicit user action.
3. Instrument search and source-aware market snapshot slice; provider limits and stale state.
4. On-demand research job slice, evidence and report APIs, retry/idempotency/ownership tests.
5. Mobile React experience and real-user pilot; maintain previous beta until acceptance.
6. Release candidate gates: real-device usability, accessibility, threat model, tenant isolation, dependency/security checks, load test and restore drill, data licensing/regulatory review and incident/runbook readiness. No claim of production readiness until these pass.
