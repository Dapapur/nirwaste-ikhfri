# NIRWASTE — Product Requirements Document

Version: 0.1.0 | Status: Draft | Date: 2026-12-11

## 1. Product vision
NIRWASTE is a decision-support agent for preventing avoidable food waste through demand forecasting, batch-level inventory analysis, and procurement recommendations. Initial proposed users are small food-service operators. The system supports human decisions rather than autonomously placing orders.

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
| ID | Requirement | Acceptance criteria |
|---|---|---|
| FR-01 | Import demand history | Valid records are accepted; invalid rows and duplicate imports are identified; missing values are not silently converted to zero. |
| FR-02 | Manage inventory batches | Record item, quantity, unit, receipt date, expiry and movements; reject negative stock and incompatible units. |
| FR-03 | Forecast demand | Return item, horizon, predicted quantity, model version and data cutoff; insufficient history produces explicit unavailable status or labeled fallback. |
| FR-04 | Detect waste risk | Project usable stock depletion using expiry-aware allocation; distinguish estimated at-risk quantity from measured waste; missing expiry produces unknown risk. |
| FR-05 | Recommend procurement | Return quantity, expected arrival, cost when available, constraints and rationale; do not recommend infeasible orders; surface stockout risk and missing inputs. |
| FR-06 | Agent analysis | Agent invokes read-only analysis tools and creates structured proposals; numerical claims reference tool outputs; unsupported requests are declined or marked uncertain. |
| FR-07 | Human approval | Authorized operator can approve or reject a proposal; decision records actor, time and proposal version; stale proposals require revalidation; no supplier transaction is triggered. |
| FR-08 | Dashboard | Show inventory, demand, risks, proposals and measured waste with units, time window and data provenance. |
| FR-09 | Record waste | Record actual discarded quantities, reason, date and batch when available; prevent double counting with inventory movements. |

## 6. Business invariants
- Stock quantities and proposed purchases cannot be negative. Units must be compatible or have explicit conversions.
- Expired or unsafe stock is excluded from usable stock. A predicted expiry risk is not a food-safety certification; storage conditions and local procedures remain authoritative.
- Apply first-expired-first-out to eligible batches in projections. Never suggest consumption past expiry.
- Procurement considers forecast demand, usable inventory at relevant dates, confirmed inbound stock, supplier lead time and known pack sizes, minimum orders and budget. Missing constraints are disclosed; infeasibility is reported, not hidden.
- LLM does not invent quantities, costs, forecasts or impact metrics. Domain calculations belong to testable non-LLM tools.
- Approval records intent only. No automated payments or supplier orders in MVP.
- Historical, synthetic and simulated data remain distinguishable. No synthetic result may be represented as measured real-world impact.

## 7. Data requirements
Required: item identifier, unit, time-indexed demand or explicitly labeled consumption proxy, inventory batch quantities, expiry, stock movements and supplier lead time. Cost and budget are required for cost-constrained recommendations. Pack sizes and minimum order constraints are applied when applicable. Sales-to-ingredient conversion requires recipe/BOM data; sales are not automatically ingredient demand. Actual waste records are required to measure observed waste. Dataset suitability and licensing remain P02 work.

## 8. Evaluation
Forecast: chronological holdout, no future leakage, compare with naive and seasonal-naive baselines as appropriate; report MAE and aggregate WAPE where denominator is positive. Procurement: compare baseline policy and proposed policy on identical held-out or simulated demand, initial inventory, expiry, lead time and constraints; report waste mass, unmet demand, purchase cost and service level together. Agent: test numerical grounding, missing-data handling, constraint compliance, and unauthorized-action rejection. Report actual observations separately from counterfactual estimates. Quantitative thresholds must be finalized after data validation; no invented accuracy or savings targets.

## 9. Non-functional requirements
Validate input at server boundaries; restrict data and approval actions to authorized users; protect secrets and sensitive records; log analysis version and approval events; bound agent tool calls and timeouts; handle unavailable model/tool services explicitly. Core inventory and numeric recommendation logic must be independently testable. UI must support readable units, clear error states and accessible controls. Performance targets depend on validated workload and deployment environment.

## 10. Out of scope
Supplier marketplace, autonomous purchasing/payment, IoT hardware, computer vision, consumer marketplace, multi-location optimization, and carbon accounting without defensible conversion factors. External data such as weather is optional research, not an MVP dependency.

## 11. Definition of done
- Demonstrate import-to-approval workflow with reproducible, labeled data.
- Verify stock, expiry, unit, missing-data, infeasible-order and stale-approval edge cases.
- Document forecast and procurement evaluation against defined baselines, including failure cases.
- Verify access controls and no external ordering side effects.
- Provide reproducible setup and test commands when implementation exists.

## 12. Open decisions / P02 gates
- Confirm competition rules, judging rubric, deadline and original product brief.
- Confirm primary persona and whether a single food-service location is the right scope.
- Identify licensed demand, inventory, waste and supplier datasets; decide whether synthetic scenarios are necessary.
- Validate demand granularity, horizon, local applicability and success thresholds.
- Select architecture and model only after requirements and data evidence are available.

No implementation, experiments or repository verification have been performed in P01. All proposed scope decisions are provisional pending review.
