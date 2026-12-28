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

Sidebar labels: Ringkasan, Persediaan, Permintaan, Prediksi & Risiko, Pengadaan, Asisten AI, Limbah. Header shows authorized location, data mode, session menu. Viewer has read-only access; operator mutations require server authorization. Proposed auth flow, owner-approved: POST/GET/DELETE /session, server-side revocable sessions in secure HttpOnly cookies, CSRF token required on cookie-authenticated mutations, operator/viewer roles, administrative CLI provisioning and no public registration. Session credentials use the configured authentication adapter.

## Screen contracts
### Overview
Show actual waste for selected period, projected expiry waste for analysis horizon, pending proposals and stock risk summary. Render different provenance and time windows explicitly. Chart: observed and forecast demand for a selected item. Primary action opens analysis workspace. Never calculate business KPIs in browser. API: GET /metrics, /inventory/batches, /proposals, /demand and the persisted forecast/risk read routes in API_CONTRACT.

### Inventory
Item filter, batch table with receipt date, first unusable date, usable quantity, unit and eligibility. Register batch and receipt atomically via POST /inventory/batches. Record consumption or adjustment via POST /inventory/movements according to supported kinds. Waste disposal requires a batch and routes to the waste form. Show validation error for negative resulting stock and missing required fields. No client-only FEFO enforcement. Unknown expiry is shown explicitly.

### Demand
Register source provenance through GET/POST /sources before accepting operational records. CSV import includes source metadata, selected file and explicit submit. POST /imports/demand; show accepted count or row-level rejection errors; atomic import means no success if any row is invalid. History table and chart use GET /demand; distinguish observed sales from true demand. Do not claim stockout-adjusted demand if not available.

### Forecast and risk
Select item(s), as-of date and horizon; default to seven days and allow 1–30 days. Out-of-range requests and horizons unsupported by the selected model are rejected with 422; show an actionable error and no partial points. Create snapshot, then forecast and risk report using POST /snapshots, /forecasts, /risk-reports. Persisted results reload through GET /forecasts/{id} and GET /risk-reports/{id}; evidence details use GET /evidence/{id}. Display model/version, cutoff, status, forecast points, limitations and batch projections. Display unavailable when history is insufficient. Do not show calibrated confidence or risk probabilities unless returned with validation. Show projected shortage separately. Results retain snapshot context.

### Procurement
View and create suppliers, select suppliers for terms, and edit supplier names or active status through GET/POST/PATCH /suppliers. Supplier codes are immutable; deactivation preserves history and removes active terms from future recommendations. Reactivation does not restore terms. Maintain at most one active supplier term per ingredient/location. Create or update terms only through supported routes. Input an explicit non-negative budget, a complete ordered item-priority list, safety targets and finite bounds; POST /procurement-plans against snapshot/forecast. Display proposed quantities, expected arrival, costs, total budget, infeasibility and tradeoffs. Reload persisted plans with GET /procurement-plans/{id}. Create pending proposal with POST /proposals; list/detail via GET /proposals and /proposals/{id}. Approve/reject using expected_version and optional reason via POST /proposals/{id}/decision. Handle 409 stale by requiring new analysis; no automatic retry of stale approval. Approval records a decision only; never claims supplier order placed.

### Agent workspace
Desktop two-column conversation and evidence pane; mobile stacked evidence disclosure. User enters a question; POST /agent/runs; pending state while server runs, then render explanation, evidence IDs and optional proposal. Example prompts: 'Bahan mana yang berisiko terbuang?' and 'Susun rekomendasi pengadaan tujuh hari.' No simulated streaming or fabricated tool activity; display execution progress only if backend provides it. Approval uses the same proposal UI and authorization as procurement. If LLM unavailable, offer navigation to deterministic analysis, not fake agent output. Conversation persistence or multi-turn context is not assumed by current contract. Before submission, retain the exact request body and idempotency key in actor/location-scoped session storage. If delivery is uncertain, disable a different submission and offer an explicit same-key replay to recover the stored result; never silently create a replacement mutation with a new key.

