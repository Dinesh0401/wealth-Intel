# Historical market research: offline validation

The research module is not a trading service. No actual licensed OHLC dataset is included. The existing market observation and rights-review pipeline remains unchanged.

## Input

Provide a single-instrument, consistently adjusted, ordered CSV with exactly:

`session,open_at,close_at,known_at,open,close`

Session is the UTC date. Timestamps include offsets. The two prices describe the specified session. The known_at timestamp must be an evidenced point-in-time availability of the entire bar; it must not be fabricated from today's download. Supply an explicit fixture or owner-licensed dataset declaration and rights reference. This is a caller attestation, not an independent rights check. Do not mix instruments or share restricted data. The loader rejects invalid prices, dates, order and missing fields. It cannot independently validate exchange holidays, splits, delistings, or the truth of external provenance. Licensed runs require agreement with the caller's reviewed session calendar.

## Reproduction

```sh
PYTHONPATH=backend/src python backend/scripts/walk_forward.py /private/path/bars.csv --dataset-kind owner_licensed --rights-reference PRIVATE-REVIEW-REFERENCE --min-train 20 --cost-bps 20 --as-of 2026-12-04T23:59:00+05:30 --test-start 2026-01-01 --session-calendar /private/path/sessions.txt --manifest /private/path/manifest.json
```

The evaluation predicts the next observed session's open-to-close return using the preceding close-to-close return. Training uses only earlier labels known by the decision timestamp. Expanding ridge regression is compared with zero and historical mean forecasts using MAE. The model has fixed regularization. The optional hypothetical long/cash simulation abstains until prior errors support an empirical interval and only considers exposure when its lower bound exceeds the round-trip cost. The nominal 90% empirical residual interval is not a guaranteed coverage bound. Coverage and width are reported on later outcomes. The cost is a configurable assumption, not a broker fee quote. No execution, slippage, corporate-action or liquidity model is validated. No investment recommendation or real profitability is inferred.

Fixture tests cover date leakage, invalid inputs, baseline calculations and uncertainty warmup. Production readiness requires independently licensed and audited market data, corporate-action and calendar checks, unseen holdout periods, realistic execution assumptions, uncertainty/drift validation and a separately authorized persistent host.

The error monitor compares two consecutive windows of previously observed forecast residuals, using `min_train` as the window length. It flags degradation when recent MAE exceeds both twice the earlier MAE and the earlier MAE plus 0.001. The simulated policy abstains on that alert. This is a heuristic, not statistically validated market-drift detection; no alert is not proof of stability.

## Frozen evaluation contract

Owner-licensed evaluation requires an explicit timezone-aware `--as-of` and `--test-start`. The evaluator rejects features and labels unavailable at the cutoff and reports results only within the holdout, while previously resolved forecasts can calibrate uncertainty. The report records input count, cutoff exclusions, delayed decisions, long calendar gaps, parameter values and a digest of the rights reference. Gaps longer than seven calendar days are excluded; this heuristic is not an exchange-calendar audit. The actual CSV digest changes even if altered rows occur after the cutoff. A rights reference is an attestation, not evidence of authorization. No real-world validity is claimed.

## Reviewed session coverage

Owner-licensed runs now require an exact list of expected session dates (one ISO YYYY-MM-DD per line) from a reviewed exchange calendar, covering the entire input CSV. Missing, extra, duplicate or unordered dates fail closed. The calendar digest appears in the audit. This verifies agreement with the supplied calendar, not its authority or the truth of data rights; review both independently and keep files private. Fixture runs may omit the calendar.

## Private historical intake

Licensed CLI runs require an owner-reviewed manifest outside the repository, alongside the original CSV and calendar. The manifest pins both raw file SHA-256 hashes, provenance, review date, retention, offline ML, backtesting, point-in-time, calendar and corporate-action attestations. The template is intentionally false by default. Passing the gate is not an independent rights or accuracy check; do not mark attestations true without evidence. FYERS History API availability does not imply rights for this purpose. FYERS archive remains disabled. See the provider terms at https://fyers.in/terms-and-conditions-api and history guide at https://fyers.in/api-docs/v3/getting-started/guides/work-with-historical-market-data. Do not publish licensed inputs or derived reports.

## Synthetic benchmark

```sh
PYTHONPATH=backend/src python backend/scripts/fixture_benchmark.py
```

Runs fixed-seed fictional stable, regime-shift and delayed-label scenarios over a fixed chronological holdout and three cost assumptions. Report is printed only. This is an engineering stress test, not an actual market backtest. No profitability or model promotion claim.
