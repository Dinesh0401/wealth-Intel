# Wispbyte free host rehearsal

Startup file: main.py. Python standard library only. Leave optional packages and requirements file empty if the control panel permits. Server port is read from SERVER_PORT or PORT; fallback is the current allocated port 15397. Do not add any broker tokens, secrets, real market data or licensed historical inputs.

The service runs fictional ingestion, retains up to 2,000 timestamp groups after cleanup in .wealthintel-runtime, and exposes only GET / and /health with synthetic readiness. All other paths return 403. No private HTTPS ingress or real quote feed has been established. Do not send authentication over plaintext HTTP. Keep files not in the repository when deploying to preserve the synthetic database. Do not commit runtime files.

Expected console: WEALTHINTEL_SYNTHETIC_HOST_STARTED. Expected readiness: status ready, source SYNTHETIC_ONLY, is_live false, private_access not_configured. Verify actual provider port reachability and uptime separately. The free provider requires periodic dashboard login and may stop the service. Never interpret synthetic timestamps as market data.