### Waste
Select eligible location and required batch, quantity, date, reason and measurement kind. POST /waste records discard and waste atomically; reject duplicate event and quantity above stock. Display measured versus simulated waste separately. Historical metrics via GET /metrics. No double counting with movement ledger.

## Error and interaction contract
401: return to supported authentication flow; 403: show access denied; 404: show unavailable resource; 409: refresh state or re-evaluate proposal; 413: file too large; 422: field/row feedback; 429: respect retry policy; 503: dependency unavailable. Retain input where safe. Mutation buttons disabled while pending; use server idempotency contract and preserve the original request body and key for same-request replay. For an uncertain agent response, show a specific recovery action, block changed/new agent submissions until replay resolves, and render the actual recovered API result. Server is authority on location, roles, quantities and decisions.

## NW-018 implementation evidence
The authenticated shell uses `GET/POST/DELETE /session` through the same-origin Next.js `/api` proxy. The proxy allowlists session routes and the exact NW-018 location route/method pairs, forwards HttpOnly cookies and CSRF/idempotency headers, rejects a foreign browser `Origin`, and forwards same-origin mutations to the API without exposing API credentials in client configuration. The browser does not persist session credentials. `GET /session` is the authority for the current user, CSRF token and authorized public location UUIDs; expired sessions return to the sign-in screen. Operator and viewer presentation follows the current membership role, while the API remains authoritative for every write.

Implemented authenticated pages are `/`, `/inventory`, `/demand` and `/waste`. The inventory page uses server batches, metrics, supplier terms, inbound, and master-data APIs; demand supports item/date filters, cursor pagination and CSV import; waste records against an existing physical batch and displays the API's recorded waste metrics; inbound receipt uses the versioned receive operation. Source forms distinguish synthetic generator IDs from observed/derived UTC acquisition times and content hashes; derived records require selected same-location parent sources and a transformation version. Operator forms are omitted for viewers. Forecast/risk and procurement routes were activated in NW-019; agent remains deferred to NW-020. The application shell, demand import/retrieval, derived source lineage, role presentation, session expiry and logout were exercised in a real browser against an isolated PostgreSQL API. Replaying a source identity did not create another source, and the required source-origin field prevented an empty submission. A 390×844 viewport confirmed wide tables scroll within their wrappers; mobile navigation opened and dismissed with Escape.

## NW-019 implementation evidence
`/forecast` creates and reloads server-persisted snapshots, provisional forecasts and FEFO risk reports using the selected operational date and 7-day default horizon. The UI distinguishes historical simulated demand from predictions, displays the `simulated_demand` provenance, model/version/cutoff, actual waste separately from projected expiry, and the server's item and batch evidence. `/procurement` requires an explicit integer IDR budget, a complete operator ranking and finite maximum for every item; it reloads persisted recommendations and proposal evidence without reproducing optimization or money calculations in the browser. The 2026-12-14 isolated browser run used forecast `e2e4fa4c-ebae-4e9b-9e67-2f4bf81d176c`, risk `c846492c-4c0f-4079-bbf1-3ec185b534e4`, and snapshot `9be0578f-632f-44d7-ad4b-4f338fe94408`. The provisional `last_observation_naive` / `baseline-v1` plan `49a28f5b-ccca-41f4-a1da-75f735423cb4` used a Rp500,000 budget, recommended 10, 7, 13 and 4 kg across four item series, estimated Rp306,000, and showed Rp194,000 remaining. This is an estimate, not actual spending. Pending proposal `5cfac6b6-76ed-4320-84b7-93165fb9ad9f` displayed its plan/snapshot/risk lineage and Jakarta expiry. Earlier browser proposals `f3cfae14-58b5-4399-85d9-de27c9a4ffa5` and `25b444c6-7291-4617-bc97-b1db415b8d5f` were approved and rejected by explicit operator confirmation; expired proposal `5a069d0c-d426-4b92-8c34-33659bd00a57` and stale proposal `95145e77-e6d8-4318-8489-fb2bb70cfca8` displayed non-actionable states. API checks returned 409 for expired/stale decisions and 403 for viewer decision writes; viewer proposal reads returned 200. Approval did not submit purchasing or payment; all observed movement timestamps preceded the decision records. The isolated database remained at Alembic head `1eac8a05914a`; the development database remained at the same head with `nw002_probe=16016`. No dependencies were added. Desktop and mobile forecast/procurement screens and the confirmation dialog were captured and inspected in the browser; the capture interface supplied inline images but no filesystem paths, so the screenshot-path deliverable remains outstanding and NW-019 remains open.

