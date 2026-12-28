# NIRWASTE — Product Requirements Document

Version: 0.1.0 | Status: Draft | Date: 2026-12-11

## 1. Product vision
NIRWASTE is a decision-support agent for preventing avoidable food waste through demand forecasting, batch-level inventory analysis, and procurement recommendations. Primary customer: small food-service businesses. The system supports human decisions rather than autonomously placing orders.

## 2. Problem hypothesis
Food-service operators may overpurchase perishable ingredients because demand is uncertain and stock expiry is not accounted for in procurement decisions. This hypothesis, its local relevance, and the availability of suitable data must be validated in P02. No quantified impact is asserted.

## 3. Users and jobs
Primary: owner or procurement manager, deciding what to buy, when, and how much. Secondary: inventory operator, recording stock movements, batches, expiry and waste. MVP assumes one operating location and an authorized operator; multi-location workflows are deferred.

## 4. MVP workflow
1. Import historical demand and record current inventory batches, supplier constraints and costs.
2. Validate data and identify missing inputs.
3. Generate demand forecasts for the procurement horizon with uncertainty or explicit limitations.
4. Identify stock projected to remain unused before its recorded expiry.
5. Calculate feasible procurement quantities and explain tradeoffs.
6. Agent retrieves evidence, runs authorized analysis tools and proposes actions.
7. Operator approves or rejects proposals; system records decisions. Approval does not transmit a purchase order.
8. Record actual demand and waste for subsequent evaluation.

## 5. Functional requirements
NW-000R additions to FR-03, FR-05 and FR-09 below are owner-approved; see section 12.

| ID | Requirement | Acceptance criteria |
|---|---|---|
| FR-01 | Import demand history | Valid records are accepted; invalid rows and duplicate imports are identified; missing values are not silently converted to zero. |
| FR-02 | Manage inventory batches | Record item, quantity, unit, receipt date, expiry and movements; reject negative stock and incompatible units. |
| FR-03 | Forecast demand | Default to 7 days and accept 1–30 day horizons; reject out-of-range requests and model-unsupported horizons with 422 and no forecast points. Return item, horizon, predicted quantity, model version and data cutoff; insufficient history produces explicit unavailable status or labeled fallback. |
| FR-04 | Detect waste risk | Project usable stock depletion using expiry-aware allocation; distinguish estimated at-risk quantity from measured waste; missing expiry produces unknown risk. |
| FR-05 | Recommend procurement | Require an explicit non-negative budget and complete operator item priority; return quantity, expected arrival, cost when available, constraints and rationale; do not recommend infeasible orders; surface stockout risk and missing inputs. |
| FR-06 | Agent analysis | Agent invokes read-only analysis tools and creates structured proposals; numerical claims reference tool outputs; unsupported requests are declined or marked uncertain. |
| FR-07 | Human approval | Authorized operator can approve or reject a proposal; decision records actor, time and proposal version; stale proposals require revalidation; no supplier transaction is triggered. |
| FR-08 | Dashboard | Show inventory, demand, risks, proposals and measured waste with units, time window and data provenance. |
| FR-09 | Record waste | Record actual discarded quantities, reason, date and required batch; link each record to its discard movement and prevent double counting. |

## 6. Business invariants
- Stock quantities and proposed purchases cannot be negative. Units must be compatible or have explicit conversions.
- Expired or unsafe stock is excluded from usable stock. A predicted expiry risk is not a food-safety certification; storage conditions and local procedures remain authoritative.
- Apply first-expired-first-out to eligible batches in projections. Never suggest consumption past expiry.
- Every operational waste record identifies a batch and is committed atomically with exactly one discard movement.
- Procurement considers forecast demand, usable inventory at relevant dates, confirmed inbound stock, supplier lead time and known pack sizes, minimum orders and budget. Missing constraints are disclosed; infeasibility is reported, not hidden.
- LLM does not invent quantities, costs, forecasts or impact metrics. Domain calculations belong to testable non-LLM tools.
- Approval records intent only. No automated payments or supplier orders in MVP.
- Historical, synthetic and simulated data remain distinguishable. No synthetic result may be represented as measured real-world impact.

