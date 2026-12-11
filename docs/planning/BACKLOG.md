# NIRWASTE MVP backlog
Version 0.1.0 | Proposed | 2026-12-11

All tasks are pending. PRD, domain specifications, API contract and AGENTS.md remain authoritative; this backlog orders work, not new business rules. P0 is required for MVP; P1 is optional. Dependencies must be verified before execution. Every task follows the testing strategy and reports actual evidence.

| ID | Milestone | Priority | Dependencies | Story / scope | Acceptance evidence |
|---|---|---|---|---|---|
| NW-000 | M00 | P0 | None | As owner, reconcile specifications | Inventory all documents; identify conflicts with paths and sections; resolve owner-approved decisions or mark blocked. No application code. |
| NW-001 | M01 | P0 | NW-000 | Bootstrap compatible web/API runtimes | Official generators; pinned compatible stable versions, lockfiles, reproducible install and builds; no unrelated scaffolding. |
| NW-002 | M01 | P0 | NW-001 | Database and local runtime | PostgreSQL reachable privately; migration up on clean database; readiness checks; no committed secrets. |
| NW-003 | M01 | P0 | NW-001,NW-002 | CI and test harness | Lint/type/build/test commands run in CI with real test database where required; failures propagate. |
| NW-004 | M01 | P0 | NW-002,NW-000 | User session and location authorization | Supported authentication flow; operator/viewer access; cross-location and unauthorized writes denied; no client authority. |
| NW-005 | M02 | P0 | NW-000 | Public dataset acquisition and profiling | Verify access, terms, schema, checksum and coverage; distinguish sales from demand; block restricted redistribution; record EDA and subset choice. |
| NW-006 | M02 | P0 | NW-005 | Reproducible synthetic scenario generator | Seeded, versioned independent demand and supplier conditions; explicit units/provenance; repeatable outputs; no invented observed data. |
| NW-007 | M03 | P0 | NW-004 | Master data and supplier terms | Item/source/supplier creation and retrieval use approved contracts; validate quantity units, cost, lead time and location. |
| NW-008 | M03 | P0 | NW-007 | Historical demand import (FR-01) | Atomic validation and row errors; idempotency; observed sales distinguished from latent demand; history retrieval. |
| NW-009 | M03 | P0 | NW-007 | Inventory ledger (FR-02) | Receipt and movement transactions; no negative balance; concurrent 7+7 consumption against 10 permits at most one; identical retry not duplicated. |
| NW-010 | M03 | P0 | NW-009 | Actual waste and inbound reconciliation (FR-09) | Waste and discard recorded atomically once; inbound receipt cannot duplicate stock; stale or invalid quantity rejected. |
| NW-011 | M04 | P0 | NW-005,NW-006 | Forecast benchmark (FR-03) | Chronological splits, naive/seasonal baselines, candidate comparison, future leakage test, frozen held-out evaluation; retain justified best baseline if ML loses. |
| NW-012 | M04 | P0 | NW-008,NW-009,NW-011 | Snapshot and forecast service | Immutable revision/cutoff; model and data provenance; unsupported history returns unavailable; persisted forecast retrieval. |
| NW-013 | M05 | P0 | NW-010,NW-012 | Waste risk engine (FR-04) | FEFO only for eligible stock; expiry boundary tests; projected waste and shortage distinct; evidence retrieval. |
| NW-014 | M05 | P0 | NW-013,NW-007 | Procurement engine (FR-05) | Budget, lead time, pack, minimum order, finite bounds and expiry respected; no false feasibility; independent worked oracle and residual shortage tests. |
| NW-015 | M06 | P0 | NW-014,NW-004 | Proposal approval (FR-07) | Pending only; atomic version/revision check; stale approval rejected; simultaneous decisions safe; no external order. |
| NW-016 | M06 | P0 | NW-015 | AI agent (FR-06) | Real allowlisted tools, bounded execution, grounded structured evidence; cannot approve or mutate stock; provider failure explicit; prompt injection tests. |
| NW-017 | M07 | P0 | NW-010,NW-014,NW-015 | Analytics API (FR-08) | Units, periods, provenance and missingness explicit; observed and simulated impact separate; independently checked aggregation. |
| NW-018 | M07 | P0 | NW-004,NW-007,NW-008,NW-009,NW-010 | Web shell, inventory, demand, waste | Real API integration; Indonesian accessible UI; loading/error/empty states; viewer mutation denied at server. |
| NW-019 | M07 | P0 | NW-012,NW-013,NW-014,NW-015,NW-018 | Forecast and procurement screens | Persisted evidence, constraints and stale proposal behavior displayed; no browser-side domain calculation. |
| NW-020 | M07 | P0 | NW-016,NW-017,NW-019 | Agent and overview screens | Tool evidence and pending proposal rendered; unavailable AI does not fake results; dashboard metrics match API. |
| NW-021 | M08 | P0 | NW-006,NW-011,NW-014 | Paired policy evaluation | Predeclare service tolerance before final evaluation; identical scenario conditions, 10 seeds, ledger checks, terminal stock and cost tradeoffs; report negative outcomes. |
| NW-022 | M08 | P0 | NW-020,NW-021,NW-003 | Full acceptance and security review | Real end-to-end import through approval and waste; critical domain/authorization tests pass; report agent repetitions, accessibility and actual performance. |
| NW-023 | M09 | P0 | NW-022 | Release candidate | Reproducible build, migration and demo data setup, configuration and rollback rehearsal; P08 release gate; no deployment without approval. |
| NW-024 | M09 | P1 | NW-021 | Additional benchmark or ablation | Only if time and licenses permit; report separately; cannot delay critical MVP work. |

## Blockers to resolve in NW-000
- Competition brief, deadlines, mandatory technologies and eligibility remain unverified. Obtain original brief from owner; do not infer compliance.
- Confirm session/login/logout and role assignment, master item/source/supplier creation, permitted movement kinds and inbound receipt route.
- Define authorized GET contracts for persisted forecasts, risk reports, plans and evidence, and precise metrics response before corresponding UI work.
- Confirm data access/licensing; public sales benchmarks do not validate Indonesian ingredient demand. Use synthetic-only demo with explicit provenance if public data is unavailable; public forecasting benchmark remains unverified, not passed.
- Confirm evaluation service tolerance before final policy evaluation; numerical efficacy target is not yet fixed.
- Keep proposed stack provisional until compatibility and workload checks. Owner approval required for material contract changes; independent tasks may continue.