## Acceptance tests
1. Operator imports valid history, records batch, runs forecast/risk/plan, creates and approves a proposal; actual decision is persisted and no supplier order occurs.
2. Invalid CSV rejects atomically with actionable row errors; missing data never renders as zero.
3. Viewer cannot mutate via UI or API; direct route access does not bypass checks.
4. Stale proposal returns 409, remains unapproved and presents re-analysis action.
5. Agent unavailable does not fabricate an answer; deterministic features remain accessible.
6. Waste recording creates one discard only; retries do not duplicate stock changes.
7. All pages support keyboard, responsive layout and explicit provenance; no invented chart values.
8. Supplier setup supports create, select, rename and deactivate; codes cannot be edited, inactive suppliers cannot receive new terms, historical terms remain visible, and reactivation does not reactivate terms.

## Dashboard and analytics presentation
Metrics use the response and date/provenance semantics in API_CONTRACT.md. The overview renders each metric's unit, period, availability, provenance and limitations from the API, and never aggregates or derives business metrics in the browser. Physical/usable/expired/expiring inventory, demand, recorded waste, projected risk, procurement estimates and proposal decisions remain distinct. The dashboard and agent route are implemented under NW-020; formal accessibility review remains part of NW-022.

## NW-019R architecture and verification record (2026-12-14)

The original `apps/web/app/components/workspace.tsx` combined session handling, shell/navigation, data loading, forms and every operational page in 2,697 lines. It was removed; those responsibilities now live in the workspace provider (443 lines), dashboard shell (210 lines), route composition and feature modules. The original `apps/web/app/components/analysis-workspace.tsx` was 1,690 lines; its current coordinator is 896 lines, with forecast results (299 lines), procurement results (320 lines), decision dialog, shared evidence, types and formatting extracted. The `apps/web/app/[...slug]/page.tsx` catch-all is removed and each route has its own `page.tsx`. Inventory remains a focused but substantial 804-line page; inbound and supplier management are separate modules. These line counts describe the current implementation and do not represent a size target.

The App Router now uses `app/(dashboard)/` for `/`, `/inventory`, `/demand`, `/waste`, `/forecast`, `/procurement` and `/agent`, preserving public URLs. A separate `(auth)` route group was not introduced because sign-in remains the existing signed-out shell at the same URLs. `app/layout.tsx`, route layouts and `page.tsx` files remain Server Components; the session provider, navigation, feature route coordinators and interactive forms/results are Client Components. `app/api/[...segments]/route.ts` remains the same-origin proxy and retains its route/method allowlist, origin validation, HttpOnly session forwarding, CSRF/idempotency headers, no-store behavior and timeout. API request/error handling remains centralized in `app/lib/api.ts`.

The verified tree is:

