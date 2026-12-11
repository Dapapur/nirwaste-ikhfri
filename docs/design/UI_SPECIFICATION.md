# NIRWASTE UI Specification
Version 0.1.0 | Proposed | 2026-12-11

## Scope and authority
PRD defines behavior; API_CONTRACT defines transport; DATA_SPECIFICATION defines units and provenance; DESIGN_SYSTEM defines presentation. This document specifies a single-location operator workflow. Do not fabricate endpoints, UI data or success states. Resolve contract gaps before implementing affected features.

## Navigation
| Route | Purpose | PRD |
|---|---|---|
| / | Overview | FR-08 |
| /inventory | Items, batches, movements | FR-02 |
| /demand | History and import | FR-01 |
| /forecast | Forecast and risk analysis | FR-03, FR-04 |
| /procurement | Supplier terms, plans, proposals | FR-05, FR-07 |
| /agent | Agent workspace | FR-06 |
| /waste | Waste recording and analytics | FR-09, FR-08 |

Sidebar labels: Ringkasan, Persediaan, Permintaan, Prediksi & Risiko, Pengadaan, Asisten AI, Limbah. Header shows authorized location, data mode, session menu. Viewer has read-only access; operator mutations require server authorization. Authentication entry depends on session implementation; do not invent login API.

## Screen contracts
### Overview
Show actual waste for selected period, projected expiry waste for analysis horizon, pending proposals and stock risk summary. Render different provenance and time windows explicitly. Chart: observed and forecast demand for a selected item. Primary action opens analysis workspace. Never calculate business KPIs in browser. API: GET /metrics, /inventory/batches, /proposals, /demand; forecast/risk retrieval availability must be confirmed.

### Inventory
Item filter, batch table with receipt date, first unusable date, usable quantity, unit and eligibility. Register batch and receipt atomically via POST /inventory/batches. Record consumption or adjustment via POST /inventory/movements according to supported kinds. Waste disposal routes to waste form. Show validation error for negative resulting stock and missing required fields. No client-only FEFO enforcement. Unknown expiry is shown explicitly.

### Demand
CSV import with source metadata, selected file and explicit submit. POST /imports/demand; show accepted count or row-level rejection errors; atomic import means no success if any row is invalid. History table and chart use GET /demand; distinguish observed sales from true demand. Do not claim stockout-adjusted demand if not available.

### Forecast and risk
Select item(s), as-of date and horizon; create snapshot, then forecast and risk report using POST /snapshots, /forecasts, /risk-reports. Display model/version, cutoff, status, forecast points, limitations and batch projections. Display unavailable when history insufficient. Do not show calibrated confidence or risk probabilities unless returned with validation. Show projected shortage separately. Results retain snapshot context.

### Procurement
View supplier terms and confirmed inbound, edit authorized terms only using supported routes. Input budget, safety targets and finite bounds; POST /procurement-plans against snapshot/forecast. Display proposed quantities, expected arrival, costs, total budget, infeasibility and tradeoffs. Create pending proposal with POST /proposals; list/detail via GET /proposals and /proposals/{id}. Approve/reject using expected_version and optional reason via POST /proposals/{id}/decision. Handle 409 stale by requiring new analysis; no automatic retry of stale approval. Approval records a decision only; never claims supplier order placed.

### Agent workspace
Desktop two-column conversation and evidence pane; mobile stacked evidence disclosure. User enters a question; POST /agent/runs; pending state while server runs, then render explanation, evidence IDs and optional proposal. Example prompts: 'Bahan mana yang berisiko terbuang?' and 'Susun rekomendasi pengadaan tujuh hari.' No simulated streaming or fabricated tool activity; display execution progress only if backend provides it. Approval uses the same proposal UI and authorization as procurement. If LLM unavailable, offer navigation to deterministic analysis, not fake agent output. Conversation persistence or multi-turn context is not assumed by current contract.

### Waste
Select eligible location and batch, quantity, date, reason and measurement kind. POST /waste records discard and waste atomically; reject duplicate event and quantity above stock. Display measured versus simulated waste separately. Historical metrics via GET /metrics. No double counting with movement ledger.

## Error and interaction contract
401: return to supported authentication flow; 403: show access denied; 404: show unavailable resource; 409: refresh state or re-evaluate proposal; 413: file too large; 422: field/row feedback; 429: respect retry policy; 503: dependency unavailable. Retain input where safe. Mutation buttons disabled while pending; use server idempotency contract and preserve key for retry of same request. Server is authority on location, roles, quantities and decisions.

## Acceptance tests
1. Operator imports valid history, records batch, runs forecast/risk/plan, creates and approves a proposal; actual decision is persisted and no supplier order occurs.
2. Invalid CSV rejects atomically with actionable row errors; missing data never renders as zero.
3. Viewer cannot mutate via UI or API; direct route access does not bypass checks.
4. Stale proposal returns 409, remains unapproved and presents re-analysis action.
5. Agent unavailable does not fabricate an answer; deterministic features remain accessible.
6. Waste recording creates one discard only; retries do not duplicate stock changes.
7. All pages support keyboard, responsive layout and explicit provenance; no invented chart values.

## Open contract gaps
Confirm read endpoints for persisted forecasts, risk reports, procurement plans and evidence details before enabling deep links/reloads; POST results may be rendered in the current session only until then. Confirm authentication entry, metrics response schema, permitted movement kinds, and supplier terms creation workflow. Do not silently extend P04. P06/P07 must resolve these gaps before related tasks. No actual UI, accessibility audit or browser tests performed yet.
