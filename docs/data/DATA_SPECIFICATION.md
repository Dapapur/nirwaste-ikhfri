# NIRWASTE - Data Specification
Version 0.1.0 | Draft | 2026-12-11

## Scope and prerequisites
Implements PRD FR-01, FR-02 and FR-09. Read docs/product/PRD.md and docs/research/DATASET_VALIDATION.md first. No raw dataset has been validated. Obtain permission and profile source archives before importing. M5 is a conditional daily retail sales benchmark, not ingredient demand; Genpact is an optional weekly meal-order benchmark. Neither supplies actual restaurant inventory. Keep benchmarks separate from the synthetic daily ingredient scenario. No automatic conversion of retail units to mass or weekly observations to daily observations.

## Logical data contracts
These are logical fields, not physical database DDL. IDs are stable opaque identifiers. All operational dates are local Asia/Jakarta business dates in the initial demo; benchmark dates retain source semantics. Quantities and currency use exact decimal arithmetic at inventory boundaries; IDR costs use integer rupiah. Canonical ingredient unit is kg, L or count, with a verified conversion required for cross-unit quantities. Mass reporting includes only convertible quantities and discloses coverage.

| Entity | Required fields | Constraints |
|---|---|---|
| source | source_id, kind, origin, version, license_status, acquired_at, content_hash or generator_run_id | kind = observed, synthetic, derived; derived references parent sources and transformation version |
| item | item_id, name, unit, source_id | unique ID; optional verified kg_per_unit |
| demand | location_id, item_id, period, granularity, quantity, unit, target_kind, source_id | unique location/item/period/granularity within series; quantity >= 0; target_kind = sales, orders, consumption, simulated_demand; availability flag nullable |
| batch | batch_id, item_id, received_on, expiry_on, received_qty, eligibility, source_id | expiry_on is first unusable date; expiry may be unknown; receipt before known expiry; eligibility = eligible, blocked, unknown |
| movement | event_id, batch_id, occurred_at, kind, quantity, source_id | positive quantity; receipt, consumption, discard, adjustment_in, adjustment_out; idempotent event ID; no negative running balance |
| supplier_term | term_id, item_id, supplier_id, lead_days, pack_qty, min_order_qty, shelf_life_days, unit_cost, currency, source_id | nonnegative integer lead_days; positive pack_qty and shelf_life_days; nonnegative minimum and cost; missing terms explicit |
| inbound | inbound_id, item_id, arrival_on, quantity, expiry_on, status, source_id | only confirmed receipts counted; known expiry required for usable projection |
| waste | event_id, movement_id, reason, measurement_kind, source_id | linked discard movement is authoritative for quantity; measured vs estimated vs simulated distinct |
| recipe (conditional) | recipe_version, menu_id, item_id, quantity_per_portion, unit, effective_from, source_id | only required for menu-level operational input; no invented conversion of benchmark retail sales |

## Ingestion and validation
- Preserve raw archive unchanged, record SHA-256 and licensing decision; do not commit restricted archives or credentials. Store import manifest with source ID, schema version, row counts, rejected rows and transformation version.
- Validate required columns, types, units, uniqueness, foreign keys, temporal coverage and join cardinality. Reject conflicting duplicates; exact repeated import must not create new observations or movements. Validate before committing an import; report row errors.
- Missing quantity is unknown, not zero. Explicit zero is valid. Missing dates may be filled with zero only with source evidence of complete observation coverage. Unknown availability means sales may be censored; no correction without evidence.
- For M5, inspect actual files before mapping item/store/day sales; join calendar by day and optional prices by item/store/week only after cardinality checks. Select one store and a bounded FOODS subset deterministically before model evaluation. Preserve unit counts. Do not infer actual food waste from sales.
- For weekly Genpact, retain week index and meal/center keys; run only weekly benchmark if selected. Do not fabricate dates or recipes.

## Operational simulation contract
Separate synthetic scenario from public benchmark. Initial proposal: 5 ingredients in kg, 180 days of daily demand, first 120 for historical initialization, remaining 60 for replay; configurable seed (default 42), documented demand level, weekly pattern, noise, shelf life, lead time, cost and pack size per ingredient. All these are illustrative assumptions, not estimates of Indonesian businesses. Nonnegative demand; quantities rounded consistently to declared precision. Generate demand independently of any policy and retain latent demand separately from fulfilled consumption. Generate shared exogenous inputs before policy replay; no policy can access future realized demand. Persist configuration, seed, generator version and generated data hashes. Include stress fixtures for high demand, low demand, near expiry, long lead time, insufficient budget and missing data. No random generation in deterministic unit tests.

## Daily event order
At start of each day: expire batches with expiry_on <= day; receive confirmed arrivals; reject blocked/expired arrivals from usable stock; compute decision from history through previous day and current state; receive same-day orders if lead_days = 0; fulfill realized demand by FEFO; record unmet demand; close day. Future arrivals are not available before their arrival date. New batch expiry = arrival_on + shelf_life_days. Actual waste is recorded on discard, not merely on forecast or risk detection. In simulation, expiry discard is explicitly simulated. Unknown eligibility/expiry excluded from usable projection and surfaced as unknown. Actual stock balance derives from movement ledger; simulated replay is isolated from live records.

## Acceptance tests
Duplicate import idempotent; conflicting duplicate rejected; missing quantity not zero; incompatible units rejected; receipt/expiry boundary respected; blocked stock never allocated; movement balance never negative; discard counted once; same seed/config produces same output; mixed provenance retained; no future data exposed to policy; mass conversion missing is reported, not fabricated.
