# Wispbyte free host rehearsal

Startup file: main.py. Python standard library only. Leave optional packages and requirements file empty if the control panel permits. Server port is read from SERVER_PORT or PORT; fallback is the current allocated port 15397. Do not add any broker tokens, secrets, real market data or licensed historical inputs.

The service runs fictional ingestion, retains up to 2,000 timestamp groups after cleanup in .wealthintel-runtime, and exposes only GET / and /health with synthetic readiness. All other paths return 403. No private HTTPS ingress or real quote feed has been established. Do not send authentication over plaintext HTTP. Keep files not in the repository when deploying to preserve the synthetic database. Do not commit runtime files.

Expected console: WEALTHINTEL_SYNTHETIC_HOST_STARTED. Expected readiness: status ready, source SYNTHETIC_ONLY, is_live false, private_access not_configured. Verify actual provider port reachability and uptime separately. The free provider requires periodic dashboard login and may stop the service. Never interpret synthetic timestamps as market data.

## Android cloud status and safe ingress verification

In Wispbyte create a free subdomain assigned to the server. Open its actual HTTPS URL with /health appended, without the raw port. Do not assume the name is available or a certificate has been issued. A successful browser TLS response establishes browser-to-edge connectivity only; it does not establish encrypted origin transport or owner-only access. Android cloud status accepts a single-label wispbyte.app HTTPS host on default port 443, disables redirects, sends no credentials and checks the synthetic readiness schema. If Wispbyte assigns a different domain, review it before extending this allowlist. Private quote endpoints remain denied until a secure ingress is established. The raw listener limits concurrent handlers and sets a five-second socket inactivity timeout; this is not comprehensive DDoS protection. Enable Wispbyte account 2FA and do not store financial data or broker secrets on this rehearsal host.

## Startup diagnosis

A bounded internal HTTP probe requests /health on loopback after startup and prints WEALTHINTEL_LOCAL_HTTP_PASS or WEALTHINTEL_LOCAL_HTTP_FAIL. PASS confirms the local worker and HTTP response only. If the browser still times out, report the allocated TCP port, node and local HTTP PASS to Wispbyte support and ask whether inbound HTTP is enabled for that allocation. Do not share passwords or enable quote endpoints. No external requests are performed by this probe.

## Cloud-first Android behavior

The Android app defaults to the assigned wealthintel.wispbyte.app HTTPS health URL and no longer launches the phone's localhost dashboard from its live-market button. The button reports that cloud live market access is not enabled. On HTTPS failure, it distinguishes invalid address, DNS, TLS, timeout and connection failure, then checks TCP connectivity to the assigned port 15397 without sending application data. TCP success is not evidence of HTTP or TLS success. The raw port remains non-sensitive readiness-only. Do not transmit credentials or enable cleartext or disable certificate verification. Wispbyte subdomain assignment is DNS only until TLS ingress is independently confirmed.

## Paired simulation lab (not production authentication)

The Android cloud market lab uses signed requests and responses with HMAC-SHA256, a boot epoch, 30-second clock window, random nonce and bounded replay cache. TLS verification remains enabled at the client; this protocol does not encrypt origin traffic or provide real account security. Only fictional values and already-public report metadata are allowed. The real market endpoints remain blocked. To activate this rehearsal only, create a fresh 32-byte random key (64 lowercase hexadecimal characters using a cryptographic password generator) in .wealthintel-runtime/pairing.key, mode 0600, using the owner-only file manager. Do not commit, paste in chat, reuse a broker token, or put it in logs. If the panel cannot set owner-only permissions, leave pairing disabled. Restart to load it. Enter the same key in the Android lab; six foreground snapshots at ten-second intervals, no persistent Android key storage. Clock sync is required. Rotate by replacing the file and restarting. Broker auth is separate and not supported on this host until independently approved.
