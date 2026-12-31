# NIRWASTE research prototype demo and release gate
Proposed research prototype release candidate v0.1.0 | Owner review | 2026-12-25

This record freezes the current implementation as a research prototype release candidate for review. It does not create a Git tag, publish a release, deploy the application, close NW-022 or NW-023, or authorize production use.

| Dimension | Final review status | Evidence boundary |
|---|---|---|
| Functional synthetic demonstration | **VERIFIED** | Guarded isolated PostgreSQL; synthetic demand, batches, forecast, risk, bounded plan, proposal and explicit human decision. |
| Browser and accessibility review | **PARTIAL** | Seven routes and desktop/mobile review exist; proposal dialog keyboard navigation, cancellation, focus restoration and confirmation were verified. Other route-level errors and formal accessibility coverage remain incomplete. |
| Screenshot documentation | **INCOMPLETE** | Browser capture was visible inline; the available tool has no local export. No file paths or screenshot manifest are claimed. |
| Public forecasting benchmark | **COMPLETE** | Frozen FreshRetailNet observed retail-sales benchmark. It does not establish restaurant ingredient-demand accuracy. |
| Procurement policy efficacy | **FAIL** | NW-021 and NW-021V2 numeric acceptance remain failed. No experimental candidate is promoted. |
| Production readiness | **NOT READY** | Full NW-022 acceptance and NW-023 release requirements remain open; public benchmark transfer, policy efficacy, screenshot and other acceptance gaps remain. |

The owner-approved provisional operational forecast default remains `last_observation_naive` / `baseline-v1`; retain the existing production-policy configuration. The prototype must not be described as proven to reduce food waste. Synthetic projections, synthetic recorded events, public retail-sales results and any future observed restaurant outcomes must remain visibly distinct.

## Demo scope
Use a reproducible, explicitly labeled synthetic single-location food-service scenario. Actual public sales benchmark evidence is separate and cannot establish Indonesian ingredient demand accuracy. Confirm original competition brief, deadline, allowed tools, data licenses, required submissions and demo duration before finalizing. The following sequence is a proposed demo, not an executed test.

| Step | Demonstration | Required evidence |
|---|---|---|
| 1 | Open overview and import demand history | Valid import, provenance and units |
| 2 | Inspect ingredient batches and supplier terms | Ledger balance and expiry dates |
| 3 | Forecast with the seven-day horizon (accepted range: 1–30 days) using the current provisional `last_observation_naive` / `baseline-v1` operational default | Stored model/version, cutoff and actual tool result; unsupported model horizon is rejected with 422 HORIZON_UNSUPPORTED |
| 4 | Inspect projected expiry waste | Batch-level FEFO calculation and shortage distinction |
| 5 | Request next procurement plan through agent | Real tool results, constraints, cost and explanation |
| 6 | Approve pending proposal as operator | Atomic decision, audit trail; no external order |
| 7 | Record a waste event | Ledger and waste metric change exactly once |
| 8 | Show paired policy evaluation | Actual executed experiment results and limitations |

Use separate resettable scenario data for each rehearsal. Include at least one negative path: change inventory after proposal creation and show stale approval rejection. If agent provider fails, show explicit unavailable status and deterministic planning workflow, not fabricated text. If forecasting benchmark is blocked by license or access, disclose this and do not mark benchmark passed.

## NW-022P pre-acceptance demonstration plan
Use a separately provisioned, explicitly identified disposable PostgreSQL database and keep it distinct from the development database. Provision a review operator and an optional viewer with the administrative CLI. Create a synthetic source, the five canonical ingredients, location-scoped suppliers and active terms, then import only the manifest-verified seed-42 `historical_demand.csv` and create the corresponding opening batches. Keep all evaluation-partition observations out of forecast inputs. Run the dashboard, snapshot and provisional forecast, saved FEFO risk report, and a budget/priority/order-bounded procurement plan. Create a pending proposal and demonstrate operator approval or rejection as an internal decision only. Do not transmit supplier orders or execute payments. Any waste event created for the rehearsal is an explicitly synthetic test record; distinguish it from field-observed waste and from projected waste. Show FreshRetailNet normalized retail-sales benchmark results separately; they are not restaurant ingredient-demand accuracy. NIRWASTE has not established real-world waste reduction, operational forecasting applicability, or production readiness through this demo. NW-022P is pre-acceptance evidence and does not close NW-022 or the release gate.

