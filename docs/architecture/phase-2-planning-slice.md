# Phase 2 — Planning vertical slice

## Status and boundaries
Initial implementation of the V2 hexagonal backend, not a deployed public multi-user application. Phase 1 empirical discovery remains open. This slice intentionally implements one complete aggregate before expanding to other domains.

## Implemented
- Planning domain: immutable Goal aggregate, Money and Scenario value objects, Decimal calculations, version checks.
- Application layer: owner-scoped Create/Get/List/Update/Delete Goal use cases and GoalRepository port.
- Infrastructure: real PostgreSQL schema and SQL repository adapter with transaction-scoped owner context, row-level security, non-superuser runtime role, parameterized statements and optimistic locking.
- HTTP: FastAPI request validation, authenticated principal injected by an authentication port, cache-control no-store, explicit 401/404/409/422 behavior.
- Composition: bootstrap builds the application using concrete adapters without framework dependencies in the core.

## Test methodology
Ten synthetic accounts use individually generated opaque credentials and a disposable PostgreSQL database in CI. Requests traverse an actual loopback Uvicorn HTTP server. Accounts are created only by the test harness. Concurrent goal creation/update, owner-scoped listing, all 90 ordered cross-owner pairs with GET/PUT/DELETE, client-supplied owner rejection, invalid/missing credentials, stale-version conflicts, independent PostgreSQL RLS checks, server restart and deletion are exercised. The test credential adapter is NOT suitable for production authentication and is not exposed via any signup route.

## Trade-offs
The first slice uses explicit SQL with psycopg rather than introducing an ORM before the domain contract stabilizes. The initial migration is SQL rather than an Alembic revision. These are provisional choices; evaluate Alembic, pooling, migration rollback and schema evolution in Phase 3. The initial model supports INR, a single scenario per goal and capped goal listing. It does not yet implement the full workspace/scenario schema, watchlists, real identity provider, rate limiting, encryption/retention review, production deployment, frontend migration, or independent penetration testing. RLS owner context is assigned by trusted application code; it is defense in depth, not a substitute for service authorization or protection against a compromised database credential.

## Next work
1. Complete domain contexts and contract tests for instrument catalogue, observations, evidence, claims and research lifecycle.
2. Phase 3: migration tooling, database constraints, connection pooling, persistence and integration tests.
3. Phase 4: real external identity integration, tenant security, authenticated API hosting and operational controls.
4. Keep the current Pages beta available; do not imply the public site has login until the real backend and frontend are connected.
