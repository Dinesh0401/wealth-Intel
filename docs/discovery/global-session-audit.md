# Global sequential session audit (Phase 1 supplemental)

## Scope
50 synthetic anonymous Chromium sessions: 10 region-specific locale/timezone/viewport configurations x 5 tasks. Each context is isolated and closed before the next begins. These are not humans, real logins, geographically distributed IPs, or a concurrency/load test. The Indian-market product remains INR-based; no global investment coverage is claimed.

The audit uses controlled fund and report fixtures and blocks other remote requests. The public deployment smoke test is separate. A pinned Atlas 8 baseline and the corrected Atlas 9 candidate are evaluated with the same scenarios. Outputs contain synthetic identifiers, task outcomes and failure reasons, not participant data.

## Failure hypotheses and changes
- Fund identity: a matching provider code with an inconsistent scheme name must fail closed, clearing results and preventing Save. A genuine rename may require another search; do not silently resolve conflicting identities.
- Browser storage denied: public research and calculators must remain usable; Save must report that persistence failed.
- Partial research: agent execution success cannot imply complete coverage. Detail and landing should use the same domain projection.
- Goal persistence: each fresh session begins empty; saved fictional goal survives reload and explicit deletion clears it.
- Provider outage: HTTP 503 must be disclosed, stale Save disabled, and a successful retry must work.

## Product weaknesses and improvement backlog
P0: user-specific research requests and explicit statuses; actual authenticated owner-scoped API and persistence; verified source coverage and independent evidence validation; a shorter fund search/results experience.
P1: explain NAV versus total return (especially distribution schemes), risk windows and assumptions; native-language copy and accessibility review with real users; cross-device data lifecycle with explicit export/delete; source-aware research history and fund comparison; track latency and availability without collecting financial data.
P2: expand international instruments only after user demand, provider terms, currency conventions and legal obligations are validated. Locale emulation does not establish market fit or localization quality.

## Decision rule
Automated regression outcomes guide engineering, not product-market fit. Failures need individual triage; a passing candidate does not establish secure production readiness or human satisfaction. Human pilot remains BLOCKED_NO_PARTICIPANTS. Do not count these sessions in the pilot evaluator.

## Observed results — 2026-12-04
GitHub Actions run 47290440158 completed successfully. The baseline passed 20/50; candidate passed 50/50. Across all ten region configurations: goals and outage recovery passed both rounds; identity mismatch, partial report detail and blocked storage each failed ten baseline sessions and passed ten candidate sessions. The storage assertion was labeled PERSONAL_STATE_LEAK_OR_DEFAULT in the harness; the observed issue is startup state initialization under denied storage, not evidence of a personal-data leak. Individual results are recorded in global-session-results.json. Live public smoke run 47290434504 passed Atlas 9, with partial company coverage still explicitly visible. Unit regression run 47290434509 passed 66 JS and 13 Python tests, and mobile smoke run 47290428674 passed all three tested widths. Human discovery remains pending; this audit does not measure real users' satisfaction or product-market fit.
