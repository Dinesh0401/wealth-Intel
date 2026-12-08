# Private live NSE market feed

The public GitHub Pages app is an educational research workspace. This separate, owner-only application uses the Upstox V3 LTPC WebSocket for personal market-data access. It never uploads quotes, credentials, or broker data to GitHub. Do not share this server, expose it to the internet, or use its data for a public educational or paper-trading platform.

## Setup

1. Sign in to your own Upstox account and generate a read-only Analytics Token under Developer Apps → Analytics. Review the current API usage policy first. The token is free according to the current documentation; never paste it into a chat, public repository, browser developer console, or GitHub Actions.
2. On a trusted computer, clone or update this repository and open a terminal in its root.
3. Run:

```sh
python -m pip install -r private_live/requirements.txt
python -m unittest discover -s private_live -p "test_*.py" -v
python private_live/app.py
```

Enter the token at the hidden local prompt. Open http://127.0.0.1:8765 and use the printed username and randomly generated session password. The token stays in process memory only. The server listens only on loopback.

## Phone access

For your own trusted phone, use a private encrypted network such as Tailscale. Sign in on both devices, restrict access to your own devices, and run `tailscale serve 8765` on the computer. Open the private HTTPS address printed by Tailscale on your phone and use the local dashboard credentials. Do not enable Funnel, port forwarding, or public access. Keep the computer and stream running. Check your broker's data terms before using any remote display.

## Interpretation

The feed is read-only. Live ticks are received over WebSocket; the browser refreshes its view every second. Initial snapshots, stale trades, closed sessions, missing market status and connection failures are distinguished. The sample watchlist contains two indices and four stocks. Instrument identifiers and entitlements still need validation against the actual account. There are no order endpoints or trading strategies in this module.

## Verification boundary

Automated tests use fixtures, not actual credentials. A live integration test requires your authorization and an eligible market session. No live feed is claimed before a valid tick arrives.

