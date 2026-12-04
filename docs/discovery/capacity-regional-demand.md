# Capacity, international reachability and demand validation

Date: 2026-12-04. Verified GitHub Actions run: https://github.com/Dinesh0401/wealth-Intel/actions/runs/47291938983

## Concurrent client benchmark
One isolated loopback HTTP server and Chromium process, separate anonymous contexts, simultaneous release of prepared sessions, public provider traffic blocked. Each session loads the app, creates a fictional goal, saves and reloads, checks its own goal and closes. One run per concurrency level, not sustained load or production backend capacity.

| Concurrent sessions | Peak in flight | Passed | p95 initial load (ms) | p95 full journey (ms) |
|---|---:|---:|---:|---:|
| 5 | 5 | 5 | 310.33 | 622.01 |
| 20 | 20 | 20 | 1033.72 | 2152.75 |
| 50 | 50 | 50 | 2482.87 | 5294.65 |

75/75 sessions passed. The p95 trend includes contention in the browser/load generator on one runner; it is not a production server latency estimate. No maximum supported user count established. V2 backend capacity, sustained throughput, database contention, AI queue limits and concurrent tenant isolation must be tested once implemented.

## Actual regional HTTPS reachability
Globalping measurement 2daxCotHo3Eu9bmH200021cdG, one HEAD request per country, all HTTP 200 at measurement time.

| Probe | Total ms |
|---|---:|
| Mumbai, IN | 305 |
| Buffalo, US | 141 |
| London, GB | 114 |
| Falkenstein, DE | 206 |
| Tokyo, JP | 182 |
| Sydney, AU | 1393 |
| Sao Paulo, BR | 210 |
| Johannesburg, ZA | 291 |
| Singapore, SG | 344 |
| Dubai, AE | 487 |

A single HTTPS HEAD check does not establish ongoing uptime, page rendering, client-side API accessibility, availability to every ISP or global financial coverage. Sydney was slowest in this sample; repeat measurements before diagnosing a regional issue.

## Real demand validation
Public volunteer page: https://dinesh0401.github.io/wealth-Intel/pilot.html
No telemetry or auto-submission. Participants export categorical answers locally and may share privately. Existing issue #1 tracks the moderated pilot; voluntary survey is supplementary, not a substitute. Recruit 50 eligible adult users with relevant investment research needs, start with the Indian-market segment; record actual task completion, recurring use after seven days, reasons for friction, and product loss/disappointment responses. Do not count synthetic sessions, duplicate users, nonconsenting respondents or concept-only AI trials as adoption. Track cohorts over multiple usage cycles; do not declare PMF from one survey threshold. Current actual respondents: 0 verified. PMF: unvalidated.

References: https://globalping.io/docs/api.globalping.io ; https://www.ycombinator.com/library/dU-how-to-start-a-startup-growth ; https://www.ycombinator.com/blog/the-real-product-market-fit/
