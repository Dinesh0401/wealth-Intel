# WealthIntel V2 restricted live staging

This is a deployment target, not a deployed service. Existing GitHub Pages remains the static beta. Do not route real customer data or market feeds to staging.

## Required accounts
Use a dedicated empty PostgreSQL 16 database (e.g. Neon free tier within quota), and a Render free web service. Render free services may sleep and are not an always-on worker host. No paid service is required by render.yaml. A direct TLS PostgreSQL connection is required for the application pool and migrations; do not use a transaction-mode external pooler with the current session reset implementation.

## Provisioning (trusted operator)
1. Create a dedicated synthetic-data-only database. Keep the administrator credential outside the web service. Set WEALTHINTEL_MIGRATION_DSN in a trusted operator environment, then run from repo root:
   PYTHONPATH=backend/src python -m wealthintel.infrastructure.migrations --directory backend/migrations
2. Create a restricted login role (NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT) with a strong generated password. Grant CONNECT on the dedicated database, USAGE on public, and SELECT, INSERT, UPDATE, DELETE on public.goals only. Do not grant table ownership, administrator role membership, users access, CREATE on public, or access to other private tables. Verify role grants before deploy. Use an administrator to insert one synthetic users row with a random UUID and unique synthetic external_subject. No real identities.
3. Generate a random 32-byte URL-safe token using Python secrets.token_urlsafe(32); store it privately. Calculate SHA-256 hex of the token. The actual token is not stored in the repo or deployment configuration. Store only its digest and the synthetic owner's UUID in Render's protected environment settings. Do not paste the token or DSN into chat or client JavaScript.
4. In Render dashboard, create a Blueprint from Dinesh0401/wealth-Intel on main, using render.yaml. Confirm the free plan; fill WEALTHINTEL_APP_DSN with the restricted direct TLS connection string, WEALTHINTEL_STAGING_TOKEN_SHA256 and WEALTHINTEL_STAGING_OWNER. WEALTHINTEL_MODE is set to restricted-staging. Manual deployment only.
5. Verify the actual generated HTTPS service URL: /health is process liveness; /ready checks database availability, restricted runtime role and goal RLS. GET /v1/goals without a token must be 401. With Authorization: Bearer <private token>, create and read a fictional goal, restart service, re-read, then delete it. Never use actual financial data. No browser CORS or frontend integration is enabled, no public signup, no production identity or research endpoint. If an external smoke fails, stop the deployment and review logs without publishing private data.

The staging token is a single operator credential, not production user authentication. Rotate it after the test. Production launch requires dedicated identity, quotas, security review, full retention/recovery, approved provider data and frontend integration. Do not expose the database administrator DSN. No cloud resources are created by a GitHub commit alone.