## 7. Data requirements
Required: item identifier, unit, time-indexed demand or explicitly labeled consumption proxy, inventory batch quantities, expiry, stock movements and supplier lead time. An explicit non-negative budget is required for every procurement plan. Pack sizes and minimum order constraints are applied when applicable. Sales-to-ingredient conversion requires recipe/BOM data; sales are not automatically ingredient demand. Actual batch-linked waste records are required to measure observed waste. Public datasets may be used only as forecasting benchmarks or research references; operational simulation uses reproducible synthetic data. Dataset suitability, access, licensing and competition permission remain open.

## 8. Evaluation
Forecast: chronological holdout, no future leakage, compare with naive and seasonal-naive baselines as appropriate; report MAE and aggregate WAPE where denominator is positive. Procurement: compare baseline policy and proposed policy on identical held-out or simulated demand, initial inventory, expiry, lead time and constraints; report waste mass, unmet demand, purchase cost and service level together. Proposed acceptance threshold, owner-approved: candidate demand fulfillment must be no more than one percentage point below baseline, with the threshold frozen before final experiments. Agent: test numerical grounding, missing-data handling, constraint compliance, and unauthorized-action rejection. Require zero critical invariant violations in acceptance tests. Report actual observations separately from counterfactual estimates. No invented accuracy or savings targets.

## 9. Non-functional requirements
Validate input at server boundaries; restrict data and approval actions to authorized users; protect secrets and sensitive records; log analysis version and approval events; bound agent tool calls and timeouts; handle unavailable model/tool services explicitly. Proposed authentication contract, owner-approved: server-side sessions in secure HttpOnly cookies, revocation, CSRF protection, server-side location authorization, operator and viewer roles, and administrative CLI account provisioning; public registration is out of scope. Core inventory and numeric recommendation logic must be independently testable. UI must support readable units, clear error states and accessible controls. Performance targets depend on validated workload and deployment environment.

## 10. Out of scope
Supplier marketplace, autonomous purchasing/payment, IoT hardware, computer vision, consumer marketplace, multi-location optimization, and carbon accounting without defensible conversion factors. External data such as weather is optional research, not an MVP dependency.

## 11. Definition of done
- Demonstrate import-to-approval workflow with reproducible, labeled data.
- Verify stock, expiry, unit, missing-data, infeasible-order and stale-approval edge cases.
- Document forecast and procurement evaluation against defined baselines, including failure cases.
- Verify access controls and no external ordering side effects.
- Provide reproducible setup and test commands when implementation exists.

## 12. External and research gates
- Confirm competition rules, judging rubric, deadline and original product brief.
- Validate the approved small food-service customer and single-location scope through research.
- Confirm access and license terms for benchmark and research datasets; public data does not establish local ingredient demand.
- Validate demand granularity and local applicability. Operational simulation uses reproducible synthetic data.
- Freeze the approved one percentage point fulfillment tolerance before final experiments.
- Select forecasting model only after requirements and data evidence are available.

### Owner-approved MVP decisions
- Approved stack: modular monolith monorepo with Next.js, TypeScript, Tailwind CSS, shadcn/ui, FastAPI, Python, PostgreSQL, SQLAlchemy, Alembic, Bun and uv (compatibility verified at bootstrap), Scikit-learn and LightGBM forecasting candidates, direct LLM tool calling, Pytest, Playwright, Docker Compose and GitHub Actions.
- Use revocable server-side sessions with secure HttpOnly cookies, CSRF protection, Argon2id through a maintained library, a 30-minute idle timeout and 12-hour absolute lifetime; invalidate on logout and account revocation and enforce role/location access server-side. Support operator and viewer roles. Provision accounts through an administrative CLI; public registration is out of scope.
- Every operational waste record requires a batch identifier.
- At most one supplier is active per ingredient per location.
- Every procurement plan requires an explicit non-negative budget and a complete, deterministic item priority supplied by the operator.
- Forecast horizon defaults to seven days and accepts requests from 1 through 30 days. Out-of-range requests return 422; a selected model that cannot support an in-range horizon returns 422 HORIZON_UNSUPPORTED and produces no forecast points.
- Public datasets are limited to forecasting benchmarks or research references. Controlled operational simulation uses reproducible synthetic data.
- Candidate fulfillment may be at most one percentage point below baseline. Freeze this threshold before final experiments, and require zero critical invariant violations in acceptance tests.

The owner approved these MVP decisions on 2026-12-11. Competition compliance and dataset licensing remain external gates; they do not block repository bootstrap. Do not acquire datasets until permissions are verified.

At the NW-000R approval gate, the owner approved the listed MVP scope and contracts. Implementation and experiments are not yet verified.
