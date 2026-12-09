# WealthIntel AI

**Privacy-first financial research and market-data engineering prototype**

An educational AI engineering project exploring evidence-aware financial research, mobile-first analytics, and isolated personal market-data integration. It is a research beta, not a trading platform or investment adviser.

[Public research demo](https://dinesh0401.github.io/wealth-Intel/) · [Architecture](ARCHITECTURE.md) · [Mobile guide](MOBILE.md) · [Private feed documentation](private_live/README.md) · [Beta release notes](docs/releases/v0.6.0-beta.1.md) · [CI history](https://github.com/Dinesh0401/wealth-Intel/actions)

## Problem

Financial research interfaces can confuse stale observations, incomplete evidence and simulated prices with current market information. WealthIntel explores explicit data provenance, availability states and separation of public research from private broker access.

## System architecture

```mermaid
flowchart TD
  A[Public research sources] --> B[Ingestion and evidence validation]
  B --> C[Bounded research tools]
  C --> D[Public reports and research read model]
  D --> E[Mobile-first web dashboard]
  F[Personal planning inputs] --> G[Browser-local calculations]
  H[Authorized broker adapter] --> I[Private Python service]
  J[Synthetic fixtures] --> K[Isolated synthetic scheduler and API]
```

The public and private paths are deliberately separate. No broker credentials or private quotes belong in the public dashboard or repository.

## Implemented scope

| Area | Evidence and status |
| --- | --- |
| Public research | Research views, dated evidence, missing/stale/partial states |
| Planning | Browser-local hypothetical scenarios and paper experiments |
| Mobile | Installable PWA; Android source included, physical-device coverage limited |
| Private market data | Upstox and FYERS adapters, session and freshness checks |
| Synthetic engineering | SQLite ingestion, scheduler, private API and fixture-based tests |
| Reliability | Session diagnostics, recovery checks and decision-summary code; production validation incomplete |

## Explore the code

- [Public dashboard](index.html) and [research domain](src/)
- [Private market-data service](private_live/)
- [Backend](backend/) and [Android source](android/)
- [JavaScript regression tests](tests/) and [private service tests](private_live/)
- [Architecture and discovery documents](docs/)

## Local verification

From the repository root, using Node.js and Python:

```sh
node --test tests/*.test.cjs
python -m pip install -r private_live/requirements.txt
python -m unittest discover -s private_live -p "test_*.py" -v
```

For a bounded, credential-free synthetic rehearsal:

```sh
python private_live/synthetic_scheduler.py --db synthetic.db --count 10 --interval 10 --cycles 3
```

Synthetic values are not market observations. Keep the disposable database outside version control. See the private feed guide for prerequisites and security boundaries. Test commands are documented, not a claim of a fresh passing run.

## Research outcome and limitations

- The public research beta and private integration code are preserved as a portfolio demonstration.
- Upstox authorization remained blocked by HTTP 403. FYERS personal connectivity was previously observed, but continuous capture and recovery are not established.
- Historical data retention and private cloud permissions remain unresolved. Real-world ML/backtesting validation, persistent private hosting and production acceptance are not established.
- Automated investment decisions, public redistribution of broker data and trading are outside the released scope.
- Independent security, compliance and production load validation have not been completed.

## Project status

**Development concluded at research-prototype scope — December 2026.** No further broker-support monitoring is planned. Existing implementation and documentation are retained for educational and portfolio review. No profitability, production-readiness or financial-advice claims are made.

Built by [Dinesh S J](https://github.com/Dinesh0401).