`apps/api/src/api/demo_data.py` provides the guarded preparation command. It requires an existing operator account and location on an isolated PostgreSQL database. First provision the account through `api.provision` (password entry is interactive), log in and obtain that membership's public location UUID from `GET /session`, then run `uv run --locked python -m api.demo_data --location-id <public-location-uuid> --email <operator-email>`. The shell must set `TEST_DATABASE_URL` to the already-created isolated database and `NW016R_DEVELOPMENT_DATABASE_URL` to the development URL; the command compares live database identities and refuses the development database before loading the application engine. It verifies every seed-42 reference bundle file and the aggregate manifest hash, then uses the existing seed-42 synthetic generator to create a reproducible 120-day history ending the day before the current Asia/Jakarta operational date. The generated scenario receives a date-scoped synthetic generator ID; the original NW-006 bundle remains unchanged. It reuses the source, item, supplier, supplier-term, demand-import, batch and confirmed-inbound APIs, imports only historical records, and never reads evaluation observations into forecast inputs. Its output identifies the generated run, reference-bundle hash, and generated-history hash. It creates five synthetic item/supplier series, current-date batches with one short-expiry vegetables batch, and one confirmed milk inbound. Matching reruns on the same Jakarta date are idempotent. If a location contains data from a different demo date, the command refuses and asks for a fresh isolated location rather than accumulating overlapping histories. It does not provision accounts, store passwords, call Gemini, create agent runs, or make human decisions.

The preparation command is not a reset or release utility. Rehearsal reset, backups, rollback, and release configuration remain subject to NW-023 and are not authorized by NW-022P.

## Final synthetic demonstration checklist

Before each rehearsal:

- [ ] Use a fresh, explicitly named disposable PostgreSQL database and verify its live identity differs from development and production. Never reset or delete a shared database or volume.
- [ ] Confirm the operational date and location; use a fresh isolated location for a new date. Provision operator/viewer accounts through the administrative CLI without putting passwords in command arguments, shell history, logs or Git.
- [ ] Run the guarded demo preparation command. Verify the seed-42 manifest and checksums, 120-day synthetic history, item/supplier identity, batches and inbound. State that latent demand is simulated; keep evaluation observations out of operational inputs.
- [ ] Sign in as operator and review dashboard dates, units, provenance and unavailable values. Confirm that missing data is not displayed as zero.
- [ ] Review historical demand, physical and usable stock, batch expiry and supplier terms. Explain that recorded waste and projected expiry risk are different quantities.
- [ ] Create/retrieve the seven-day provisional forecast and persisted FEFO risk report. Show cutoff, model/version and limitations. Label all scenario outputs synthetic.
- [ ] Create a procurement plan with a non-negative explicit budget, complete item priority and per-item order bounds. Explain infeasible or partial lines, supplier constraints and estimated costs; do not call prices quotes or commitments.
- [ ] Create a pending proposal, review linked evidence and make an explicit operator decision. Show that approval or rejection does not create an order, payment, inbound receipt, movement or waste event.
- [ ] If showing viewer access, use a separate viewer account and confirm read-only controls. Show only the viewer's authorized location.
- [ ] Present FreshRetailNet metrics separately as normalized retail-sales forecasting results. Preserve the procurement policy **FAIL** and disclose that no real-world waste reduction is established.
- [ ] Show provider failure/unavailability honestly. Prior NW-020 Gemini evidence is historical; do not call the controlled synthetic rehearsal a new live provider execution.
- [ ] Check the screenshot checklist below. If screenshots are captured manually, record the actual saved paths and hashes; never invent them.

