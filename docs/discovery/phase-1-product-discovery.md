# Phase 1 — Product discovery

Status: discovery design, not validated product-market fit.
Owner: project maintainer. Population: adult self-directed beginner Indian investors. The proposed pilot is English/Tamil friendly; actual language needs are to be measured.

## First principles
People have limited attention and money. They need to distinguish observed facts, model estimates and hypothetical scenarios, and know when evidence is missing. More features or more agents do not establish value.

Problem hypothesis: researching a fund and planning a long-term goal currently requires multiple tools, manual reconciliation and interpreting unfamiliar financial terms.
Jobs to be done:
- J1: When comparing funds, understand historical performance and downside using comparable dated observations.
- J2: When a company or fund raises a question, obtain a source-linked answer and see what remains unknown.
- J3: When planning a goal, enter assumptions, save the plan and revisit it without starting over.

## Discovery hypotheses
| ID | Hypothesis | Evidence that would disconfirm it |
|---|---|---|
| H1 | Fragmentation is a recurring problem for the target segment. | Most interviewees already complete the job comfortably in one tool. |
| H2 | Evidence provenance is useful, not just another layer of detail. | Users cannot interpret source dates or do not use them to assess claims. |
| H3 | A saved scenario provides repeat value. | Users see no reason to revisit or update plans. |
| H4 | A focused three-journey interface improves usability. | Users need moderator help or choose unrelated navigation paths. |
| H5 | A transparent partial result is preferable to unsupported AI certainty. | Users misunderstand unavailable data as a recommendation or confirmed result. |

Do not test H4 against an invented baseline. Existing beta usability tests provide a baseline only after real participant sessions.

## Alternatives and product differentiation
Compare users' actual workflows with investment platform research pages, spreadsheets, public filings and general AI assistants. Do not assume any competitor is worse. Ask participants to demonstrate their last workflow without exposing accounts or personal financial details. Assess speed, evidence traceability, clarity and recurrence of the task.

## MVP requirements (P0)
| ID | User journey | Acceptance criteria |
|---|---|---|
| R1 | Find a fund | Search actual provider catalogue; identify scheme and plan; explicit no-match, error and loading states; no invented search results. |
| R2 | Understand performance | Dated NAV, historical return, drawdown when history supports it; consistent dates, missing metrics not zero; distinguish return from forecast. |
| R3 | Ask a research question | Accept a user-selected subject and a question; assign a request ID and status; return a dated report with source links or an explicit partial/unavailable result. |
| R4 | Save a goal | Start empty; validate inputs; persist user-owned assumptions; retrieve and edit them; distinguish hypothetical projection from actual balance. |
| R5 | Privacy and access | Public evidence separate from private data; authenticate and authorize any server-side personal resources; explicit delete/export paths; no broker credentials in client. |
| R6 | Accessible experience | Visible focus, labeled controls, usable 320px viewport, no horizontal clipping; short plain language; usability assessed on physical devices. |

P1 after validated demand: comparison of aligned funds, local-language explanation, personal watchlists, research history.
Non-goals: automated investment recommendations, order execution, promised returns, public real-time market redistribution, speculative multi-agent swarm.

## Pilot protocol
Recruit 10–20 consenting adults from the target segment. Aim for at least 10 completed interviews and 10 complete moderated task sessions (same participants may do both). Use the current beta for available journeys; mark on-demand research as not implemented and test it with a clearly labeled concept walkthrough, never as a working feature. Once implemented, repeat the real task. Do not use a participant's own account, holdings, salary, PAN, bank details or login credentials. Use fictional amounts for tasks.

Metrics and proposed gate (pre-registered, not observed):
- At least 6 of 10 interviewees independently describe recurring pain from a real recent experience (last 90 days).
- At least 8 of 10 eligible participants independently complete each implemented P0 journey. A moderator hint counts as assisted, not independent.
- Median time to first useful result <= 120 seconds per implemented journey, measured from task start to predefined success.
- At least 8 of 10 correctly distinguish historical performance from forecast and an incomplete report from a recommendation.
- At least 3 of 10 eligible participants voluntarily revisit within 7 days; denominator is eligible, consenting participants invited to revisit. Report counts and missing follow-up.
- Zero observed critical privacy, cross-user access or fabricated evidence incidents in pilot; this does not prove safety.

Thresholds are initial pilot decisions, not statistical evidence of population performance. Report each journey separately. Missing responses are not successes. Record adverse outcomes and reasons. If a metric fails, revise scope/UX and retest; do not automatically progress to public launch.

## Decision
Phase 1 exit: documented hypotheses, requirements, protocol and evidence from real participants; reviewer decision GO / ITERATE / STOP. Technical package may be ready while empirical validation remains blocked. Phase 2 domain engineering may proceed provisionally only with assumptions explicitly labeled; changes from pilot feedback must be incorporated.
