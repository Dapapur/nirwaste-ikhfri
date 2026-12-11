# NIRWASTE competition demo and release gate
Version 0.1.0 | Draft | 2026-12-11

## Demo scope
Use a reproducible, explicitly labeled synthetic single-location food-service scenario. Actual public sales benchmark evidence is separate and cannot establish Indonesian ingredient demand accuracy. Confirm original competition brief, deadline, allowed tools, data licenses, required submissions and demo duration before finalizing. The following sequence is a proposed demo, not an executed test.

| Step | Demonstration | Required evidence |
|---|---|---|
| 1 | Open overview and import demand history | Valid import, provenance and units |
| 2 | Inspect ingredient batches and supplier terms | Ledger balance and expiry dates |
| 3 | Forecast seven days (provisional horizon) | Stored model version, cutoff and actual tool result |
| 4 | Inspect projected expiry waste | Batch-level FEFO calculation and shortage distinction |
| 5 | Request next procurement plan through agent | Real tool results, constraints, cost and explanation |
| 6 | Approve pending proposal as operator | Atomic decision, audit trail; no external order |
| 7 | Record a waste event | Ledger and waste metric change exactly once |
| 8 | Show paired policy evaluation | Actual executed experiment results and limitations |

Use separate resettable scenario data for each rehearsal. Include at least one negative path: change inventory after proposal creation and show stale approval rejection. If agent provider fails, show explicit unavailable status and deterministic planning workflow, not fabricated text. If forecasting benchmark is blocked by license or access, disclose this and do not mark benchmark passed.

## Evaluation gate
EVALUATION.md is authoritative for splits, baselines, metrics, paired seeds and mass balance. Before final test/replay, owner must approve fulfillment tolerance and any efficacy threshold. Record all runs, including negative outcomes. Report actual public benchmark results separately from synthetic policy results. Do not claim causal real-world reductions or cost savings from simulated comparisons.

## Acceptance checklist (all initially pending)
- [ ] Competition brief and eligibility verified; submission format and deadline recorded.
- [ ] Dataset access, license, redistribution and provenance reviewed.
- [ ] NW-000 contract conflicts resolved for dependent tasks; owner decisions recorded.
- [ ] All required P0 implementation tasks verified or explicitly blocked; blocked required tasks prevent full MVP acceptance.
- [ ] Independent domain tests, real database integration, authorization and E2E pass.
- [ ] Agent numeric grounding, restricted tools, stale proposal and failure handling evaluated.
- [ ] Forecast benchmark and paired policy evaluation reproducible; limitations disclosed.
- [ ] UI accessible, missing data explicit, simulated and actual metrics distinct.
- [ ] Build and migration reproducible; secrets absent; backup/restore and rollback rehearsed.
- [ ] Demo rehearsed using real application; fallback environment verified.
- [ ] Owner approves release/deployment separately.

## Handoff
Extract the combined planning archive to the repository root (compare existing files first; preserve local edits). Read AGENTS.md and docs/planning/IMPLEMENTATION_PLAN.md. Execute NW-000 only as the first Codex task. Report findings to the owner, reconcile material contracts, and then authorize NW-001 if its prerequisites are satisfied. Never interpret the existence of documentation as proof of implementation or release readiness.