- [Analytics Token](https://upstox.com/developer/api-documentation/analytics-token/)
- [V3 market feed](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/)
- [Usage policy](https://upstox.com/developer/api-documentation/api-usage-policy/)
- [Private HTTPS access](https://tailscale.com/docs/reference/tailscale-cli/serve)

## Synthetic scheduler and cloud rehearsal

While broker authorization is unavailable, run the isolated scheduler with a dedicated, disposable SQLite file:

```sh
python private_live/synthetic_scheduler.py --db synthetic.db --count 10 --interval 10 --cycles 3
```

Run the command again to resume after the last committed synthetic timestamp. Omit `--cycles` only for a continuous local rehearsal; the database grows with each batch. All prices and timestamps are simulated, not market observations. Never use this database for investment decisions or merge it with live market data.

The [synthetic cloud workflow](https://github.com/Dinesh0401/wealth-Intel/actions/workflows/synthetic-cloud.yml) can be dispatched manually and is scheduled daily at 03:17 UTC (08:47 IST). It uses an ephemeral runner database, no credentials, and checks 80 synthetic tick rows across four batches. This is a bounded cloud test, not a persistent cloud database or an always-on live service. Real cloud ingestion remains disabled pending provider authorization and permitted-use review.

## Owner-only synthetic API and Android viewer

Start the scheduler against a dedicated synthetic database, then run the following in a second terminal:

```sh
python private_live/synthetic_api.py --db synthetic.db
```

Use the printed session password with username `owner`. The API binds to loopback on port 8766, serves only `/api/synthetic/latest`, and labels every response as synthetic, never live. The SQLite file persists across process restarts on the same disk. Do not commit it or use it for real data.

For your trusted phone, configure private HTTPS on your own network (for example, Tailscale Serve on port 8766; no Funnel). In the Android beta, tap **Private synthetic market**, enter the exact private HTTPS snapshot URL and the session password, and fetch the snapshot. Do not enter the Upstox token. The Android viewer refuses plain HTTP, redirects and responses not explicitly labeled synthetic. It does not persist the session password.

This is an owner-operated rehearsal. A durable hosted volume, persistent cloud service and physical-device verification are not provisioned by these changes.

## Local authorization gate and optional archive

Run the following only on your own trusted device after Upstox resolves the account authorization issue:

```sh
python private_live/smoke_upstox.py --local
python private_live/app.py --archive-dir "$HOME/wealthintel-private"
```

The first command prompts for the token locally and prints only fixed diagnostic labels, never a signed URI or quote. Hosted CI is now fixture-only to avoid repeated unauthorized calls and keep broker credentials out of routine cloud builds. If you previously configured a repository Analytics Token secret, remove it yourself in GitHub settings when no longer needed; do not share it in chat. The second command is optional and prompts for the token again. It stores only sampled, validated live observations in an owner-only directory outside the repository. It records trade, reception and sampling timestamps, deduplicates by instrument and trade timestamp, and refuses initial, stale, synthetic, disconnected and closed-session values. This is a one-second sampled observation archive, not lossless tick history or OHLC candles. It is never uploaded and cannot be used to establish historical coverage before capture began. Protect the directory with owner-only OS permissions (including ACLs on Windows), disk encryption and private backups. Do not expose the server to other users or deploy it to public hosting. Actual recording, token authorization and phone testing require an eligible account and owner-operated device. No cloud host is provisioned.

## FYERS alternative (non-trading personal app)

Official documentation: https://fyers.in/api-docs/v3/getting-started/create-an-app/individual-app/ and https://fyers.in/api-docs/v3/api/websockets/data-socket/data-socket-symbol-update/. FYERS advertises market data at no API subscription fee; account eligibility and charges are separate. Create an individual non-trading app and follow the official authentication flow (https://fyers.in/api-docs/v3/api/authentication/individual-app/authentication-flow). Never paste credentials into chat or public CI.

Install in a separate local environment:

```sh
python -m pip install -r private_live/requirements-fyers.txt
python private_live/app.py --provider fyers
```

Enter your app ID and access token at the local prompts, then open the printed loopback address. The adapter uses official SymbolUpdate messages, NSE/BSE cash session status and conservative timestamp checks. Initial, duplicate, stale and session-unknown values cannot claim live status. No orders, no automatic credential switching, no public distribution, and no FYERS archive until retention permission is confirmed. Symbol entitlement, SDK connection and token lifecycle require real-account verification. The server remains owner-operated, not 24/7 hosted. Do not use the feed for a public app.

### Owner-operated OAuth login (no token sharing)

After creating the FYERS non-trading app with the recommended FYERS redirect URL, run on a trusted owner-operated device:

```sh
python -m pip install -r private_live/requirements-fyers.txt
python private_live/app.py --provider fyers --fyers-login
````
Enter the App ID locally. Open the official login URL printed by the CLI in your browser, authenticate with FYERS, and copy the full returned redirect URL into the hidden CLI prompt. Enter the App Secret in the next hidden prompt. State, origin, callback uniqueness and the official HTTPS token response are checked. No credentials, authorization code, refresh token or access token are saved or uploaded. The access token is used directly by the private dashboard. Access expires daily at 06:30 IST; repeat the owner-operated login after expiry. Never send the redirect URL or secret to a chat or hosted CI. Rotate previously disclosed secrets in the provider dashboard if supported; otherwise recreate the app. Actual account authorization remains unverified. Android/Termux compatibility has not been tested; a supported Python host remains the reference setup.

Token exchange now uses the official FYERS SDK `SessionModel` rather than raw `urllib`, whose default user-agent may be rejected by the FYERS edge. Callback origin and state validation remain mandatory. SDK failures are redacted; only bounded numeric response codes are displayed. Update the local checkout with `git pull --ff-only` and initiate a fresh login. A successful token exchange on the actual account remains unverified.

## Sanitized on-device acceptance evidence

After updating and starting the private FYERS server, open its authenticated /api/health endpoint for aggregate NSE/BSE counts and latest live trade timestamps only. No prices, instrument names, credentials or archives are included. The endpoint is loopback-only and uses the existing dashboard password. To verify two observations 30 seconds apart, open a second Termux session:

```sh
cd ~/wealth-Intel
python private_live/check_session.py
```

Enter the local dashboard session password only on the device. Share only the boolean verdict if needed. It establishes advancing trades in both exchanges, not continuous capture or network recovery. Run during an open session. No FYERS archive is enabled.

### Bounded manual recovery test (FYERS)

With the private dashboard running during open market hours, in a second Termux session run:

```sh
python private_live/check_session.py --recovery --samples 24 --interval 10
```

Wait for `baseline_observed: true`, then turn your phone's network off briefly and back on. Keep Termux alive. A pass requires a sampled impairment after the baseline, followed by two fresh advancing observations for both exchanges. Do not interrupt important activity or keep trying if authentication fails. This bounded test reports only redacted verdicts; it does not save data, place orders or prove uninterrupted capture. Run the ordinary two-sample check if you do not want to interrupt the connection.

### On-device historical acceptance check

Only after reviewing FYERS permissions for private historical requests, and independently checking the exact exchange calendar, use the bounded local diagnostic. Example for a single reviewed completed session (replace dates as appropriate):

```sh
python private_live/check_history.py --symbol NSE:SBIN-EQ --start 2026-12-04 --end 2026-12-04
```

Confirm permission, enter the reviewed session date(s), and authorize locally. No history is saved or passed to ML; the report contains only a status, session count and false retention/validation flags. No provider request is attempted until the review inputs pass validation. SDK temporary logs remain on the owner device and are removed at normal exit. A pass proves the historical response contract for that request, not retention rights, point-in-time vintage, adjusted prices or profitability. Keep all financial data out of GitHub. A failed contract must not be bypassed.
