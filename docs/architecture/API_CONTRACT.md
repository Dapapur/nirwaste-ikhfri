# NIRWASTE - API Contract
Version 0.1.0 | Proposed | 2026-12-11

## Conventions
JSON REST under /api/v1; OpenAPI generated from server schemas during implementation, not yet generated. All location-scoped routes require authenticated membership. Operator writes, viewer reads; agent tools use initiating operator scope and narrower permissions. IDs UUID strings, quantities decimal strings, costs integer IDR, dates YYYY-MM-DD, timestamps RFC3339 UTC. Request IDs in responses/logs. Lists use bounded pagination (default 50, max 100). Reject unknown or invalid fields; do not silently coerce missing quantities to zero. Error body: {"error":{"code":"STALE_PROPOSAL","message":"Re-evaluate proposal","request_id":"...","details":{}}}. 401 unauthenticated, 403 forbidden, 404 missing or concealed out-of-scope object, 409 conflict/stale/idempotency mismatch, 413 upload too large, 422 invalid input, 429 rate limit, 503 unavailable dependency. Domain infeasibility is a structured analysis outcome, not a server crash.

## Endpoints
Paths below relative to /api/v1/locations/{location_id}, except health and session endpoints. Request/response fields are minimum proposed contracts; derive strict schemas from P03. Do not invent data or write unrestricted CRUD for every table.

| Method and path | Request | Success response |
|---|---|---|
| GET /health/live (root) | none | 200 process status |
| GET /health/ready (root) | none | 200 ready or 503 |
| GET /session (API root) | authenticated session | 200 actor, memberships |
| GET /items | cursor, limit | 200 items with unit and source |
| POST /items | name, unit, source reference | 201 item |
| POST /imports/demand | multipart CSV, source metadata | 201 import ID, counts; invalid rows reject entire import with row errors |
| GET /demand | item_id, from, to | 200 series with target_kind, granularity, provenance |
| GET /inventory/batches | item_id, cursor | 200 batch balances, eligibility, expiry, state revision |
| POST /inventory/batches | item, receipt date, expiry or null, eligibility, received_qty, source | 201 batch and receipt movement atomically |
| POST /inventory/movements | event_id, batch_id, kind, quantity, occurred_at, source | 201 movement; discard uses waste route |
| POST /waste | event_id, batch_id, quantity, reason, occurred_at, source, measurement_kind | 201 waste and discard movement atomically |
| GET /supplier-terms | item_id | 200 terms |
| PUT /supplier-terms/{term_id} | item, supplier, lead_days, pack_qty, min_order_qty, shelf_life_days, unit_cost, source | 200 validated terms |
| GET /inbound | item_id | 200 confirmed and other statuses |
| POST /inbound | item, arrival, quantity, expiry, status, source | 201 inbound record; not a supplier order |
| POST /snapshots | as_of | 201 immutable snapshot ID and revision |
| POST /forecasts | snapshot_id, item_ids, horizon_days | 201 forecast run and dated points, status, model/version, cutoff |
| POST /risk-reports | snapshot_id, forecast_ids | 201 report, batch results, projected shortage, assumptions |
| POST /procurement-plans | snapshot_id, forecast_ids, budget_idr, safety targets, finite order bounds | 201 plan, line quantities, costs, residual risk, feasibility status |
| POST /agent/runs | message, optional snapshot_id | 201 run result, evidence IDs, explanation, optional pending proposal ID |
| POST /proposals | plan_id | 201 pending proposal ID and version |
| GET /proposals | status, cursor | 200 proposals |
| GET /proposals/{id} | none | 200 proposal, evidence, version and status |
| POST /proposals/{id}/decision | action approve/reject, expected_version, optional reason | 200 decision, actor, time, resulting status |
| GET /metrics | from, to, provenance filter | 200 measured or simulated metrics, units and coverage |

Session login/logout transport is selected with authentication library; no custom password protocol. Source registration/import UI must capture provenance before accepting operational records. Inbound receipt reconciliation must atomically mark confirmed inbound received and create its receipt movement once; expose a dedicated receipt action when implementing inbound. Direct batch entry cannot duplicate that receipt. All mutation POSTs require Idempotency-Key, scoped by actor/location/route; same payload returns original result, different payload returns 409. PUT uses version precondition to prevent lost updates.

## Example procurement response (illustrative fixture)
```json
{"plan_id":"fixture-plan","snapshot_id":"fixture-snapshot","status":"feasible","currency":"IDR","lines":[{"item_id":"fixture-item","quantity":"4","unit":"kg","arrival_on":"2026-12-12","cost_idr":40000}],"projected_unmet_demand":"3","unit":"kg","limitations":["Shortage before supplier arrival cannot be resolved by this order."]}
```
Fixture IDs above are readable aliases only; real API uses UUIDs. Multi-item shortage and risk must be grouped by compatible unit/item, never sum unlike units. Feasible means constraints satisfied, not zero shortage. Status values distinguish unavailable, feasible and no feasible positive order; zero order remains valid when constraints permit. Evidence contains provenance, model version and dates. Missing cost is not zero.

## Proposal lifecycle
Pending -> approved or rejected; pending becomes stale if revision changes or validity expires. Stale proposals cannot be approved; generate new plan and proposal. Decision uses transaction and row locks, checks authorization, expected version and current revision; duplicate identical retry returns original decision. No approval triggers purchase, payment, supplier communication or inventory adjustment. Agent cannot call decision endpoint. Numeric UI fields are rendered from structured evidence, not model prose.

## Contract tests
Check valid and invalid imports, duplicate retry/mismatched retry, negative stock, unknown expiry, inaccessible location, viewer write, expired or stale proposal, simultaneous decisions, provider failure, missing forecasts, no feasible positive order, mixed units, pagination and upload limits. Ensure agent cannot invoke human-only endpoints. Verify generated OpenAPI matches actual implementation and use it to generate frontend types if justified. No tests executed yet.
