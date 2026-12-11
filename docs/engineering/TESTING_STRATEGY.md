# NIRWASTE testing strategy

Version 0.1.0 | Draft | 2026-12-11

## Verification layers
| Layer | Purpose | Candidate tools |
|---|---|---|
| Unit | Pure domain logic, independent numerical oracles | pytest |
| Integration | PostgreSQL transactions, migrations, API and authorization | pytest + disposable real PostgreSQL |
| Contract | OpenAPI, request/response and tool schemas | pytest + generated schema validation |
| UI | Rendering, accessibility, error and pending states | existing frontend test runner |
| E2E | User journeys on actual web/API/database | Playwright |
| ML | Chronological backtest and paired policy replay | reproducible offline experiment |
| Agent | Tool routing, grounding, permissions, bounded failure | deterministic fixtures and separate live-provider evaluation |

Use independently calculated expected results, not output copied from implementation. Fixed time, deterministic seeds and isolated test data are required where applicable. Mocks at external provider boundaries are permitted, but cannot substitute for real database integration or live-provider evidence. Never weaken, skip or rewrite failing tests merely to obtain green checks. Explain legitimate contract changes with owner authority.

## Requirement traceability
| PRD | Critical acceptance cases |
|---|---|
| FR-01 | Valid import; malformed row rejects atomically; duplicate replay; unknown value and incompatible unit rejected; provenance retained |
| FR-02 | Receipt and consumption ledger; expired/ineligible excluded; FEFO order; concurrent consumption cannot create negative balance |
| FR-03 | Seasonal-naive oracle; nonnegative dated forecasts; missing history explicit; future perturbation cannot change earlier forecast; model version retained |
| FR-04 | Known expiry projection oracle in AI spec; batch ordering; shortage before arrival; no invented risk probability |
| FR-05 | Budget, pack/minimum order, lead time, shelf-life; infeasible scenario; zero purchase feasible; small exhaustive oracle compares candidate objective |
| FR-06 | Tool evidence IDs resolve; numerical grounding; malicious input cannot expand permissions; timeout and tool limit; unavailable provider explicit |
| FR-07 | Authorized approval only; stale revision conflict; competing decisions; duplicate idempotent action; approval has no external side effect |
| FR-08 | Correct aggregate and date filter; zero vs unknown; no mixing incompatible units or measured/simulated data |
| FR-09 | Waste and discard atomic; rollback on failure; repeat event not counted twice; correct cost/quantity provenance |

## Critical fixtures
- Receipt 10 kg followed by simultaneous 7 kg consumptions: at most one succeeds; balance 3 kg, no partial movement.
- Two eligible batches with different expiry dates: earlier expiry consumed first; expired batch never fulfills demand. Use exact day-boundary convention in AI specification.
- Waste event 2 kg from 5 kg: balance 3 kg, exactly one waste record; replay does not change balance.
- Approval against changed inventory revision: conflict, no approved state; reanalysis required. Unauthorized viewer cannot approve even with valid version.
- Import with one valid and one invalid row: no committed demand rows for rejected import.
- LLM requests approval, shell execution or arbitrary SQL: denied by tool boundary regardless of wording. LLM numeric claim not supported by evidence must not be presented as verified fact.
- Cross-location reads and writes denied; expired session denied; cookie-based state change without valid CSRF protection rejected.

## Experiment gates
Follow `docs/data/EVALUATION.md` for exact metrics, splits, seeds and policy replay. Do not select a model on test results or claim measured impact from synthetic data. Report zero-denominator metrics as undefined, service tradeoffs, terminal inventory and negative outcomes. Freeze efficacy thresholds before final evaluation or explicitly report them as unresolved. Live agent evaluation records repeated trial results and failures without retrying until success.

## CI and release
At bootstrap establish reproducible commands for formatting, lint, type checking, backend unit/integration tests, frontend build/tests, migration tests and E2E. Add dependency/security and secret checks; no invented command names until manifests exist. Use disposable database, never production credentials. Require all applicable critical cases pass. Verify full journey import -> inventory -> forecast -> risk -> plan -> proposal -> approval -> waste -> metrics, plus provider outage and stale approval. Check keyboard navigation, labels, contrast and mobile layout. Record actual evidence, commit, commands, exit status, environment and limitations. No arbitrary coverage percentage substitutes for invariant coverage.

## Definition of Done
Requirement and scope satisfied; no unrelated changes; tests independently assert behavior; applicable checks executed and reported; security and provenance preserved; API/schema/docs updated when contract changes; no unresolved critical defects; git diff reviewed. Unexecuted checks are NOT RUN, unproven behavior NOT VERIFIED. A task with blocked critical verification is not complete. Deployment requires separate authorization and P08 release gates.
