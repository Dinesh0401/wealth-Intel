# Phase 1 — Ten-persona synthetic usability review

This is an AI-assisted heuristic/code review, not interviews, human observations, measured task times, or product-market fit. No individual is represented as real. Automated browser fixtures are synthetic. Real pilot remains blocked.

| Persona | Task | Potential friction / inspected issue | Disposition |
|---|---|---|---|
| S01 first-time investor | Find a fund | Search terminology and multiple actions confuse the journey; Enter was not wired | Enter search and shorter action label |
| S02 SIP saver | Interpret performance | Basic fund detail omitted maximum drawdown | Added bounded one-year drawdown, explicitly unavailable if insufficient history |
| S03 cautious investor | Switch funds | Previous NAV and enabled Save button persisted after selection change | Clear displayed results and disable Save on selection change |
| S04 new graduate | Create goal | Blank form showed error before any input | Friendly initial empty state |
| S05 house saver | Change plan | Saved dashboard and unsaved draft not clearly distinguished | Explicit unsaved status, reset invalid hero |
| S06 Tamil-first beginner | Interpret risk | English finance jargon; language preference unknown | Plain-language NAV/drawdown descriptions; localization hypothesis pending |
| S07 time-constrained employee | Ask about a fund | No on-demand agent request | Phase 5 blocked; not a working journey |
| S08 privacy-conscious user | Save/delete data | Browser-only state lacks cross-device access; no authenticated backend | Phase 3/4 pending; do not collect sensitive data |
| S09 older Android user | Navigate on small screen | Accessibility and physical-device readability not proven by viewport simulation | Browser regression checks; real device and assistive technology pending |
| S10 evidence-oriented investor | Read company report | Source coverage is incomplete; headline leads not audited facts | Keep partial state and provenance; provider reliability pending |

## Evidence and priority
Code-inspected findings: fund selection stale-state handling, Enter binding, missing basic drawdown, empty goal presentation and unsaved-goal messaging. Tests exercise them with controlled data. Prioritize wrong-fund display before cosmetic changes. No measured human completion rate, interviews, conversion or retention is claimed.
Remaining P0 gaps: owner-scoped backend (R5), real on-demand question/report journey (R3), live provider verification and coverage, real physical-device and participant testing (R6). The 10-persona review is supplemental and must not be entered into pilot-empty.json or counted by evaluate_discovery.py.

## Verification procedure
Run node --test tests/*.test.cjs, Python discovery and mobile checks, then scripts/mobile_browser_smoke.py. The drawdown test includes known loss, actual zero, insufficient/gapped history, duplicate and invalid observations. Browser checks use fixture fund data, never a claim of actual provider performance. Live smoke verifies deployed shell and public report only, not all providers.

Decision: ITERATE (engineering heuristic). Human validation remains BLOCKED_NO_PARTICIPANTS.