```text
apps/web/
├── app/
│   ├── (dashboard)/
│   │   ├── agent/page.tsx
│   │   ├── demand/page.tsx
│   │   ├── forecast/page.tsx
│   │   ├── inventory/page.tsx
│   │   ├── procurement/page.tsx
│   │   ├── waste/page.tsx
│   │   ├── page.tsx
│   │   ├── layout.tsx
│   │   ├── loading.tsx
│   │   └── error.tsx
│   ├── api/[...segments]/route.ts
│   ├── globals.css
│   ├── layout.tsx
│   └── lib/api.ts
├── components/layout/{dashboard-shell,primary-navigation}.tsx
├── components/shared/{data-table,evidence,forms}.tsx
├── features/
│   ├── analysis/{analysis-route,analysis-workspace}.tsx
│   │   └── {format,types}.ts
│   ├── demand/{demand-page,demand-route}.tsx
│   ├── forecast/forecast-results.tsx
│   ├── inbound/inbound-panel.tsx
│   ├── inventory/{inventory-page,inventory-route}.tsx
│   ├── master-data/selectors.tsx
│   ├── overview/{overview,overview-route}.tsx
│   ├── procurement/{decision-dialog,procurement-results}.tsx
│   ├── suppliers/supplier-management.tsx
│   ├── waste/{waste-page,waste-route}.tsx
│   └── workspace/{provider.tsx,types.ts}
└── lib/format.ts
```

The tree is organized around `components/layout`, `components/shared`, `features` and `lib`; route files compose their owning feature. No second application source root or backend was added. The global icon dependency is pinned to `@phosphor-icons/react` 2.1.10 in `package.json` and `bun.lock`, the registry’s latest stable version checked for this change. Navigation uses `SquaresFourIcon` (Ringkasan), `PackageIcon` (Persediaan), `ChartBarIcon` (Permintaan), `ChartLineUpIcon` (Prediksi & Risiko), `ShoppingCartIcon` (Pengadaan), `RobotIcon` (Asisten AI placeholder) and `TrashIcon` (Limbah), with 20px sidebar icons, visible labels, `aria-current`, and decorative icon hiding.

Real-browser verification used an operator account and explicitly guarded isolated PostgreSQL database `nirwaste_nw016r_verify_nw018_20261213_a1`, head `1eac8a05914a`. The original seed-42 bundle was not changed. A separate test-only synthetic run (seed 42, historical dates 2026-08-16 through 2026-12-13) supplied 600 historical observations for five items; no evaluation rows were imported. The current Jakarta cutoff (2026-12-14) produced available provisional `last_observation_naive` / `baseline-v1` forecast `f5a296dd-a142-48d8-bcb2-3d00a04c9c6c`, risk report `0ebd0d09-8ddf-4bc6-96be-5f9e9ef7bcc3`, and snapshot `9c1aee0d-f371-4b46-aa2c-586ae7a48076`. With explicit item priorities and Rp500,000 budget, the server persisted plan `005a3be1-d240-438c-8f8b-94a4b6e5b6ff`, estimated at Rp450,000 (Rp50,000 remaining); recommendations were 10 kg each for Vegetables, Chicken and Eggs, while Milk and Rice had no feasible positive order. Proposal `1168b5f5-b364-46c3-b44c-70a0184a501f` was created pending and then approved through the explicit confirmation dialog. PostgreSQL showed one approval decision, 10 original receipt movements, zero inbound records and zero waste records. The task-owned account and its isolated location were removed afterward. Read-only verification confirmed development database `nirwaste`, head `1eac8a05914a`, `nw002_probe=16016`.

Desktop rendering was visually inspected for the shell, inventory, forecast/risk, procurement, pending proposal and approval confirmation. At a 390×844 mobile viewport, the navigation drawer opened and closed after route selection; `documentElement.scrollWidth` and `body.scrollWidth` were both 375 CSS px against a 390px viewport, with no horizontal overflow. Inline browser images were inspected, but no local screenshot file export path was available. Under the NW-020 owner authorization, saved NW-019 screenshot files are deferred to NW-022; route, workflow and responsive-layout checks remain recorded separately from that deliverable.

## NW-020 overview and agent evidence (2026-12-14)

The authenticated overview uses the NW-017 metrics API with inclusive date, item and provenance filters; it renders API availability, operational cutoff, stale evidence and limitations without converting null to zero or combining incompatible units. Persisted demand and forecast series use their own API records. Procurement amounts remain estimates, and projected expiry remains separate from recorded waste. The `/agent` route is operator-only for execution, validates explicit budget, full item priority and finite per-item quantity bounds for proposal requests, submits through the same-origin proxy with CSRF and idempotency headers, and renders actual tool outcomes, evidence IDs, limitations and proposal status. The existing procurement route displays the linked proposal; no separate approval flow was added.