### Manual screenshot checklist

The available browser tooling did not expose local screenshot export. **Screenshot documentation is INCOMPLETE.** If an owner captures images manually, save them outside production assets in an approved artifact directory and record the exact paths plus SHA-256 values. Suggested views: desktop 1280×720 and mobile 390×844 for overview, inventory, demand, forecast/risk, procurement, pending proposal and decision dialog; include one focused keyboard state. No screenshot file or path is currently asserted.

## Installation guide

The root `README.md` is the concise local installation guide. In short: install the verified Node/Bun and Python/uv runtimes; create private root `.env` with `POSTGRES_PASSWORD`; copy `apps/api/.env.example` to `apps/api/.env` and configure the matching local PostgreSQL URL; start the local PostgreSQL service with `docker compose up -d --wait postgres`; run `uv sync --locked` and `uv run --locked alembic upgrade head` from `apps/api`; provision an operator interactively; then start FastAPI and Next.js on loopback using the README commands. The local quality gate requires a separate existing isolated PostgreSQL database supplied as `TEST_DATABASE_URL`. Never point the demo preparation or quality gate at development or production. Keep secrets out of browser configuration and Git.

The validated quality gate for the frozen prototype passed with 179 backend tests, 3 frontend smoke tests and Pyright at 0 diagnostics. This is implementation verification evidence, not satisfaction of all product, policy, screenshot, competition or production acceptance requirements.

### NW-022P guarded rehearsal evidence (2026-12-24)

The command was exercised against isolated PostgreSQL `nirwaste_nw022p_demo_verify_20261225_a1`, distinct from development database `nirwaste`; the database identity was checked before the CLI bound the application engine to the test target. It verified the unchanged NW-006 seed-42 reference bundle (`41a1b3a7132a570bcf978d729c85afd2394124ae09a75aaa63a1458db58e8987`) and prepared 600 synthetic `simulated_demand` rows for five items from 2026-08-26 through 2026-12-23. The generated history hash was `d86e1f2a772a7869ef7a92df6caba8dd941e424aa48cdea3541210a51d65ffe4`; evaluation-partition rows were not imported. The location contains one source, five items, six suppliers (including one added in the UI), five supplier terms, five opening batches, one confirmed inbound, and no recorded waste.

In the browser, an operator loaded the saved snapshot, generated and retrieved a seven-day `last_observation_naive` / `baseline-v1` forecast, and persisted a `daily-fefo-v1` risk report. The report marked the synthetic Vegetables batch at risk and projected 49.202 kg expiring; the interface labels this as projected risk, not recorded waste. A procurement plan used explicit Rp500,000 budget, priorities 1–5, and per-item quantity limits; its displayed estimate was Rp500,000. One pending proposal linked to that forecast, risk report, snapshot, and plan. The operator opened and cancelled the rejection dialog, then explicitly rejected the proposal. The review UI showed the terminal rejected state and stated that no order or stock change was made. Read-only database verification found one persisted proposal decision, one plan, one forecast, one risk report, five opening inventory movements, one inbound, and zero waste records for this location. No agent request or Gemini call was made; prior NW-020 live-provider evidence remains the only live Gemini evidence used here.

The UI review covered all seven implemented routes (`/`, `/inventory`, `/demand`, `/forecast`, `/procurement`, `/agent`, `/waste`) at CSS viewports 1280×720 and 390×844. At mobile width the document did not overflow the viewport; long tables use horizontally scrollable containers. Empty demand and waste states stated that absent records are not zero; the forecast page displayed the saved forecast and provisional model identity. Loading states appeared during API reads. Keyboard checks reached the skip link, visible green focus outline, mobile navigation, and inventory route using Tab/Enter. Supplier creation, rename, and deactivation were exercised in the synthetic location; its supplier term remained visible as inactive, and the inactive supplier was absent from the supplier selector. Existing PostgreSQL tests remain the evidence for viewer write restrictions; a separate viewer browser session was not performed.

