# NIRWASTE deployment and release plan
Version 0.1.0 | Proposed | 2026-12-11

## Scope
NW-023 release candidate; no deployment without owner authorization. Proposed target: one Linux VPS with Docker Compose, HTTPS reverse proxy, web, API and private PostgreSQL. Training and policy replay run separately from serving. Verify host resources, competition hosting requirements and compatible stable dependencies before committing to this target. Local Compose is the fallback demonstration environment.

## Configuration contract
Names below are proposed; reconcile with actual runtime manifests. Document required values in a secret-free .env.example. Fail startup on missing required configuration.

| Variable | Purpose |
|---|---|
| APP_ENV | local, test or production |
| DATABASE_URL | server-only database connection |
| SESSION_SECRET | strong random session secret |
| APP_ORIGIN | canonical HTTPS origin |
| LLM_API_KEY | server-only provider credential |
| LLM_MODEL | explicitly selected model |
| MODEL_ARTIFACT_PATH | trusted versioned inference artifact |

Do not expose secrets through frontend variables or logs. If the LLM is unavailable, expose explicit degraded state; deterministic tools remain usable. Do not deserialize untrusted model artifacts. Keep demo and real operational data isolated. Use Asia/Jakarta for business-day interpretation and UTC for persisted timestamps.

## Build and CI
- Use lockfiles and verified compatible runtimes. Build immutable images tagged by commit; record digests and artifact versions.
- CI runs formatting/lint, type checks, domain tests, PostgreSQL integration tests, API contract checks, frontend build and applicable E2E tests. Fail on failed checks; do not bypass protections.
- Run dependency and secret scanning; resolve critical exploitable findings. No restricted dataset files or credentials in images or Git.
- Run forecasting and simulation evaluation separately with recorded inputs, seeds, code revision and outputs per EVALUATION.md.

## Release sequence
1. Verify NW-022 evidence and competition constraints. Obtain explicit deployment authorization.
2. Verify target CPU, memory, disk, network and expected workload. Measure actual resource use under bounded representative traffic; report latency and error rate, not speculative capacity.
3. Configure TLS, firewall and private database network. Expose only required public proxy ports; restrict administrative access. Use non-root containers where supported.
4. Back up database and test restoration in isolation. Record previous image digests and schema compatibility. Run migrations once under controlled execution; stop on failure.
5. Start services using reviewed Compose config; verify liveness and readiness, database connectivity, authorization and trusted model availability. Verify HTTPS and secure session cookies.
6. Run a smoke test: authenticated import, inventory read, forecast, risk, plan, agent proposal and human decision on isolated demo data. Verify no supplier order is sent.
7. Observe structured logs, request IDs, latency, error rates, DB pool pressure, disk usage and agent timeouts. Avoid sensitive prompts or raw secrets in logs. Set retention and alert thresholds from actual deployment needs.

## Recovery
On failed release or integrity/security regression, stop traffic or mutations as appropriate, restore previous compatible images, and verify health and critical flows. Do not blindly downgrade schema or restore a backup over newer operational writes. For incompatible migrations, choose a reviewed forward fix or coordinated restoration with explicit owner approval and data-loss assessment. Rehearse rollback and backup restoration before public demo. Keep a local reproducible demo fallback; never present prerecorded or simulated output as a live result.

## Release evidence
Record commit, lockfiles, images, migration outcome, backup/restore rehearsal, smoke-test commands and results, environment (redacted), resource measurements and remaining risks. No production readiness claim until gates in TESTING_STRATEGY.md and EVALUATION.md are satisfied. Runtime checks in this planning phase: NOT RUN.