One real-browser run against isolated PostgreSQL `nirwaste_nw016r_verify_nw018_20261213_a1` used `gemini-3.5-flash-lite` and created a current-date synthetic snapshot, provisional forecast, risk report, procurement plan and one pending proposal. Agent run `43b69a38-82de-46ac-ab17-a792099438a3` executed `get_inventory`, `forecast_demand`, `analyze_waste_risk`, `recommend_procurement`, and `create_proposal`; all five tool calls succeeded and six evidence IDs were persisted. The plan `791e97a3-2cae-46c7-8a47-986903c649bf` used the operator's Rp500,000 budget and exact configured bounds; total line cost was Rp500,000. Proposal `a442031c-67f7-4962-8265-0b6adb152cee` was visibly pending in `/procurement`, with Jakarta expiry shown. PostgreSQL recorded one agent run, one plan, one proposal, zero decisions, five opening stock movements, zero inbound and zero waste rows. API duration was 12.983 seconds and reported 21,164 total tokens over five provider requests (prompt 20,466; candidate 698; cached 6,043 overlaps the total).

The final provider response was unavailable (`provider_unavailable`), so the run correctly returned `partial` even though the requested persisted proposal and tool evidence existed. The exact live idempotency replay was not verified in this browser run; backend replay behavior remains covered by the agent API regression suite. The overview and agent were visually inspected at the available desktop viewport, but a 390×844 inspection of these two routes is **NOT VERIFIED** because this browser interface did not expose viewport control. Local screenshot files are also **NOT VERIFIED**. NW-018's recorded browser evidence does not separately demonstrate supplier rename/deactivation with inactive-term behavior; retain that operational check for NW-022 rather than infer it from creation/term evidence.

Final guarded quality verification passed with 112 backend tests, 3 frontend smoke tests, Ruff/format, Pyright (0 diagnostics), locked dependencies, backend build, frontend lint/format/typecheck/build, and `git diff --check`. The development DB stayed at Alembic head `1eac8a05914a` with `nw002_probe=16016`. NW-020 remains open on the live provider result and the unverified checks above.
### NW-020 acceptance follow-up (2026-12-16)

When the API returns a verified fallback, the assistant shows the verified proposal and explicitly identifies unavailable Gemini narration. The 390×844 browser check verified the overview filters and a 313 px chart. The agent composer and constraints fit the viewport, and controlled browser responses exercised partial, unavailable, error and fallback states without document overflow. The desktop overview and fallback were checked at 1280×720. Loading was seen during the live submission. Saved screenshot files remain assigned to NW-022.

# Proposal expiration

Show the server-provided expiry timestamp in the user's Asia/Jakarta operational timezone. Pending proposals become non-actionable at `now >= expires_at`; distinguish expired and revision-stale states. Approved and rejected remain terminal. Retried successful decisions return the stored decision even after expiry.

## Visual refinement review (2026-12-25)

The presentation pass uses the supplied forest-green mark, warm ivory canvas, neutral slate-green text, stronger active navigation, responsive page spacing, clearer panel/table/form/status contrast, and a dashed forecast series. Existing App Router and feature modules, Phosphor navigation icons, same-origin proxy, API requests, authorization, and domain behavior were preserved. The rendered signed-out state was inspected at the available 1280×720 browser viewport; its unavailable-service error was truthful because FastAPI was not running. The browser surface did not expose viewport override, and no authenticated account was used, so 1440×900, 768×1024, 390×844, and signed-in routes were **NOT VERIFIED** in this pass. Browser screenshots were viewable inline but could not be exported to an approved local artifact directory. Static token contrast calculations for main text, muted text, primary action, navigation text, warning, and danger pairs were respectively 13.10:1, 6.44:1, 8.96:1, 9.77:1, 5.60:1, and 6.34:1; these calculations do not replace a full rendered-state accessibility audit.

