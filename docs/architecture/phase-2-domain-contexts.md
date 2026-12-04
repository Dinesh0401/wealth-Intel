# Phase 2 — Domain engineering increment 2

Status: implemented pure models and use-case contracts; new persistence and HTTP adapters are not implemented yet. The planning slice is the only V2 domain connected to a real database and API. Phase 1 human pilot remains pending.

| Context | Implemented contracts | Key invariants |
|---|---|---|
| Shared | UUID, UTC timestamp, bounded text, Decimal | No naive timestamps or floating-point financial inputs |
| Catalogue | Instrument, ProviderKey, FundDistribution | Provider key plus canonical name, explicit fund distribution, INR scope |
| Market | Observation, Availability, point-in-time revision selection | Positive dated data, both availability and retrieval cutoff, conflicting revisions rejected |
| Research | ResearchRequest, ResearchRun, Evidence, EvidenceRef, Claim | Owner-scoped request idempotency, legal state transitions, exact evidence revision, no future evidence, complete vs partial coverage |
| Portfolio | Weight, Allocation, ValuePoint, HistoricalRisk | Unique long-only weights sum exactly to one, dated continuous history, missing risk is null |
| Workspace | Workspace, Watchlist | Owner-bound aggregate, bounded unique instrument list, idempotent versioned changes |
| Paper | Registration, Strategy, eligible_observations | Immutable virtual registration, matching series, forward-only dates and retrieval cutoff |

ResearchService and MarketService depend on repository/clock/provider ports. Architecture tests inspect imports in domain and application modules. Research publication checks structural provenance and verification labels, not semantic truth: an independent verification adapter and coverage policy must be implemented before trusting real model output. A digest and URI are metadata, not proof of source content. Network retrieval will require separate SSRF protections and source allowlists.

Market observations select only revisions both available and retrieved by the cutoff. A correction retrieved later cannot enter earlier analysis. Portfolio risk is computed for supplied historical value points, not an automatic portfolio backtest; distribution-adjusted return, aligned-series allocation simulation and benchmark logic remain future work.

Phase 2 now includes initial workspace/watchlist and paper-registration models. Cross-context integration contracts, independent verification policies, full paper evaluation, and production identity remain incomplete. The paper eligibility policy conservatively excludes the registration exchange date. Phase 3 will persist the new aggregates using migrations, owner-aware constraints and transactional repository adapters. Do not equate pure domain tests with multi-user database verification for these new contexts.

Public Pages beta is unchanged. No real user recruitment, production identity, database deployment or on-demand inference is claimed.
