# Phase 3B — Catalogue and private workspace

Status: implementation in repository; verify the associated PostgreSQL CI before marking complete. No production deployment.

## Migration 002
Adds sources, instruments, instrument_sources, workspaces, watchlists and watchlist_items. Existing goals and users are unchanged. Canonical keys and (source_key,external_key) are unique; provider mapping collisions abort the whole insert. Source rights default pending and raw retention defaults false; no actual source approval or licensed feed is implied. Supported currency INR. Workspace and watchlist foreign keys include owner IDs. All three private tables use FORCE RLS. Watchlist position is bounded to 1–100 and unique within the list.

## Adapters
CatalogueReader uses owner-free read-only transactions, exact provider lookup, literal case-insensitive substring search and UUID keyset pagination. CatalogueWriter requires a separate role and writes an instrument and all provider keys atomically. CI role grants demonstrate separate read/write privileges; actual production grants are not deployed. Source policy registration is privileged, and approval decisions must come from reviewed evidence. Provider rename/alias history and source policy updates are future work.

WorkspaceService and WorkspaceRepository enforce owner-scoped reads and changes. Watchlist changes use optimistic compare-and-swap, and replacement of item rows is transactional. Consistent aggregate reads use a single SQL statement. Workspace deletion cascades to watchlists/items, not existing goals, because goals are not linked to workspaces yet; linking requires a separate migration and explicit backfill policy. No frontend endpoint or production account creation is included.

## Verification
Real PostgreSQL tests use synthetic catalogue records and ten test owners, including exact identity lookup, duplicate rollback, missing source, keyset pagination, denied writer/runtime operations, cross-owner reads/deletes, composite foreign key forgery, no-owner visibility, concurrent CAS conflicts and failed-item rollback. Migration upgrade test starts at v1 with an existing goal and applies actual migration 002. Phase 3A tests intentionally pin their historical v1 migration fixtures so their synthetic failure migrations remain independent of current schema; the existing planning HTTP regression uses the full migration chain.

## Next
Phase 3C: ingestion ledger and raw metadata, approved source selection, provider adapter, validation, canonical observation revisions, point-in-time queries, bounded live verification. Actual provider rights, production roles, authentication, goal/workspace backfill, broader load and recovery testing remain pending. No user financial data or external market calls were made in this milestone.