## Agricultural intelligence redesign (2026-12-26)

This section supersedes the layout descriptions above. Contracts, authorization, forecasting defaults and procurement policy are unchanged.

| Screen | Composition |
|---|---|
| Sign-in | Photograph with the logo's cut corners and the statement "Keputusan lebih baik. Lebih sedikit yang terbuang." (an aspiration, not a measured result), beside the account form. On phones the photograph becomes a header above the form. |
| Ringkasan | One sentence from the current projected-expiry metric; stock ledger; decision panel with pending count, plan budget and order lines; demand chart; recorded waste. All metrics with provenance stay in one disclosure. |
| Persediaan | One ingredient selector for three tabs: Stok dan batch, Barang masuk, Data master. Receiving goods uses an in-page confirmation dialog. |
| Permintaan | Chart of one target kind at a time, record table, CSV import. |
| Prediksi & Risiko | Setup row, ingredient list ordered by the server, then chart and risk for one ingredient. Opens on the ingredient with the largest projected expiry. Evidence from this session, or else the current-revision reports, loads on entry. |
| Pengadaan | Tinjau proposal opens on the first pending proposal. Susun rencana holds the evidence, operator limits, result and submission. Viewers see only the review. |
| Limbah | Recorded waste, batches with physical stock, disposal form. Projections are not shown here. |
| Asisten AI | Request and operator limits on the left; submitted request, outcome, proposal hand-off, tool steps and evidence on the right. |

Behaviour corrected with the redesign:
- The supplier price field said "per kemasan"; the server multiplies it by quantity in the canonical unit, so it now reads "Harga per {satuan}".
- The unit preselects the ingredient's canonical unit.
- A refused decision keeps its reason on screen after the proposal reloads.
- A proposal created from a plan opens with that plan.
- Known English server messages are shown in Indonesian; unknown ones stay verbatim.

The location selector displays a short public identifier because the session response supplies no location name. Its value remains the complete location UUID.

### Verification record (2026-12-26)

Run against the production build and the guarded isolated database `nirwaste_redesign_demo_20261226_a1` (Alembic head `1eac8a05914a`), with simulated data.

| Check | Outcome |
|---|---|
| `scripts/verify.sh` on `nirwaste_nw016r_redesign_quality_20261226_a1` | PASS: 179 backend tests, 3 smoke tests, Ruff, Pyright, ESLint, Prettier, TypeScript, both builds, `git diff --check` |
| Frontend lint, format, typecheck, build and smoke, repeated after the last layout edits | PASS |
| Browser click-through | PASS, 58 checks: operator forms, dialogs, imports, forecast, plan, approve, reject and 409 refusal; viewer routes without write controls; mobile drawer focus, Escape and reduced motion |
| Eight screens at 1440×900, 1280×720, 768×1024 and 390×844, operator and viewer | PASS: 64 captures, no document overflow and no element clipped outside a scroll region |
| Development database | Unchanged at `1eac8a05914a`, `nw002_probe=16016` |

Assistant states *complete*, *partial* and *fallback* were rendered from mocked browser responses; those files are named `MOCK`. The *unavailable* state came from the real API. Three analysis requests reached the live Gemini service unintentionally during testing, because an empty environment variable falls back to `apps/api/.env`. Two returned `complete` and one `partial` (`provider_unavailable`). They are not acceptance evidence.

**NOT VERIFIED:** a live Gemini run that creates a proposal in the new layout, screen-reader output, browsers other than Chromium, physical devices, and Core Web Vitals. Contrast was calculated for the token pairs, not audited in every rendered state. NW-022 and NW-023 remain open, and earlier failed policy acceptance outcomes stand.

Captures and SHA-256 sums are in `docs/design/evidence/2026-12-26-redesign/`. In full-page captures the sticky decision bar appears mid-page; in use it stays at the bottom of the window.