Browser screenshots were inspected inline. The available browser capture API returned image bytes to the conversation but exposed no local file-export operation, so this rehearsal produced no screenshot files or screenshot paths. The route review did not exercise every route's unavailable/error state, nor a full keyboard-only proposal decision; those remain open for NW-022. This rehearsal demonstrates persisted synthetic workflows only. It does not validate a new agent run, prove real restaurant forecasting accuracy, establish waste reduction, or satisfy production-release acceptance.

### NW-022P quality-gate evidence (2026-12-25)

`BUN_BIN=/home/fahri/.local/bin/bun UV_BIN=/home/fahri/.local/bin/uv scripts/verify.sh` passed (exit 0) using fresh isolated PostgreSQL `nirwaste_nw016r_nw022p_quality_20261225_a1`: Alembic migrated from empty to `1eac8a05914a`; 177 backend tests passed; Ruff, formatting, locked dependency checks, backend build, frontend lint/format/typecheck/build passed; Pyright reported 0 diagnostics; and 3 frontend smoke tests passed. The first attempt against the demo database reached the dedicated Alembic safety test, whose database-name assertion failed before that test created its sentinel tables; earlier account-scoped fixtures used and cleaned their isolated test records. Rerunning with the required NW-016R database prefix passed. Read-only verification confirmed development database `nirwaste`, Alembic revision `1eac8a05914a`, and `nw002_probe=16016`; `git diff --check` passed. Remaining browser/accessibility gaps above keep NW-022P at partial readiness.

### NW-022P viewer browser follow-up (2026-12-25)

A separate viewer membership was provisioned for the existing synthetic demo location in guarded isolated PostgreSQL. Browser checks covered the overview, inventory/master data, demand, forecast/risk, procurement, waste and agent routes. All showed read-only status. Inventory movement/batch creation, demand import, supplier edits, forecast generation and procurement-plan creation were disabled or read-only; proposal approve/reject controls were absent; the agent route explicitly denied viewer execution. The dashboard displayed stale derived evidence as unavailable. An invalid date range produced the route's inline validation alert; restoring the original range cleared it. No viewer business mutation was performed. Existing server-side viewer write-denial tests remain the evidence for direct API requests.

The supported browser screenshot API returned an inline image but provided no local export path. Screenshot file paths and manifest are **NOT VERIFIED**. Keyboard-only proposal decision interaction and focus restoration are **NOT VERIFIED** because this browser session was correctly viewer-only and the existing proposal was terminal. No operator account or extra proposal workflow was introduced for this check.

### NW-022P operator keyboard and route-state follow-up (2026-12-25)

After the operator signed in to the guarded demo location, a new synthetic procurement plan (`96318caf-656a-49d0-96fa-f5b9cbb472ca`) was created from the existing saved snapshot, forecast, risk report, Rp500,000 budget, complete priority order, and bounded item quantities. The UI created a fresh pending proposal `7f1ff8d6-8de5-4bea-81f3-53adfd520df6` (version 1). The operator navigated to its rejection action using Tab and Enter only. The dialog initially focused the optional note field; Tab moved focus to Cancel and then Confirm rejection. Shift+Tab returned to Cancel. Enter cancelled the first attempt, closed the dialog, and restored focus to the same proposal's rejection trigger. The operator reopened the dialog and used Tab/Enter to explicitly confirm rejection. The UI showed the saved rejection and stated that no order or stock change was made.

Read-only PostgreSQL verification against `nirwaste_nw022p_demo_verify_20261225_a1` confirmed the new proposal is `rejected`, version 2, with exactly one `reject` decision from proposal version 1 to resulting version 2. Location totals were 3 plans, 3 proposals, 3 decisions, 5 inventory movements, 1 inbound, and 0 waste records. These totals confirm no inventory, inbound, or waste mutation from this decision. The same UI review reproduced honest route states: missing prior-day demand made forecast unavailable with an explicit `history must include the day before cutoff` error; the dependent risk view was unavailable until valid synthetic history was supplied. After importing five seed-42-generated `simulated_demand` rows for 2026-12-24 with unique derived source-record IDs, forecast and risk evidence loaded. Dashboard stale evidence remained labeled unavailable, and procurement remained partially available because the Milk supplier term was inactive/unavailable. No public data or evaluation-partition observations were added.

