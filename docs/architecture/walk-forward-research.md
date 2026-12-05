# Historical market research: offline validation

The research module is not a trading service. No actual licensed OHLC dataset is included. The existing market observation and rights-review pipeline remains unchanged.

## Input

Provide a single-instrument, consistently adjusted, ordered CSV with exactly:

`session,open_at,close_at,known_at,open,close`

Session is the UTC date. Timestamps include offsets. The two prices describe the specified session. The known_at timestamp must be an evidenced point-in-time availability of the entire bar; it must not be fabricated from today's download. Supply an explicit fixture or owner-licensed dataset declaration and rights reference. This is a caller attestation, not an independent rights check. Do not mix instruments or share restricted data. The loader rejects invalid prices, dates, order and missing fields. It does not validate exchange holidays, missing sessions, splits, delistings, or the truth of external provenance.

## Reproduction

```sh
PYTHONPATH=backend/src python backend/scripts/walk_forward.py /private/path/bars.csv --dataset-kind owner_licensed --rights-reference PRIVATE-REVIEW-REFERENCE --min-train 20 --cost-bps 20
```

The evaluation predicts the next observed session's open-to-close return using the preceding close-to-close return. Training uses only earlier labels known by the decision timestamp. Expanding ridge regression is compared with zero and historical mean forecasts using MAE. The model has fixed regularization. The optional hypothetical long/cash simulation abstains until prior errors support an empirical interval and only considers exposure when its lower bound exceeds the round-trip cost. The nominal 90% empirical residual interval is not a guaranteed coverage bound. Coverage and width are reported on later outcomes. The cost is a configurable assumption, not a broker fee quote. No execution, slippage, corporate-action or liquidity model is validated. No investment recommendation or real profitability is inferred.

Fixture tests cover date leakage, invalid inputs, baseline calculations and uncertainty warmup. Production readiness requires independently licensed and audited market data, corporate-action and calendar checks, unseen holdout periods, realistic execution assumptions, uncertainty/drift validation and a separately authorized persistent host.

The error monitor compares two consecutive windows of previously observed forecast residuals, using `min_train` as the window length. It flags degradation when recent MAE exceeds both twice the earlier MAE and the earlier MAE plus 0.001. The simulated policy abstains on that alert. This is a heuristic, not statistically validated market-drift detection; no alert is not proof of stability.
