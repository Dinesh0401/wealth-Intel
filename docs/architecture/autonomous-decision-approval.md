# Autonomous decision and approval rehearsal

Design review (simulated perspectives, not actual human panel):
- ML: require temporal holdout, baseline improvement, calibration, no leakage. Fixture numbers are illustrative inputs, not measured market results.
- Risk: independent code rechecks evidence digest, action, uncertainty, expiration, holdout, baseline and risk thresholds; thresholds are unvalidated engineering examples, not investor suitability rules.
- Security: no broker access or orders. Public report cannot enable a real recommendation. Local optional model may veto a fictional proposal only, never override deterministic rules.
- Software: canonical evidence digest binds proposal; explicit expiry and version; scheduled public status; Android signed rehearsal payload. All live decisions remain ABSTAIN.

The scheduled runner uses deterministic policy (not an AI approval model) after the existing public report and publishes a dated decision-latest.json. Incomplete evidence, absent rights, model and portfolio checks remain hard blockers even with full headline coverage. The optional local Ollama model reviewer is callable from the module on fictional fixtures only, is not scheduled or installed on Wispbyte, and has no real-world approval authority. Tests use mocked responses; no claim that live model inference was performed. Real model evaluation, licensed data, owner-specific portfolio inputs, private ingress, audited model review and human investment confirmation remain separate gates.

Run node --test tests/decision-agent.test.cjs. Running node scripts/decision-agent.cjs updates the public decision audit, not a trade signal. The current app displays BLOCKED only; it must not display hypothetical buy/sell as actual market guidance.

## Actual model inference acceptance experiment

A bounded GitHub runner installs Ollama, downloads qwen2.5:1.5b, records its digest, and invokes the real local model for three eligible fictional cases. Four failed policy cases must never call the model. The runner records output verdicts, actual HTTP call count, latency, model digest and scope. A successful run validates inference connectivity, structured verdict parsing and policy isolation only; neither agreement nor rejection establishes model financial competence. No broker credentials, portfolio information or actual asset prices are used. No real recommendations enabled. Model runtime installation is confined to an ephemeral CI runner; it is not deployed to the shared Wispbyte host. No scheduled recurring inference spend is configured.
