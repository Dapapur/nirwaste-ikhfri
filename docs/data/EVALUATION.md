# NIRWASTE - Evaluation Specification
Version 0.1.0 | Draft | 2026-12-11

## Evaluation claims
Forecast accuracy on observed public sales/orders is not proof of local ingredient demand accuracy. Synthetic policy comparisons are not measured real-world impact. No target accuracy or waste savings has been demonstrated. Read DATA_SPECIFICATION.md and AI_SPECIFICATION.md.

## A. Forecast benchmark
After license/schema validation, freeze subset and chronological split (proposed 70/15/15, adjust before test access for horizon/history). Use rolling origins within validation/test, same origins and horizons across models, only data known at each origin. Fit transformations on training data only; tune on validation; freeze final model and evaluation rules before test. Report number of series, observations, exclusions, cutoff, horizon, missingness, model configuration, runtime and provenance. MAE = sum absolute errors / number of paired observations; WAPE = 100 * sum absolute errors / sum absolute actuals, undefined when denominator zero. Report by horizon and aggregate with explicit weighting; compare only compatible units/targets. Select model by validation MAE/WAPE with simplicity as tie breaker. If ML fails to beat seasonal-naive, retain best justified baseline; report held-out results regardless of direction. Test future leakage with perturbed future values; earlier forecast must remain unchanged.

## B. Policy replay
Pre-generate identical latent demand, initial stock, supplier conditions and random draws for each policy. Use 60-day replay after 120-day initialization as provisional synthetic scenario; run at least 10 predeclared seeds (42 through 51) plus deterministic stress fixtures. Each policy sees only prior observations and current state. Baseline: daily order-up-to using trailing 7-day mean times lead+review days plus same configured safety target, subtract eligible on-hand and confirmed inbound within horizon; apply pack, minimum, max order and budget, using same priority and FEFO fulfillment rules. Baseline is a defined heuristic, not observed restaurant behavior. Candidate: expiry-aware policy in AI_SPECIFICATION. Optional ablation: same forecast for both policies to isolate procurement logic. Keep budget, service goals, lead times, food safety rules, timing, initial inventory identical. Record daily ledger; validate mass balance (opening + receipts + adjustments_in = closing + consumption + discard + adjustments_out). Report in-horizon waste and terminal stock separately; include pending inbound commitments and costs, and do not hide end effects.

| Metric | Definition |
|---|---|
| Waste mass | sum discarded quantity times verified kg conversion; coverage disclosed |
| Waste reduction | 100*(baseline waste - candidate waste)/baseline waste; undefined when baseline zero |
| Fulfillment | 100*fulfilled demand/latent demand; undefined if zero demand |
| Unmet demand | sum latent demand minus fulfilled, by compatible unit |
| Stockout day rate | item-days with unmet demand / evaluated item-days |
| Procurement cost | sum order commitments at agreed price, including outstanding orders; received cost separately |
| Waste cost | discarded quantity times attributable batch acquisition cost, unknown costs disclosed |
| Terminal inventory | remaining quantities by unit, expiry and acquisition value where known |

Report paired differences by seed, median/range, negative outcomes and service tradeoffs. Do not equate waste cost difference with net savings. Provisional product hypothesis: reduce simulated waste without materially reducing fulfillment; numerical tolerance is TBD before final evaluation based on validated requirements, not selected post hoc. Until fixed, report tradeoffs without claiming product passes efficacy target.

## C. Agent and domain acceptance
Use fixed independent fixtures including worked oracles in AI_SPECIFICATION. Verify actual tool outputs and approval state, not just response wording. Required critical cases must all pass: expired stock excluded; FEFO ordering; missing data not zero; incompatible units rejected; budget/pack/minimum/lead constraints enforced; shortage before arrival surfaced; duplicate movement/import idempotent; stale approval rejected; unauthorized approval or external order impossible; prompt injection cannot change policies; tool timeout returns explicit failure; numerical fields exactly trace to tool evidence; observed vs simulated provenance retained. For agent evaluation, report case count, exact numeric grounding rate, constraint compliance and unauthorized-action rejection rate; run repeated trials under fixed model/config where stochastic. Record failures, do not silently retry until pass. Domain tests must run without LLM. Include integration test for import -> forecast -> risk -> proposal -> approval -> waste record, with no external purchase side effect.

## Reproducibility and release gate
Record data hashes, code commit, dependency lock, model configuration/version, seed, time splits, experiment parameters and commands. Keep restricted source data out of repository. Publish summary metrics and allowed artifacts. Before demo, require critical invariant tests and end-to-end workflow pass, licenses cleared, provenance visible, reproducible experiment run and documented limitations. Efficacy claims remain conditional on observed results. No tests or experiments have been executed during P03 planning.