Screenshot export remains an environment limitation: the supported browser capture surface displays images inline but has no local file export. No screenshot files or manifest exist. For a manual capture pass, save desktop 1280×720 and mobile 390×844 images under an approved artifact directory for: overview, inventory, demand, forecast/risk, procurement plan, pending proposal, and the decision dialog. Verify paths and a manifest after manual capture. Screenshot evidence completeness remains **NOT VERIFIED**. The operator interaction and observed route states above close only those specific NW-022P browser gaps; untested route-specific error states and the lack of export remain open. This is demonstration evidence, not NW-022 acceptance or production release readiness.

## Evaluation gate
EVALUATION.md is authoritative for splits, baselines, metrics, paired seeds and mass balance. Proposed fulfillment tolerance, owner-approved: no more than one percentage point degradation against baseline. Freeze this threshold before final test/replay and require zero critical invariant violations in acceptance tests. Record all runs, including negative outcomes. Report actual public benchmark results separately from synthetic policy results. Do not claim causal real-world reductions or cost savings from simulated comparisons.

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

## Reusable local demo

Follow [Demo data](../../README.md#demo-data) for the guarded setup, public local-demo credentials, and commands. Both roles share **NIRWASTE Demo Kitchen** in the local `nirwaste_demo` database. Account labels identify the two roles in the login disclosure. The account model stores the email and location memberships. The provisioning option verifies the existing password, role, and sole membership before reuse. Conflicts stop setup and require review.

Use the operator account to open the dashboard, check physical and usable stock, and inspect synthetic demand. Generate a seven-day forecast and risk report, then create a recommendation with a Rp500,000 budget, explicit item priority, and a 30 kg limit per ingredient. Create a pending proposal and review the evidence. Make a human decision only when demonstrating that step. Verify that the viewer can read the same evidence without decision or assistant execution controls. The seed does not add recorded waste. Its expiry-prone stock is input to a projection.

### Retire demo access

Stop the loopback demo services and remove the three demo-only variables from the private frontend configuration. Keep the database and its history offline. To invalidate the accounts before retaining or reusing this database, disable only the two demo users at this location. From the repository root on the local Compose instance:

```sh
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U nirwaste -d nirwaste_demo <<'SQL'
UPDATE users AS u
SET disabled = TRUE
FROM memberships AS m
JOIN locations AS l ON l.id = m.location_id
WHERE current_database() = 'nirwaste_demo'
  AND u.id = m.user_id
  AND l.name = 'NIRWASTE Demo Kitchen'
  AND ((u.email = 'demo@nirwaste.com' AND m.role = 'operator')
    OR (u.email = 'viewer@nirwaste.com' AND m.role = 'viewer'));
SQL
```

The API rejects disabled users on sign-in and subsequent authenticated requests. A retired account is a provisioning conflict and is never silently re-enabled.

### Verified local rehearsal

On the 2026-12-28 Jakarta operational date, the isolated `nirwaste_demo` database at Alembic `1eac8a05914a` contained two Argon2id-backed accounts, one location, 600 synthetic demand rows, five items, five suppliers, five terms, five batches, and one confirmed inbound. A second setup pass preserved those counts. Conflicting account roles and the development database identity were rejected.

Both browser logins succeeded. The operator generated saved forecast and FEFO risk evidence, a Rp480,000 plan within a Rp500,000 budget, and a pending proposal. Opening and cancelling the decision dialog left zero decisions. The viewer could read the same proposal and received HTTP 403 for snapshot creation, a proposal decision, and assistant execution. A production build served the login without the demo disclosure even with all three demo variables set.
