# NIRWASTE - Evaluation Specification
Version 0.1.0 | Draft | 2026-12-11

## Evaluation claims
Forecast accuracy on observed public sales/orders is not proof of local ingredient demand accuracy. Synthetic policy comparisons are not measured real-world impact. No target accuracy or waste savings has been demonstrated. Read DATA_SPECIFICATION.md and AI_SPECIFICATION.md.

## A. Synthetic forecast validation
Use only the reproducible synthetic scenario from DATA_SPECIFICATION for development checks of chronological boundaries, reproducibility, forecast mechanics and future leakage. Report these results separately from public benchmark metrics. Synthetic performance does not satisfy public benchmark requirements, establish transfer to retail or food service, or select the final applicable forecasting model. Any forecasting model used on this path is provisional.

Operational dashboard metrics summarize persisted records under the NW-017 date and provenance rules. They are not policy-evaluation metrics: estimated procurement, projected expiry, recorded waste and observed outcomes remain separate; no saving, waste-reduction or efficacy claim follows from dashboard totals. Synthetic provenance remains explicit and does not satisfy public benchmark or final model-selection gates.

### NW-011S measured seed-42 baseline validation (2026-12-12)

Dataset identity: `synthetic-scenario-v1.0.0-seed-42`, provenance `synthetic`, target `simulated_demand`, generator version `1.0.0`, seed `42`, aggregate dataset SHA-256 `41a1b3a7132a570bcf978d729c85afd2394124ae09a75aaa63a1458db58e8987`. The manifest verified all five source files before evaluation:

The seed-42 evaluation partition was used for these descriptive rolling-origin diagnostics. It is not a previously unseen holdout for NIRWASTE and must not be described as untouched or unseen. No tuning or model selection was performed from these results; the NW-012 operational baseline remains explicitly provisional.

| File | SHA-256 |
|---|---|
| `evaluation_demand.csv` | `9bde2dd4a2dbb59fd9bdb1806f923e2b02b74c98b9ddf7ae3f43d786937afd82` |
| `historical_demand.csv` | `353fba40a678f1f36c55466264514ec10976207c136f77cdd4e91f9a8883288e` |
| `ingredients.csv` | `0b4d9f4243f89a62f7f2608615102c1cb1308a5619082a906f3afd2045eeb14a` |
| `initial_batches.csv` | `522b311b19edd040ada93e26c6b5c8a4adb4b5d2fe5cb7983f4ffa2a693fa2fb` |
| `supplier_terms.csv` | `be211739bcb3e12803d545c1ac88cdf66cb10dfb50eb61f1b4ec59bef7f94aac` |

The split was 600 historical rows over **2026-01-01–2026-04-30** and 300 evaluation rows over **2026-05-01–2026-06-29**, five kg series. Forecast date is the rolling cutoff: observations strictly before that date are available. The last-observation baseline requires the prior day; daily seasonal and trailing-mean baselines require seven complete consecutive days. A missing value or date gap in the method's required window is unavailable, never zero. Seasonal naive repeats the final seven-day pattern; the trailing seven-day mean recursively appends its own predictions for later steps. There were 60 daily origins per series; each origin forecast up to seven days, truncated at the 60-day evaluation boundary. Earlier evaluation observations were used as history only at later origins, after those dates had passed. Each method produced 1,995 paired predictions (399 per series); 5,985 predictions were evaluated across three fixed baselines. No transformations were fit, no hyperparameters tuned, and no model selected. Forecasting implementation version: `baseline-v1`; accepted horizon range 1–30 days, default 7. The reported evaluation used seven-day maximum horizons.

MAE is in kg. WAPE is pooled as 100 × sum absolute errors / sum actual demand; all item series share kg, and the pooled result weights each paired observation equally. The CSV contains per-series and pooled MAE/WAPE by forecast step 1–7 and across all steps; metrics are serialized to six decimal places. Its SHA-256 is `db2a788440fd8ec07701990b9a802c7ad0e25badd361758beea39b07a1687174`.

| Method | Series | Paired predictions | MAE (kg) | WAPE (%) |
|---|---|---:|---:|---:|
| Last observation naive | SYN-CHICKEN | 399 | 3.332852 | 38.637823 |
| Last observation naive | SYN-EGGS | 399 | 1.470802 | 38.372336 |
| Last observation naive | SYN-MILK | 399 | 1.125957 | 36.993666 |
| Last observation naive | SYN-RICE | 399 | 2.218028 | 21.171271 |
| Last observation naive | SYN-VEGETABLES | 399 | 2.314672 | 39.332339 |
| Last observation naive | Pooled (five series) | 1,995 | 2.092462 | 32.834264 |
| Daily seasonal naive, lag 7 | SYN-CHICKEN | 399 | 3.267003 | 37.874427 |
| Daily seasonal naive, lag 7 | SYN-EGGS | 399 | 1.181075 | 30.813538 |
| Daily seasonal naive, lag 7 | SYN-MILK | 399 | 0.839536 | 27.583217 |
| Daily seasonal naive, lag 7 | SYN-RICE | 399 | 1.788789 | 17.074155 |
| Daily seasonal naive, lag 7 | SYN-VEGETABLES | 399 | 1.999338 | 33.973999 |
| Daily seasonal naive, lag 7 | Pooled (five series) | 1,995 | 1.815148 | 28.482743 |
| Recursive trailing seven-day mean | SYN-CHICKEN | 399 | 2.589188 | 30.016506 |
| Recursive trailing seven-day mean | SYN-EGGS | 399 | 1.073355 | 28.003194 |
| Recursive trailing seven-day mean | SYN-MILK | 399 | 0.852813 | 28.019415 |
| Recursive trailing seven-day mean | SYN-RICE | 399 | 1.615772 | 15.422686 |
| Recursive trailing seven-day mean | SYN-VEGETABLES | 399 | 1.817511 | 30.884281 |
| Recursive trailing seven-day mean | Pooled (five series) | 1,995 | 1.589728 | 24.945513 |

Detailed horizon-step metrics: [NW011S_RESULTS.csv](NW011S_RESULTS.csv). Origin-level actual and forecast values, with cutoff, step, source ID, synthetic provenance and target kind: [NW011S_PREDICTIONS.csv](NW011S_PREDICTIONS.csv), SHA-256 `756c454279b3d77e0781f170561cfa6fff04842bd8160020368dcea2f2c5e1b1`. Reproduce both files from the repository root with:

```bash
cd apps/api
/home/fahri/.local/bin/uv run --locked python -m api.forecast_validation
```

The command verifies manifest sizes and SHA-256 values, including the aggregate hash, before reading demand. The bundle was not modified. Evaluation is a synthetic mechanics diagnostic only. It does not satisfy the public benchmark, establish performance on observed food-service demand, or select a final model. No NW-011S result was used to tune or select a forecasting method. Public dataset access and licensing remain prerequisites for NW-005/NW-011; synthetic holdout policy evaluation remains separately required. The experiment ran from an uncommitted working tree; no commit was created.

## B. Public forecast benchmark
After license/schema validation, freeze series and chronological split before evaluation. Use rolling origins within validation/test, same origins and horizons across models, only data known at each origin. Fit transformations on training data only; tune on validation; freeze final model and evaluation rules before test. Report number of series, observations, exclusions, cutoff, horizon, missingness, model configuration, runtime and provenance. MAE = sum absolute errors / number of paired observations; WAPE = 100 * sum absolute errors / sum absolute actuals, undefined when denominator zero. Report by horizon and aggregate with explicit weighting; compare only compatible units/targets. Select model by validation MAE/WAPE with simplicity as tie breaker. If ML fails to beat seasonal-naive, retain best justified baseline; report held-out results regardless of direction. Test future leakage with perturbed future values; earlier forecast must remain unchanged. The current dataset-specific split and target protocol is recorded under NW-005R below and in DATASET_VALIDATION.md.

### NW-005R FreshRetailNet-50K benchmark protocol proposal (2026-12-24)

This freezes a compatible evaluation design for review before NW-011; it does not execute forecasting, compare candidate results, or select a model. The source is the owner-conditionally approved FreshRetailNet-50K dataset, revision `c374e85975c82816c495acfa904cc55ab14a47d3`, profiled under NW-005R. Use all 50,000 complete series keyed by `(city_id, store_id, product_id)` and the source `sale_amount` target. The target is globally normalized observed retail sales, not kilograms, restaurant consumption, or ingredient demand. Keep this benchmark distinct from NW-006 synthetic policy evaluation and every historical NW-021 artifact/outcome.

Preserve the source's 90-day `train.parquet` (2024-03-28–2024-06-25) and seven-day `eval.parquet` (2024-06-26–2024-07-02). Within train only, use an expanding rolling validation: initial history 2024-03-28–2024-05-29; validation spans 2024-05-30–2024-06-25 with forecast-date cutoffs 2024-05-30, 2024-06-06, 2024-06-13, and 2024-06-20. The first three blocks score seven days and the last scores six available train days. At each cutoff, only observations strictly before that date are forecast inputs. Later origins may use earlier validation outcomes only after those dates have passed. Fit any transformation per origin using only observations through its cutoff. After choices are frozen, refit on all 90 training dates and evaluate on official eval exactly once for the final report. The public eval labels and profiling counts have been exposed for descriptive integrity checks; none has been used for candidate selection, tuning, or comparison. Do not tune after the final eval.

Compare the existing last-observation naive, daily seasonal naive (lag 7), and recursive trailing seven-day mean on identical series, cutoffs, and forecast steps 1–7. No future covariate is usable unless independently documented as known at the cutoff; these baselines use past sales and dates only. Use observed normalized sale amounts as the target; retain stockout-censored outcomes in the observed-sales forecast metric and do not impute latent demand. `stock_hour6_22_cnt` and `hours_stock_status` may be used for post-freeze descriptive stratification only, not as future inputs or for model selection. Report MAE and WAPE per horizon, per series, and pooled over paired series/date/step observations; pooled WAPE is undefined when summed actual normalized sales are zero. Retain the existing metric definitions and validation-only model selection rule. No numeric forecast acceptance threshold is added. The procurement policy gates (≤1 pp fulfillment degradation, strict lower expiry waste in designated synthetic risk scenarios, zero critical invariant violations) remain unchanged and apply only to their stated policy evaluation, not this retail forecast benchmark.

## C. Policy replay
Pre-generate identical latent demand, initial stock, supplier conditions and random draws for each policy. Use 60-day replay after 120-day initialization as provisional synthetic scenario; run at least 10 predeclared seeds (42 through 51) plus deterministic stress fixtures. Each policy sees only prior observations and current state. Baseline: daily order-up-to using trailing 7-day mean times lead+review days plus same configured safety target, subtract eligible on-hand and confirmed inbound within horizon; apply pack, minimum, max order and budget, using the same operator-provided item priority and FEFO fulfillment rules. Baseline is a defined heuristic, not observed restaurant behavior. Candidate: expiry-aware policy in AI_SPECIFICATION. Optional ablation: same forecast for both policies to isolate procurement logic. Keep budget, service goals, item priority, lead times, food safety rules, timing, initial inventory identical. Record daily ledger; validate mass balance (opening + receipts + adjustments_in = closing + consumption + discard + adjustments_out). Report in-horizon waste and terminal stock separately; include pending inbound commitments and costs, and do not hide end effects.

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

Report paired differences by seed, median/range, negative outcomes and service tradeoffs. Do not equate waste cost difference with net savings. The owner-approved fulfillment tolerance is candidate demand fulfillment no more than one percentage point below baseline, measured as an absolute percentage-point difference.

### NW-021 primary synthetic policy evaluation — frozen protocol v1.0

Before running the ten-seed comparison, the owner froze generator `1.0.0`, seeds 42–51, the original per-seed opening batches, 120 continuous warm-up days, and 60 scored days (`2026-05-01`–`2026-06-29`). Inventory is carried through warm-up without a reset. Each paired policy uses identical latent demand and supplier terms and only information available before the current decision cutoff. Forecasting uses provisional `last_observation_naive`, `baseline-v1`, with a seven-day horizon. The review interval is one day, timezone is Asia/Jakarta, the budget is Rp500,000 per simulated location per day with no carryover, and the budget resets before priority-ordered decisions. All values are synthetic assumptions, not observed restaurant operations.

Fixed priority is Rice (`SYN-RICE`), Chicken (`SYN-CHICKEN`), Vegetables (`SYN-VEGETABLES`), Eggs (`SYN-EGGS`), then Milk (`SYN-MILK`). The mapping must exactly match generated canonical identifiers and names. A shared seven-observation trailing arithmetic mean is computed from latent demand strictly before each decision. During the first seven days neither policy orders. Safety stock equals one such mean-day. Each daily maximum is `2 × mean × (supplier lead days + 1)`, rounded down to whole supplier packs; a zero mean gives zero cap, and a cap below MOQ makes a positive order infeasible.

The baseline is daily order-up-to: target is trailing mean × (lead days + one-day review interval) plus the one-day safety target, less eligible on-hand and confirmed inbound arriving within that coverage period. A positive shortage is rounded up to packs; MOQ is also rounded up to a pack multiple. The requested quantity is bounded by the explicit maximum. The daily budget is applied sequentially in fixed priority; when the requested quantity is unaffordable, the baseline selects the greatest affordable whole-pack amount no greater than its bounded request, or zero if that amount is below MOQ. NIRWASTE uses production `select_candidate` and its existing lexicographic objectives, with the same daily cap, remaining budget, supplier constraints, safety target, priority, demand history and FEFO service. Optimizer objectives are unchanged.

Daily event order: expire batches at start of day; receive due committed inbound; decide procurement using prior demand and current eligible stock; fulfill that day's latent demand by FEFO; then make that observation available at later cutoffs. Orders arrive only after supplier lead time. Commitments and receipts are costed on their event dates. Report outstanding inbound and physical inventory at the evaluation boundary. Check mass balance daily; negative stock or imbalance is a critical invariant failure.

Primary aggregation is pooled across ten seeds and 60 scored days, using kilograms for all five series. Acceptance requires strictly lower pooled NIRWASTE expiry waste, fulfillment at least baseline minus one percentage point, and zero critical invariant violations across every run. Undefined primary metrics make the result `NOT EVALUABLE`. Per-seed paired differences, median, range and seed counts are secondary diagnostics, not alternate acceptance rules. Separate procurement commitments, received costs, expiry waste costs, terminal inventory and outstanding inbound; they do not imply realized savings. Seed 42 was examined in NW-011S diagnostics and is not an unseen holdout. These results are synthetic mechanics evidence; the forecast model remains provisional and NW-005/NW-011 remain open.

The reproducible run records the full configuration and its SHA-256, each source manifest/checksum, working-tree fingerprint, lockfile checksum, per-seed policy and paired outcomes, and per-day/per-item ledger rows. Generated bundles and result artifacts stay under ignored `data/processed/policy-evaluation/`; the canonical seed-42 bundle is only read and verified. No public dataset is used.

### NW-021 measured primary result (2026-12-17)

The frozen protocol ran all ten paired seeds (20 policy simulations): 3,600 simulated location-days, including 2,400 warm-up and 1,200 scored location-days. The output contains 18,000 per-day/per-item rows, 20 per-seed policy summaries, 100 seed/item summaries and 10 paired seed rows. All ten scenario manifests and their files matched deterministic generator output and recorded SHA-256 values. Seed-42 aggregate hash remains `41a1b3a7132a570bcf978d729c85afd2394124ae09a75aaa63a1458db58e8987`; the other nine manifest hashes are in the machine-readable manifest artifact.

| Seed | Baseline expiry (kg) | NIRWASTE expiry (kg) | Baseline fulfillment (%) | NIRWASTE fulfillment (%) | Paired fulfillment difference (pp) |
|---:|---:|---:|---:|---:|---:|
| 42 | 0 | 0 | 61.609417 | 60.406828 | -1.202590 |
| 43 | 0 | 5.990 | 62.769753 | 61.059157 | -1.710595 |
| 44 | 0 | 0 | 61.951376 | 60.628979 | -1.322398 |
| 45 | 0 | 0 | 62.257167 | 60.892097 | -1.365070 |
| 46 | 0 | 0 | 60.644134 | 59.302695 | -1.341439 |
| 47 | 0 | 0 | 61.508280 | 60.072054 | -1.436226 |
| 48 | 0 | 0 | 61.969465 | 61.522352 | -0.447113 |
| 49 | 0 | 0 | 62.629649 | 61.478319 | -1.151331 |
| 50 | 0 | 0 | 61.260050 | 59.572262 | -1.687788 |
| 51 | 0 | 0.062 | 61.690920 | 61.360327 | -0.330593 |

Pooled baseline expiry waste was **0 kg** and NIRWASTE expiry waste was **6.052 kg**; relative waste reduction is undefined because baseline waste is zero. The strict lower-waste gate failed. Pooled fulfillment was **61.824305%** for baseline and **60.625374%** for NIRWASTE, a **-1.198931 pp** difference, outside the permitted -1 pp tolerance. The zero-critical-invariant gate passed: **0** violations. No seed met both quantitative per-seed criteria. The primary policy outcome is **FAIL** (not task execution): candidate waste was not lower and the pooled fulfillment tolerance was missed. This does not claim real-world waste or savings.

Paired waste-difference median was 0 kg (range 0–5.990 kg); fulfillment-difference median was -1.331918 pp (range -1.710595 to -0.330593 pp). Baseline versus NIRWASTE procurement commitments were Rp298,485,000 versus Rp295,626,000; received procurement cost was Rp297,585,000 versus Rp292,806,000. Expiry waste cost was Rp0 versus Rp121,040. Evaluation-end physical inventory was 122.369 kg versus 566.150 kg; outstanding inbound was 316 kg versus 348 kg. Cost differences are simulated commitments/receipts and are not realized savings. The complete per-seed, per-item and daily metrics include stockout days and warm-up closing state.

Reproduction from repository root: `cd apps/api && /home/fahri/.local/bin/uv run --locked python -m api.policy_evaluation`. Focused tests: 8 passed. The full local quality gate is recorded in the NW-021 backlog evidence. Configuration SHA-256: `70b79b14ecef72aecc92a264fa4f12c13a54f641c38af70e3e6f864778f02dd9`; runtime was Python 3.14.4, uv 0.13.14, SQLAlchemy 2.1.10, Psycopg 3.3.10 and FastAPI 0.167.0. The evaluation used the uncommitted working tree recorded in `config.json` and lockfile SHA-256 `d1af2ecf306d92c5a95c877d92fd29aa0fa5fe7bc276afeb6fa8bc30d443d8d1`.

Artifacts, all outside Git under ignored `data/processed/policy-evaluation/results/`: `config.json`, `dataset_manifests.json`, `per_seed_policy_results.csv`, `per_seed_item_results.csv`, `paired_comparisons.csv`, `daily_outcomes.csv`, `primary_results.json`, and `artifact_manifest.json`. SHA-256 values are in `artifact_manifest.json`; the primary result JSON SHA-256 is `880fe969309392a22a1cceea6d3d46c0638ecc9514fdb03a69fae968afe1e71b`. An initial simulator draft run was retained under ignored `data/processed/policy-evaluation/pre-correction-run/`; it is excluded from these results because it did not yet record daily receipt quantities or delegate FEFO allocation to the existing risk service. The corrected primary run was repeated with identical configuration and produced byte-identical artifacts. The seed-42 diagnostic reuse, provisional forecast, synthetic-only inputs and failed policy outcome limit claims; public benchmark and model selection remain blocked by NW-005/NW-011.

## D. Agent and domain acceptance
Use fixed independent fixtures including worked oracles in AI_SPECIFICATION. Verify actual tool outputs and approval state, not just response wording. Proposed acceptance gate owner-approved: zero critical invariant violations. Required critical cases must all pass: expired stock excluded; FEFO ordering; missing data not zero; incompatible units rejected; explicit non-negative budget and complete priority enforced; at most one active supplier per item/location and unavailable procurement when none is active; horizon defaults to 7 and accepts 1–30 days; unsupported model horizon returns 422 HORIZON_UNSUPPORTED with no run or points; shortage before arrival surfaced; duplicate movement/import/receipt idempotent; batch required for operational waste; stale approval rejected; unauthorized approval or external order impossible; prompt injection cannot change policies; tool timeout returns explicit failure; numerical fields exactly trace to tool evidence; observed vs simulated provenance retained. For agent evaluation, report case count, exact numeric grounding rate, constraint compliance and unauthorized-action rejection rate; run repeated trials under fixed model/config where stochastic. Record failures, do not silently retry until pass. Domain tests must run without LLM. Include integration test for import -> forecast -> risk -> proposal -> approval -> waste record, with no external purchase side effect.

## Reproducibility and release gate
Record data hashes, code commit, dependency lock, model configuration/version, seed, time splits, experiment parameters and commands. Keep restricted source data out of repository. Publish summary metrics and allowed artifacts. Before demo, require critical invariant tests and end-to-end workflow pass, licenses cleared, provenance visible, reproducible experiment run and documented limitations. Efficacy claims remain conditional on observed results. No tests or experiments have been executed during P03 planning.

### NW-021R read-only policy diagnosis (2026-12-18)

The original NW-021 result remains **FAIL**. The diagnostic did not change the original configuration, results, code, tests or acceptance thresholds. All seven files in `data/processed/policy-evaluation/results/artifact_manifest.json` matched their recorded SHA-256 values; configuration SHA-256 remains `70b79b14ecef72aecc92a264fa4f12c13a54f641c38af70e3e6f864778f02dd9` and primary-result SHA-256 remains `880fe969309392a22a1cceea6d3d46c0638ecc9514fdb03a69fae968afe1e71b`. All ten scenario bundles also passed the existing size, file-hash, aggregate-hash and deterministic-generator checks.

The diagnostic independently reconciled 9,000 paired seed/date/item rows: paired latent demand, trailing means, caps and safety targets were identical. It checked all 18,000 item-day mass-balance equations and 3,600 policy/seed/day budget totals; maximum daily commitment was Rp500,000. Source order and tests confirm the replay expires stock, receives due inbound, decides using prior history, fulfills by FEFO, and only then records that day's latent demand. Inbound is removed from pending state when received. The simulator calls the production `select_candidate` and `project_risk` services. No simulator/accounting defect was confirmed. Existing tests include future-demand perturbation, repeatability, daily mass balance, budget/cap rules, FEFO and single receipt; they do not constitute paired policy results on stress scenarios.

The committed budget was Rp298,485,000 for baseline and Rp295,626,000 for NIRWASTE, against Rp300,000,000 available per policy. Baseline spent the full daily budget on 307 of 600 scored days; NIRWASTE did so on 122 days. No order hit its cap, and no positive cap was below MOQ. After higher-priority items, the budget could not fund MOQ on 73 NIRWASTE Chicken days, 61 Vegetables days, 593 Eggs days and 593 Milk days; the equivalent baseline counts were 147, 600 and 600 for Vegetables, Eggs and Milk (zero for Chicken). This is budget exhaustion at the item's turn under the approved sequential priority rule, not a cap/MOQ calculation defect. The pooled budget does not carry between days.

| Item | Baseline unmet (kg) | NIRWASTE unmet (kg) | Baseline terminal physical (kg) | NIRWASTE terminal physical (kg) | NIRWASTE commitment (Rp) |
|---|---:|---:|---:|---:|---:|
| Rice | 1.133 | 0 | 120.877 | 557.219 | 90,900,000 |
| Chicken | 961.026 | 923.711 | 1.058 | 8.108 | 177,480,000 |
| Vegetables | 1,984.934 | 2,284.940 | 0.434 | 0.823 | 26,220,000 |
| Eggs | 2,388.164 | 2,358.164 | 0 | 0 | 900,000 |
| Milk | 1,814.995 | 1,807.995 | 0 | 0 | 126,000 |

Candidate rice terminal stock accounts for 557.219 of 566.150 kg; it is physical stock with expiry dates 23–30 days after the June 29 boundary, not measured waste. A further 348 kg is outstanding inbound, reported separately (baseline: 316 kg). Candidate terminal inventory within seven days of expiry is 8.931 kg (baseline: 1.492 kg). The additional 443.781 kg terminal physical inventory is concentrated in rice. This is a terminal-horizon exposure: the scored run does not observe consumption or expiry after June 29, so these balances must not be reclassified as waste or savings.

The two scored NIRWASTE expiry events are both Vegetables and reconcile to 6.052 kg and Rp121,040:

| Seed | Order → receipt → first unusable date | Forecast at order cutoff | Stock / inbound at cutoff (kg) | Order (kg) | Latent demand receipt-to-expiry window (kg) | Consumed from order lot (kg) | Expired (kg) |
|---:|---|---:|---:|---:|---:|---:|---:|
| 43 | May 6 → May 7 → May 10, 2026 | 6.822 kg/day | 4 / 0 | 20 | 15.466 | 14.010 | 5.990 |
| 51 | May 4 → May 5 → May 8, 2026 | 6.226 kg/day | 1 / 0 | 16 | 15.938 | 15.938 | 0.062 |

The independently reconstructed production selector returned the same 20 kg and 16 kg quantities as the artifact. On May 6, seed 43 had a 22 kg cap and Rp410,000 remaining before Vegetables; the selected 20 kg cost Rp400,000. The seven-day projection had 23.754 kg unmet, zero projected expiry and 5.658 kg safety deficit. On May 4, seed 51 had a 24 kg cap and Rp320,000 available; it selected 16 kg for Rp320,000, with 26.582 kg projected unmet and zero projected expiry. The objective is lexicographic: unmet demand, expiry waste, safety deficit, cost, quantity. In both cases the received lot could serve only three dates, while the projection spans seven. Realized demand on those usable dates was lower than the repeated last-observation prediction. This is a confirmed provisional-forecast/policy exposure under the frozen objective, not evidence that inventory accounting or expiry ordering was wrong. It does not establish that the optimizer is generally biased toward over-ordering.

Forecast diagnostics used chronological rolling origins across seeds 42–51 and all five synthetic item series. Each origin used only observations dated before its cutoff; forecast horizons were seven days, truncated at the evaluation boundary. There were 19,950 paired forecast/actual values per method. Signed bias is prediction minus actual; over/under totals are separate positive-part sums.

| Method | MAE (kg) | WAPE | Signed bias (kg) | Overforecast (kg) | Underforecast (kg) |
|---|---:|---:|---:|---:|---:|
| Last observation naive (method used by candidate) | 2.032352 | 32.560819% | -293.686 | 20,125.873 | 20,419.559 |
| Seasonal naive, lag 7 | 1.859467 | 29.790972% | -752.465 | 18,171.947 | 18,924.412 |
| Recursive trailing seven-day mean | 1.534467 | 24.584077% | -654.255 | 14,979.184 | 15,633.439 |

The rolling-origin comparisons are exploratory and not a model-selection result. Last-observation WAPE was highest for Eggs (42.000%), Vegetables (38.645%) and Milk (36.079%); the recursive trailing mean had lower MAE/WAPE on each item in this synthetic window. The procurement baseline is an order-up-to heuristic using the trailing mean, not an observed operator policy and not the same as a separate public benchmark. These errors alone do not prove the cause of pooled fulfillment degradation; vegetable and later-priority shortages plus high-priority terminal rice stock also reflect the per-item objective, priority-ordered shared budget and endpoint.

#### Findings and classification

- **Confirmed implementation defect:** none found in the reviewed simulator, demand pairing, ledger accounting, receipt handling, budget cap, FEFO execution or production selector integration.
- **Confirmed policy limitation:** the approved optimizer solves each item in fixed priority order under a daily shared budget and explicitly is not a global optimum. It spends Rp268,380,000 on Rice and Chicken before later items; the later-item MOQ blocks above are observed. Candidate NIRWASTE improves Rice and Chicken fulfillment but worsens Vegetables by 300.006 kg unmet relative to baseline; small Eggs/Milk improvements do not offset it. Preserve operator priority unless the owner approves a different allocation contract.
- **Confirmed policy/model exposure:** the candidate uses provisional last-observation forecasts, which had higher error than the existing simple methods in this exploratory synthetic comparison. For short-shelf-life Vegetables, the fixed seven-day optimizer horizon and unmet-first objective can favor the largest affordable order even though the receipt can serve only three dates. Actual lower demand then leaves a residual that expires. This is not classified as a contract violation: the frozen development protocol uses the approved seven-day forecast and optimizer objective.
- **Confirmed experiment-design limitation:** baseline waste was zero for all ten seeds, making strictly lower candidate waste mathematically impossible in this experiment. Keep its original FAIL. The primary runner records only seeds 42–51; it does not emit paired outcome rows for deterministic stress fixtures requested by the general policy replay protocol. Seed 42 was already examined in NW-011S. The current result is not an untouched validation result.
- **Unconfirmed hypothesis:** changing forecast or coverage horizon, adding cross-item budget allocation, or reducing terminal stock may improve paired metrics. No such causal effect was tested, and no outcome is claimed.

#### Follow-up proposals (not implemented)

1. **Retain the frozen policy as the comparison control.** Evidence: original result and hashes reconcile; no simulator defect was reproduced. Risk: the current result remains a failed acceptance and does not establish operating efficacy. Regression coverage should retain independent ledger, shared-budget, priority, FEFO, receipt and paired-input oracles.
2. **Evaluate forecast alternatives only after public benchmark clearance and model selection.** Evidence: synthetic rolling-origin WAPE/MAE favors the trailing mean over last-observation, but covers only these already examined scenarios. The affected integration is the existing forecast service consumed by procurement/risk. Compare frozen candidates by item and horizon with cutoff perturbation, then rerun every affected policy result; guard against transfer claims and service degradation.
3. **Run an owner-approved allocation ablation without changing the current priority contract.** Evidence: later-priority items frequently cannot fund MOQ after earlier allocations while Rice terminal stock is elevated. Compare the frozen sequential allocator with a separately specified alternative while keeping budget, operator priority input, scenarios and constraints fixed. Owner approval is required if the alternative changes priority semantics. Test per-item unmet demand, budget totals, pack/MOQ feasibility and deterministic tie-breaking. Risk: improving aggregate service may violate intended item priorities.
4. **Measure horizon and terminal effects in a separate preregistered experiment.** Keep the current seven-day result unchanged. Test candidate coverage choices against lead/review and short shelf-life examples; record post-score runout/expiry separately from scored metrics and retain daily ledger reconciliation. Test arrival-before-availability, expiry boundary, projected waste, unmet demand and terminal-stock accounting. Any policy/horizon change requires owner approval and a newly frozen protocol.

Future validation should add independently generated expiry-risk scenarios (demand volatility, short shelf life and supplier constraints where supported) while retaining ordinary low-waste scenarios. Pair policies on identical exogenous inputs; split development from untouched validation seeds before tuning; include paired deterministic stress fixtures; freeze metrics/thresholds before inspecting validation results. Keep the one-point fulfillment tolerance and zero critical-invariant requirement unchanged. Do not generate or inspect final validation outcomes as part of this diagnosis.

Reproduction: `cd apps/api && /home/fahri/.local/bin/uv run --locked python ../../data/processed/policy-evaluation/nw021r-diagnostics/diagnose.py`. The read-only script and its separate JSON/CSV outputs are under ignored `data/processed/policy-evaluation/nw021r-diagnostics/`; original `results/` files were not changed. No database, Gemini request, production code, tests, dependencies or acceptance thresholds were changed.

### NW-021P improved-policy protocol v1.1.0 (owner-approved; frozen for NW-021A)

**Status:** owner-approved and frozen for NW-021A development execution. Protocol parameters, seed assignment, fixtures, arms, metrics, aggregation, zero-baseline rules and selection logic are frozen before outcomes. No validation scenarios or outcomes may be generated or inspected in NW-021A. This protocol does not alter NW-021 v1.0, its artifact directory, hashes, measured result or **FAIL** outcome.

#### Goal and estimands

Retain the existing baseline and NIRWASTE policies as controls. Compare proposed policy changes on paired synthetic scenarios to measure their effect on expiry waste, demand fulfillment, procurement cost, inventory and critical invariants. The primary efficacy estimand is expiry-waste mass for the predesignated expiry-risk stratum, pooled across its six scenario seeds. The ordinary-demand stratum is a regression control and is reported separately. The mixed ten-seed pool is secondary; it must not mask the risk-stratum result. The NW-021 seed-42 result is a legacy regression reference only, not a development or validation seed and not an unseen result.

This protocol is synthetic mechanics evidence only. It cannot establish real-world restaurant performance, Indonesian demand accuracy, savings, food-safety certification or final forecasting-model selection. NW-005/NW-011 public benchmark access, rights review and model selection remain required.

#### Scenario partitions and deterministic generation

| Partition | Seeds | Normal controls | Expiry-risk scenarios | Access rule |
|---|---|---:|---:|---|
| Development | 52–61 | 52–55 (4) | 56–61 (6) | Available only for NW-021A after protocol approval |
| Untouched validation | 62–71 | 62–65 (4) | 66–71 (6) | Must not be generated, listed, profiled or evaluated until a candidate policy, source fingerprint, analysis code, protocol manifest and report template are frozen |

Within each partition, assign seeds 56–57/66–67 to demand-spike profiles, 58–59/68–69 to demand-decrease plus short-shelf-life profiles, seed 60/70 to supplier, pack and MOQ constraints, and seed 61/71 to constrained budget and confirmed inbound. Keep this assignment and all exogenous-input generation independent of policy. Derive separate deterministic random streams from SHA-256 of `nirwaste-policy-eval-1.1.0:<partition>:<seed>:<stream-name>`; use the first eight digest bytes as the stream seed. For continuous factors, sample uniformly on the stated interval at 0.01 increments; for durations and day offsets, sample uniformly over inclusive integer bounds; quantize generated quantities to 0.001 kg. Generate each scenario once, serialize and hash it, then pass the same immutable inputs to every policy arm. Do not regenerate a scenario separately for a policy.

For the development partition, the profile stream chooses the target item first; decrease profiles choose among the four perishable ingredients, while other profiles choose among all five. The demand-event stream draws start offset, duration, then multiplier. The supplier stream draws shelf life in canonical item order, then (for seed 60) lead days, pack multiple and MOQ packs in that order per item. The opening-stock stream chooses the perishable item if not already selected, then stock factor and expiry offset. The inbound stream draws item, arrival offset and pack count. In spike/decrease profiles, the selected item's already-generated residual from its weekday mean is multiplied by the frozen noise factor for both history and scored demand; values are truncated at zero and quantized. The event multiplier is then applied only to its preassigned scored dates. This deterministic residual scaling is the operational meaning of the proposed noise standard-deviation range.

The stress-profile perishable opening batch is introduced once at the scored-window boundary (`2026-05-01`) after the same 120-day warm-up for both controls and every candidate. It is an exogenous opening balance for the scored simulation, not a supplier receipt, procurement order, or live-inventory mutation. Its quantity is included in the ledger opening balance on that boundary. Seed-61 confirmed inbound remains distinct and unavailable until its arrival date.

All generated demand remains nonnegative latent `simulated_demand` in kg at 0.001 kg precision, over the existing 120 historical and 60 scored daily periods. Forecast decisions at date t may use only observations dated before t. Preserve the existing event order, expiry boundary, FEFO tie-breaking, ledger equations, item identities, units and provenance. Normal controls use the unmodified synthetic generator 1.0.0 assumptions and settings; no new values are presented as observed or empirically calibrated.

#### Proposed scenario parameter ranges

These ranges are deliberately selected mechanics stress assumptions. They are not estimates of food-service operating distributions. The four normal controls remain exactly at generator 1.0.0 assumptions. Apply the following perturbations only to the six preassigned expiry-risk seeds in each partition; all random draws and selected item IDs are determined by the frozen protocol seed streams.

| Input | Proposed frozen range / rule | Justification and guard |
|---|---|---|
| Baseline demand | Keep existing per-item means, weekday multipliers and noise values from DATA_SPECIFICATION.md | Provides the normal control without changing NW-006 |
| Demand spike | One selected item per spike scenario; start at scored offset 7–40; multiplier 1.50–2.00 for 1–3 consecutive scored days; other demand unchanged | Isolates short demand surges; multiplier is a synthetic stress value, not measured frequency |
| Demand decrease | One selected item per decrease scenario; start at scored offset 5–35; multiplier 0.40–0.60 for 5–10 consecutive scored days | Tests inventory exposure after a sustained drop; the event schedule is exogenous and fixed before policy replay |
| Noise | Existing standard deviation multiplied by 1.00–1.50 only in the spike and decrease profiles; truncate at zero and quantize to 0.001 kg | Varies volatility without changing target semantics |
| Shelf life | Stress-profile ranges by ingredient: rice 14–30 days; chicken 3–7; vegetables 2–5; eggs 7–14; milk 4–9 | Retains ingredient-specific ordering while creating short-life cases; every supplier term must satisfy shelf life > lead time |
| Supplier lead time | Integer 1 through `min(4, shelf_life_days − 1)` in supplier-constraint profiles; normal controls retain current terms | Exercises delayed availability while keeping every supplier term valid; orders cannot satisfy demand before arrival |
| Pack and MOQ | Pack is 1–2 whole multiples of the current per-item pack; MOQ is 1–3 whole packs | Exercises pack rounding and infeasible minimums while preserving integer IDR costs |
| Price | Keep current per-item IDR/kg prices fixed | Isolates budget and quantity effects rather than adding a price confounder |
| Daily budget | Rp500,000 in normal and unconstrained profiles; Rp250,000 in the constrained-budget profile; no carryover | Rp250,000 is a predeclared 50% budget stress, not a customer estimate; both policies receive the same budget |
| Opening stock | In expiry-risk profiles, one selected perishable item receives an eligible scored-window opening batch equal to 0.50–2.00 times mean demand × (lead days + one-day review), with expiry offset 1–7 scored days; inject at the 2026-05-01 scored boundary after warm-up | Creates an exogenous expiry exposure flag without selecting scenarios on policy outcomes; it is opening balance, not receipt; preserve original normal opening batches in controls |
| Confirmed inbound | Usually 0–2 records per selected item; seed 61/71 must include at least one; arrival 1–4 days after cutoff; quantity 1–3 packs; expiry is receipt date plus valid shelf life | Tests pending coverage and receipt timing; inbound remains separate from physical stock until arrival |
| Priority | Rice → Chicken → Vegetables → Eggs → Milk for all controls and main-effect ablations | Preserves the original NW-021 priority order; any priority-semantic alternative is a labeled experimental arm and requires owner approval before production use |

The input-only expiry-risk designation is based on the preassigned stress profile and the scheduled known-expiry batch condition, never on realized baseline or candidate waste. Do not drop or reclassify a seed after observing its outcome. Report its measured waste even if it produces zero expiry.

#### Deterministic paired stress fixtures

Run the same fixture inputs against baseline, NIRWASTE control and candidate arms as correctness diagnostics. These fixtures are individually reported and never pooled into the stochastic seed estimate. All dates below are relative simulation dates; use exact decimal kg and integer IDR in fixture files.

| Fixture | Frozen input | Independent expected behavior |
|---|---|---|
| Demand spike / leakage | One item has demand 2 kg/day for three days, then 8 kg/day for two days; perturb only the future spike after a prior cutoff | Earlier forecasts and orders remain unchanged; later decisions may use spike observations only after they occur |
| Demand decrease / expiry | 8 kg eligible stock expires at start of day 4; demand is 4 kg on day 0 and 1 kg/day on days 1–3 | Expiry is the residual at the day-4 boundary; report fulfilled, unmet, and expired quantities separately |
| Short shelf life | 4 kg eligible stock, expiry day 3; confirmed 6 kg inbound arrives day 1 and expires day 4; demand 2 kg/day on days 0–4 | Inbound is unavailable before day 1; expected total fulfilled is 8 kg, expiry is 2 kg at day 4, unmet is 2 kg and ending stock is 0; FEFO and mass balance hold |
| Constrained shared budget | Rice demand/max 5 kg, pack/MOQ 5 kg at Rp15,000/kg; Chicken demand/max 2 kg, pack/MOQ 2 kg at Rp45,000/kg; budget Rp100,000; Rice precedes Chicken | Rice can receive one 5 kg pack for Rp75,000; remaining Rp25,000 cannot fund Chicken MOQ; report residual shortage and no over-budget order |
| Supplier lead time | Lead 3 days, shelf life 7 days, no opening stock; demand 2 kg/day on days 0–3 | An order at day 0 cannot fulfill demand on days 0–2; receipt is available only on day 3 |
| MOQ infeasibility | Pack 1 kg, MOQ 3 kg, explicit maximum 2 kg, no stock, forecast shortage 2 kg | No positive order is feasible; report the 2 kg shortage, not a fabricated partial MOQ |
| Confirmed inbound | No physical stock; confirmed 4 kg inbound arrives day 2; demand 3 kg/day on days 0–2 | Physical stock remains zero before receipt; inbound cannot fulfill days 0–1; exactly 4 kg is received once on day 2, 3 kg fulfills that day's demand and 1 kg remains |
| Unavailable forecast | Forecast status unavailable for one item with otherwise valid inventory and supplier terms | Forecast remains unavailable/null, never zero; no unsupported recommendation is produced for that item |

Fixture changes to prior NW-013/014 or NW-021 approved semantics are not permitted. The fixtures test the existing arrival, expiry, budget, MOQ, missingness and leakage rules; they do not themselves establish performance.

#### Candidate policy arms and ablations

First run each main effect independently against both controls, changing only the listed factor. Then evaluate the complete predeclared factorial on development seeds only. Do not choose combinations by looking at validation outcomes.

| Arm | Single changed factor relative to NIRWASTE control | Fixed behavior / question |
|---|---|---|
| F0 | None | Existing provisional last-observation forecast, seven-day horizon, approved objective and sequential priority |
| F1 | Forecast method: seasonal naive lag 7 | All procurement behavior unchanged; measures forecast-method effect only |
| F2 | Forecast method: recursive trailing seven-day mean | All procurement behavior unchanged; measures forecast-method effect only |
| H1 | Horizon: lead days + one-day review interval, bounded to supported 1–30 days | Forecast method and objective unchanged; tests planning-horizon effect |
| O1 | Rank feasible quantities by projected expiry waste, then unmet demand, safety deficit, cost, quantity | Isolated objective-order ablation; service degradation remains fully scored |
| S1 | Terminal-stock guard: retain only candidates whose projected ending usable stock is no greater than the frozen one-day safety target | Forecast, horizon and objective unchanged; measures protection against stock accumulation; zero-order remains available |
| B1 | Reallocate one feasible MOQ/pack increment at a time to the item with the greatest marginal projected unmet-demand reduction per incremental IDR; recalculate that item's marginal after each increment; operator priority then item ID break exact ties | Start every item at zero, include the first MOQ as one indivisible increment, stop when no next increment fits the remaining daily budget, and enforce each item cap/terms. This changes the approved sequential-priority meaning and is research-only; production use requires separate owner approval |
| COV | No changed policy behavior | Correctness ablation only: compare equivalent eligible on-hand/confirmed-inbound representations and assert each is counted once, at its valid date, by all policy arms; any discrepancy blocks evaluation |

Run isolated F1, F2, H1, O1, S1 and B1 comparisons first. If development gates allow combinations to proceed, evaluate all 3 × 2 × 2 × 2 × 2 = 48 combinations of forecast method (F0/F1/F2), horizon (seven-day/H1), objective (existing/O1), terminal-stock guard (off/S1), and allocator (sequential/B1) on the same development scenarios. Report every arm and combination, including infeasible and failed arms. The COV correctness oracle is mandatory for all runs and is not a performance factor. No candidate is implemented in production by this protocol.

All alternatives are research-only. F1/F2 cannot select the final applicable model and remain subject to NW-011. H1, O1, S1 and B1 change procurement behavior relative to the approved implementation; each requires explicit owner approval before production implementation. B1 also changes sequential priority meaning and must not be represented as owner-approved.

#### Development/validation separation and selection

1. Before NW-021A, owner approval must cover this protocol, parameter table, seed-to-profile mapping, fixture inputs/oracles, arm definitions, metrics, aggregation, zero-baseline rules and report template. Create a canonical protocol manifest and SHA-256 before generating development scenarios.
2. Generate only seeds 52–61 for development. Inspect all required outcomes and report every arm. Changes to scenario rules, policy arms, exclusions, metric code or acceptance logic require a new protocol version and approval; do not relabel a revised run as v1.1.0.
3. Development selection may use only seeds 52–61 and the predeclared rule below. Select at most one policy configuration. If no candidate satisfies the development gates, stop; do not open validation. Any revised candidate requires a new protocol version and an untouched validation partition.
4. Before NW-021V, freeze and hash the selected policy code, configuration, evaluation code, dependencies, protocol manifest and report template. A person or process not involved in tuning should confirm that validation seeds 62–71 are still unopened.
5. Generate and evaluate seeds 62–71 once, using the frozen manifest. Do not tune, exclude, rerun selectively, or change the policy after any validation result is visible. Retain all failed, incomplete and unavailable runs. A new policy after validation requires a new owner-approved version and new untouched validation seeds; seeds 62–71 remain used.
6. Report the existing NW-021 v1.0 result separately; do not pool it into v1.1.0, recompute its metrics, or replace its original artifacts. The already measured NW-021R diagnostic is development evidence and cannot count as validation.

#### Metrics, aggregation and acceptance

For baseline, NIRWASTE control and every candidate, report daily ledger and item-level records with scenario/seed, stratum, item, policy version, demand, fulfilled and unmet quantities, orders, commitments, receipts, expiry waste, waste cost, terminal physical and usable stock, outstanding inbound, budget remaining, binding cap/MOQ status, forecast/model version and provenance. Verify demand accounting and mass balance independently. Keep terminal physical inventory, expiry waste and inbound distinct.

| Measure | Frozen definition and reporting |
|---|---|
| Fulfillment | Pooled `100 × sum(fulfilled kg) / sum(latent demand kg)`; report candidate-minus-baseline absolute percentage points. Undefined when total demand is zero. |
| Expiry waste | Sum expired/discarded synthetic kg over scored dates, by policy, item, seed and stratum. Do not count ending stock or post-horizon inbound as waste. |
| Waste reduction | `100 × (baseline waste − candidate waste) / baseline waste`; undefined for zero baseline. Also report absolute kg difference for every seed and pool. |
| Service and supply | Unmet kg, stockout item-days, receipts, commitments, received cost and daily budget use, pooled and by item/seed. Costs are synthetic commitments, not savings. |
| Inventory | End-of-period physical and usable stock, expiry-date distribution, outstanding inbound, and post-score runout/expiry in a separately labeled tail period. Never fold tail outcomes into scored days. |
| Invariants | Count violations by class and run; acceptance requires zero critical invariant violations in every policy/scenario run. |
| Aggregation | Primary waste and fulfillment: pooled over the six predesignated expiry-risk seeds, all five kg series and all 60 scored days. Also report separately pooled normal-control, pooled all-ten, each item, and each individual seed. Report paired per-seed deltas, median, range, and all negative outcomes. No seed may be dropped or reweighted after results are seen. Report end-of-score physical and usable stock, open inbound, and terminal lot expiry-date distribution; any post-score expiry schedule is exposure only, never counted as observed or scored waste because future demand is unavailable. |

Primary acceptance for a candidate requires all three: (1) pooled expiry-risk waste is strictly lower than baseline; (2) pooled expiry-risk fulfillment is no more than 1.00 percentage point below baseline; and (3) zero critical invariant violations across all candidate runs. Also require the pooled all-ten and normal-control fulfillment degradation not exceed 1.00 percentage point and zero critical invariants; the strict-waste gate is applied only to the expiry-risk stratum. The one-point threshold and zero-invariant rule are unchanged from owner-approved requirements. Report NIRWASTE control performance in parallel; it is not substituted for the baseline comparator.

For a seed with zero baseline waste, report waste reduction as `UNDEFINED`, baseline and candidate waste in kg, and absolute difference; include the seed in its stratum and all-ten pooled sums. Never omit zero-waste seeds. For the pooled expiry-risk stratum: if baseline waste is positive, apply strict candidate < baseline; if baseline is zero and candidate is positive, the waste gate is **FAIL**; if both are zero, the strict gate is **NOT EVALUABLE** and no policy may pass the primary acceptance. The normal-control stratum reports `UNDEFINED` where appropriate and does not receive a strict-waste gate. This proposed rule does not retroactively change the original NW-021 v1.0 gate or its **FAIL** result.

Development candidate selection among configurations meeting the above development gates: lowest pooled expiry-risk waste; then highest pooled fulfillment; then lowest terminal usable stock; then lowest commitment cost; then fixed lexical configuration ID. If the risk-stratum baseline waste is zero, no candidate is selectable for primary validation. Validation is a confirmation of the one selected development candidate, not a new selection opportunity. Per-seed metrics are mandatory diagnostics, not alternate acceptance gates; critical invariants remain zero for every seed.

#### Reproducibility and freeze checklist

Before every development or validation execution, save the approved protocol version/hash, scenario config/hash, immutable input manifests and source hashes, seed/stratum mapping, policy and algorithm versions, code tree fingerprint, dependency lock hash, runtime, forecast cutoffs/horizons, metric implementation/version, report template, exact command and execution timestamp. Store new inputs/results in separate ignored versioned paths; never write into `data/processed/policy-evaluation/results/` or the canonical NW-006 bundles. Produce a machine-readable manifest of every arm and run, including failures. Verify scenario bundle bytes and paired input equality before calculation; independently recalculate primary metrics from daily rows afterward. Do not call an LLM in these experiments.

#### Owner approval record

- [x] Owner approved protocol identifier `NW-021P v1.1.0` and its frozen-for-execution status for development only.
- [x] Owner approved seeds 52–61 for development and 62–71 as untouched validation, with four normal and six risk-profile seeds in each partition.
- [x] Owner approved the synthetic parameter ranges and deterministic random-stream derivation as stress assumptions, not empirical claims.
- [x] Owner approved the eight deterministic fixtures and their expected behaviors.
- [x] Owner approved F1/F2/H1/O1/S1/B1 ablations, the 48-arm factorial and development selection rule.
- [x] Owner approved risk-stratum and all-ten aggregation, zero-baseline reporting, ≤1.00 pp fulfillment tolerance, strict lower-waste requirement and zero-critical-invariant gate.
- [x] B1 remains research-only unless a separate owner decision changes sequential priority semantics for production.
- [x] NW-005/NW-011 public benchmark and final model-selection requirements remain mandatory.

Canonical protocol configuration SHA-256 (canonical JSON, sorted keys, compact separators; hash field excluded) is `824a73b647d4f4b5a253bfd6ebc02d09e6e58473d1cd4a1d2fdb8c87783bcbdd`. The pre-execution machine-readable copy is `data/processed/policy-evaluation/nw021a-v1.1.0/config.json`; its file hash and all input/output hashes are recorded in that run's manifest. NW-021A may generate and evaluate development seeds 52–61 only. NW-021V remains blocked until the selected candidate, implementation, analysis, manifest and report template are frozen and an independent reviewer confirms validation seeds 62–71 remain unopened.

### NW-021A development evaluation (2026-12-18; complete; development PASS)

The NW-021P v1.1.0 configuration above was frozen before scenario generation. The runner used development seeds 52–61 only; its result records `validation_seeds_generated_or_inspected=false`. The original NW-021 v1.0 artifacts, canonical configuration hash, primary-results hash, and **FAIL** outcome remain unchanged.

The complete experiment covered 56 arms (the two unchanged controls, six isolated ablations, and all 48 factorial combinations) across ten paired seeds: **560/560 runs completed, zero failed**. All eight deterministic stress fixtures and the inventory/inbound coverage (COV) oracle passed. Independent per-item daily validation covered **504,000 item-days** and checked paired demand, physical mass balance, nonnegative stocks and orders, supplier lead and shelf life, order caps, pack/MOQ/cost constraints, and daily budget conservation. Every run had zero critical invariant violations.

#### Pooled controls and selected candidate

Fulfillment is pooled fulfilled kg divided by synthetic latent demand. Expiry waste is scored-period only. Costs are simulated commitments, not savings. Physical inventory, usable inventory and outstanding inbound are reported separately.

| Policy | Pool | Fulfillment % | Δ vs baseline (pp) | Expiry waste kg | Baseline waste kg | NIRWASTE waste kg | Commitment IDR | Received IDR | Waste cost IDR | Terminal physical / usable kg | Open inbound kg |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline v1.0 | Risk six | 58.928 | 0.000 | 26.018 | 26.018 | 2.916 | 162,830,000 | 162,590,000 | 511,058 | 89.626 / 89.626 | 200 |
| NIRWASTE v1.0 | Risk six | 57.947 | -0.982 | 2.916 | 26.018 | 2.916 | 162,026,000 | 160,621,000 | 54,116 | 344.299 / 344.299 | 226 |
| Selected candidate | Risk six | 68.521 | +9.593 | 0 | 26.018 | 2.916 | 162,393,000 | 162,343,000 | 0 | 56.470 / 56.470 | 219 |
| Baseline v1.0 | Normal four | 61.860 | 0.000 | 0 | 0 | 0 | 119,380,000 | 119,380,000 | 0 | 57.544 / 57.544 | 116 |
| NIRWASTE v1.0 | Normal four | 60.298 | -1.562 | 0 | 0 | 0 | 118,103,000 | 118,323,000 | 0 | 257.266 / 257.266 | 94 |
| Selected candidate | Normal four | 73.423 | +11.563 | 0 | 0 | 0 | 118,084,000 | 117,929,000 | 0 | 24.305 / 24.305 | 147 |
| Baseline v1.0 | All ten | 60.095 | 0.000 | 26.018 | 26.018 | 2.916 | 282,210,000 | 281,970,000 | 511,058 | 147.170 / 147.170 | 316 |
| NIRWASTE v1.0 | All ten | 58.883 | -1.213 | 2.916 | 26.018 | 2.916 | 280,129,000 | 278,944,000 | 54,116 | 601.565 / 601.565 | 320 |
| Selected candidate | All ten | 70.473 | +10.377 | 0 | 26.018 | 2.916 | 280,477,000 | 280,272,000 | 0 | 80.775 / 80.775 | 366 |

The selected development-only candidate is `FACTORIAL:trailing_7_day_mean-lead-review-current-objective-no-stock-guard-shared-marginal`. Its configuration SHA-256 is `fdf5e991adb89a13dc946dbe5b172ead3273b8b2713c1fde71461382f7b8a2cb`. It passed all frozen development gates: risk, normal and all-ten fulfillment stayed above the maximum permitted degradation; risk waste was strictly below baseline; fixtures passed; and critical invariant count was zero. This is **not production authorization**, does not select the final forecasting model, and does not establish real-world restaurant performance. The trailing-mean forecast is provisional. Shared-marginal allocation changes priority semantics and requires separate owner approval before production use.

#### Complete ablation and factorial tables

`pooled_policy_results.csv` is the complete per-arm table: for both unchanged controls and all 54 experimental arms, it reports risk-six, normal-four and all-ten pooled fulfillment, deltas, waste against both controls, costs, terminal stocks, inbound, negative outcomes and invariant counts. `per_seed_policy_results.csv` contains all 560 total arm/seed records; `per_seed_item_results.csv` contains all 2,800 total arm/seed/item rows; `pooled_item_results.csv` contains all 840 pooled arm/item rows. These machine-readable tables retain every passing, failing and infeasible result. The isolated ablation gates were: F1 **FAIL** (29.640 kg risk waste versus 26.018 kg baseline); F2 **PASS** (22.426 kg); H1 **PASS** (0 kg); O1 **FAIL** (normal/all-ten fulfillment degradation exceeded 1 pp); S1 **FAIL** (fulfillment gates failed); B1 **FAIL** (703.029 kg risk waste). The factorial had 28 PASS and 20 FAIL combinations. In total, **30 of 54 experimental arms passed and 24 failed**; the two unchanged controls are reported separately, not counted as experimental candidates. No failed arm was omitted.

The eight deterministic fixtures all passed: `demand_spike_future_leakage`, `demand_decrease_expiry_boundary`, `short_shelf_life_confirmed_inbound`, `constrained_shared_budget`, `supplier_lead_time`, `minimum_order_infeasible`, `confirmed_inbound_once`, and `forecast_unavailable_is_not_zero`. COV passed: eligible on-hand and inbound were each counted once with inbound unavailable before its arrival.

| Run artifact (under ignored `data/processed/policy-evaluation/nw021a-v1.1.0/`) | SHA-256 |
|---|---|
| `config.json` | `5b9bff7118ab7e27e1e354ea3889f6e74b10a2c0a6e50280070e2fa1f8bffc8a` |
| `daily_outcomes.csv` | `a394d5ab088c41f9e64ebad41a63d2be070b9a2e4aa730174681aad48fb965fa` |
| `per_seed_policy_results.csv` | `58f2d1573fd68ee57276a514e560f480416ebed117aee9441d9280b7571aeb5d` |
| `per_seed_item_results.csv` | `9155013305251b840e05c52c812332ff82b02c5199b5e27a4ddb0f669642d788` |
| `pooled_item_results.csv` | `259b8c028e5a238de00c69bb47baa0a080f72dfe68724b6337ae74ed9355a5b1` |
| `pooled_policy_results.csv` | `7bca4043df3b7514cb9ab0cc374b0ca57ccf2f80a7422384f0cffe2db8847e4c` |
| `run_status.csv` | `8f5e389f4055bd6b511c54a53b548e296a84865aa089f3f26a028e80a508a799` |
| `fixture_results.json` | `e60950a3eeae5533ad6024e976e8177809059f94ceb3a8bf2e974b75a216e196` |
| `primary_results.json` | `de027601764015f558ebf03356001efe128eb682da9efa000010026a018ce655` |
| `selected_candidate.json` | `6dc5191c021bd57cd4a2debfcd6179ac8feb0a3f5482d036716cddab163e36de` |
| `scenario_manifests.json` | `d088402a17e21676f3611c2948e3046a6b612735be296ef80c2a358d850486b9` |
| `artifact_manifest.json` | `7b3438f882ffe38594dd755f737f3373654b5dacf7dc1573f2846fc8314a8a89` |

The manifest records all ten development input-manifest SHA-256 values, Python 3.14.4, uv 0.13.14, SQLAlchemy 2.1.10, Psycopg 3.3.10, the exact reproduction command and source fingerprint. Focused NW-021A tests: **21 passed**. No LLM was called. NW-021V has not started; validation seeds 62–71 were not generated or inspected. NW-005/NW-011 public benchmark and final applicable-model requirements remain mandatory. NW-022/NW-023 were not started.

### NW-021V independent validation (2026-12-18; executed; FAIL — holdout integrity compromised)

The owner-frozen protocol was v1.1.0, canonical SHA-256 `824a73b647d4f4b5a253bfd6ebc02d09e6e58473d1cd4a1d2fdb8c87783bcbdd`. The selected development candidate remained `FACTORIAL:trailing_7_day_mean-lead-review-current-objective-no-stock-guard-shared-marginal`, configuration SHA-256 `fdf5e991adb89a13dc946dbe5b172ead3273b8b2713c1fde71461382f7b8a2cb`. Before generating validation scenarios, all 11 NW-021A manifest artifacts, the original seven NW-021 artifacts, and the recorded original NW-021 **FAIL** outcome verified. The pre-scenario NW-021V freeze SHA-256 is `f221f6b739874584ff9921c516df3f4a6639b3c804436fcfea4c3a1051e9f07f`; it records candidate, protocol, evaluation source, dependencies and report inputs.

The first validation command exited 1 during repeated-output hash comparison. A diagnostic replay then showed 30/30 simulations completed and a nominal candidate-gate PASS, but paired outcomes differed between repeats. Investigation found that the existing simulator mutates mutable evaluation-opening `StockLot` objects supplied by the harness; the same objects were reused across policy arms. Therefore those first metrics were invalid and are preserved as such in `execution_correction.json`, including the mismatched hashes and both diagnostic PASS labels. The runner was corrected to deep-copy these inputs per arm, and an independent unit test covers the mutation boundary. The same already-saved scenario files were then replayed; no candidate, policy, scenario, metric, threshold, or selection rule was changed. The repaired run completed 30/30 runs and its repeated deterministic output hashes match.

Because validation scenarios and diagnostic policy outcomes had already been generated/inspected before the harness correction, the holdout is no longer untouched. The repaired numeric policy gate is reported as descriptive evidence only. **NW-021V independent validation is FAIL** regardless of that numeric gate; this is not a valid independent confirmation and does not authorize candidate promotion. The candidate and forecast model remain provisional, shared-marginal allocation remains unapproved for production, and NW-005/NW-011 public benchmark and final applicable-model selection remain mandatory.

#### Corrected paired results

The table reports scored-period pooled results from the corrected harness. Values are synthetic latent-demand simulations, not restaurant measurements. Waste reduction is `UNDEFINED` for the normal pool because baseline waste is zero. The frozen protocol's numeric gates passed on the corrected replay: candidate risk waste was 7.262 kg versus 9.555 kg baseline; risk, normal and all-ten fulfillment were each above baseline; critical violations were zero; all eight fixtures and the COV oracle passed. Overall validation still failed for the holdout-integrity reason above.

| Policy | Pool | Fulfillment % | Δ vs baseline (pp) | Expiry waste / baseline kg | Commitment IDR | Received IDR | Waste cost IDR | Terminal physical / usable kg | Open inbound kg | Critical violations |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline v1.0 | Risk six | 61.327112 | 0.000000 | 9.555 / 9.555 | 176,258,000 | 175,368,000 | 272,457 | 96.304 / 96.304 | 169 | 0 |
| NIRWASTE v1.0 | Risk six | 60.137036 | -1.190076 | 14.385 / 9.555 | 174,800,000 | 172,865,000 | 489,807 | 363.319 / 363.319 | 190 | 0 |
| Selected candidate | Risk six | 70.815454 | +9.488342 | 7.262 / 9.555 | 176,702,000 | 176,609,000 | 131,892 | 52.897 / 52.897 | 211 | 0 |
| Baseline v1.0 | Normal four | 62.107144 | 0.000000 | 0 / 0 | 119,545,000 | 119,390,000 | 0 | 64.680 / 64.680 | 113 | 0 |
| NIRWASTE v1.0 | Normal four | 60.147586 | -1.959558 | 0 / 0 | 118,210,000 | 117,715,000 | 0 | 239.041 / 239.041 | 124 | 0 |
| Selected candidate | Normal four | 73.380764 | +11.273621 | 0 / 0 | 118,215,000 | 118,071,000 | 0 | 40.231 / 40.231 | 138 | 0 |
| Baseline v1.0 | All ten | 61.637327 | 0.000000 | 9.555 / 9.555 | 295,803,000 | 294,758,000 | 272,457 | 160.984 / 160.984 | 282 | 0 |
| NIRWASTE v1.0 | All ten | 60.141231 | -1.496096 | 14.385 / 9.555 | 293,010,000 | 290,580,000 | 489,807 | 602.360 / 602.360 | 314 | 0 |
| Selected candidate | All ten | 71.835667 | +10.198340 | 7.262 / 9.555 | 294,917,000 | 294,680,000 | 131,892 | 93.128 / 93.128 | 349 | 0 |

#### Every validation seed

Each cell gives fulfillment percent / scored expiry waste kg. The candidate delta is pooled within that seed against baseline. Detailed demand, unmet demand, costs, inventories, inbound, item splits and paired deltas are in `per_seed_policy_results.csv` and `per_seed_item_results.csv`.

| Seed | Frozen profile | Baseline | Current NIRWASTE | Selected candidate | Candidate Δ vs baseline | Candidate critical violations |
|---:|---|---:|---:|---:|---:|---:|
| 62 | Normal control | 61.667% / 0 | 59.407% / 0 | 72.813% / 0 | +11.146 pp | 0 |
| 63 | Normal control | 61.592% / 0 | 60.300% / 0 | 73.461% / 0 | +11.868 pp | 0 |
| 64 | Normal control | 62.959% / 0 | 60.884% / 0 | 73.945% / 0 | +10.986 pp | 0 |
| 65 | Normal control | 62.221% / 0 | 60.005% / 0 | 73.309% / 0 | +11.088 pp | 0 |
| 66 | Demand spike | 63.010% / 2.510 | 61.276% / 2.510 | 73.417% / 3.350 | +10.407 pp | 0 |
| 67 | Demand spike | 61.733% / 0 | 60.005% / 0 | 73.101% / 0 | +11.368 pp | 0 |
| 68 | Demand decrease / short shelf | 62.756% / 0.670 | 61.870% / 2.298 | 73.182% / 0 | +10.426 pp | 0 |
| 69 | Demand decrease / short shelf | 65.172% / 3.051 | 63.642% / 6.253 | 76.368% / 0 | +11.196 pp | 0 |
| 70 | Supplier pack / MOQ | 54.485% / 3.324 | 54.762% / 3.324 | 55.811% / 3.912 | +1.326 pp | 0 |
| 71 | Budget / confirmed inbound | 60.863% / 0 | 59.323% / 0 | 72.958% / 0 | +12.095 pp | 0 |

#### Risk-pool item results for the candidate

| Item | Demand kg | Candidate fulfillment % | Candidate expiry kg | Baseline expiry kg | Candidate unmet kg | Candidate terminal physical / usable kg | Open inbound kg |
|---|---:|---:|---:|---:|---:|---:|---:|
| Rice | 3,703.254 | 80.922427 | 0 | 0 | 706.491 | 14.661 / 14.661 | 85 |
| Chicken | 2,935.826 | 32.852083 | 0 | 3.721 | 1,971.346 | 0 / 0 | 20 |
| Vegetables | 2,163.892 | 88.877726 | 0.588 | 0 | 240.674 | 24.360 / 24.360 | 38 |
| Eggs | 1,457.123 | 81.709986 | 0 | 0 | 266.508 | 8.438 / 8.438 | 44 |
| Milk | 1,081.781 | 88.439804 | 6.674 | 5.834 | 125.056 | 5.438 / 5.438 | 24 |

Per-item results for every policy and all three pools are in `pooled_item_results.csv`. The 8/8 fixtures passed: future-demand isolation, expiry boundary, short-shelf confirmed inbound, shared budget, lead time, infeasible MOQ, confirmed-inbound receipt, and unavailable-forecast handling. COV passed. Across 30 runs, the independent checks verified paired demand, physical mass balance, nonnegative inventory/orders, max-order/pack/MOQ/cost constraints, daily budget conservation and **zero** critical invariants. All runs completed with no imputation. These checks do not cure the holdout-integrity failure.

#### Development comparison and reproducibility

Development candidate risk fulfillment/waste were 68.520887% / 0 kg versus baseline 58.928133% / 26.018 kg. Corrected validation replay reports 70.815454% / 7.262 kg versus baseline 61.327112% / 9.555 kg. The candidate's risk fulfillment delta moved from +9.592754 pp to +9.488342 pp (-0.104412 pp); risk candidate waste increased by 7.262 kg from the development result, while baseline waste decreased by 16.463 kg. The normal candidate fulfillment moved from 73.423129% to 73.380764% (-0.042365 pp); all-ten moved from 70.472582% to 71.835667% (+1.363085 pp). The different seed partition and stress realization limits interpretation; synthetic results establish no real-world restaurant performance.

The ten persisted scenario manifest hashes (seeds 62–71) are recorded in `primary_results.json` and `scenario_manifests.json`; every scenario bundle passed manifest size, per-file SHA-256 and aggregate checks during persistence. The corrected run and its identical repeat produced matching hashes for daily, per-seed, per-item, pooled, fixture and run-status outputs. Output file hashes are recorded in `artifact_manifest.json`; the complete ignored artifact directory is `data/processed/policy-evaluation/nw021v-v1.1.0/`. It includes the original pre-scenario freeze and three superseded preflight manifests, the correction record, ten scenario bundles and all result tables. The original NW-021 artifacts remain unchanged. No Gemini request, production default change, database migration or schema change was made. NW-005/NW-011 remain required; no production promotion, NW-022 or NW-023 is authorized by this result.

Validation artifact fingerprints: `primary_results.json` SHA-256 `8d7f7797d0fd979f1a05b375de18f7514c084bea1d6b1b9b97fd870a6af25e10`; `scenario_manifests.json` SHA-256 `1818e526d11e66f7d8b3a4445b2f6b8945ca2b7fb1780938c1defc88f5892edb`; `execution_correction.json` SHA-256 `8bf9d7a00f7c1feef04fdacdc513a6ae8a8c3b7b7fcd9bd768cfc9b40bce97a9`; `artifact_manifest.json` SHA-256 `c8203dba4b56e540ee01fff770de92af3e1885450633ff15b5cfedd89941d35e`. The focused validation suite passed **8 tests**. The guarded full `scripts/verify.sh` passed (exit 0) against isolated PostgreSQL `nirwaste_nw016r_verify_nw018_20261213_a1`: **158 backend tests**, **3 frontend smoke tests**, Ruff/format, Pyright **0 diagnostics**, backend build, locked dependency verification, frontend lint/format/typecheck/build. Development database was read-only checked after verification: `nirwaste`, Alembic `1eac8a05914a`, `nw002_probe=16016`. No database migration was executed on the development database. Final `git diff --check` is recorded in the execution report.

### NW-021VR evaluation harness integrity review (2026-12-22; development selection changed; owner gate)

#### Root cause and scope

`StockLot` is a mutable dataclass with scalar fields (`item_id`, UUID, dates, Decimal quantity/cost, eligibility). At the evaluation boundary, `simulate_policy` appends each caller-provided evaluation-opening lot object directly into its mutable simulation state (`apps/api/src/api/policy_evaluation.py:790–795`); FEFO consumption later writes the remaining quantity back onto that object (`:700–707`). The simulation therefore mutates its input. Scenario demand, supplier terms, initial batches and demand records are immutable dataclasses inside tuples; confirmed-inbound rows are mutable objects but the simulation only changes its own pending list and does not modify their fields. Budget is an integer. The nested mutable `DevelopmentCase.parameters` dictionary is reporting metadata and is not passed into `simulate_policy`.

NW-021 v1.0 `run_pair` calls `simulate_policy` without evaluation-opening lots (`policy_evaluation.py:1050–1055`), so this particular aliasing defect did not affect its original FAIL result. NW-021A did pass the same `case.opening_lots` reference for each of the 56 arms (`policy_evaluation_v11.py:1701–1711`). Each of the six expiry-risk development seeds 56–61 has a mutable opening lot; four normal seeds have none. The first policy could consume/mutate the lot, and later policies then received a different starting quantity. Results therefore depended on arm order and the defect could affect NW-021A candidate selection.

The prior checks were insufficient because per-simulation mass balance can hold for a different starting quantity, and invariant checks validated each run's internal ledger rather than equality to the canonical exogenous opening lot. Existing pairing checks compared demand but did not fingerprint all scenario inputs or prove input immutability. The NW-021V harness repeated this problem in its first attempt; the corrected descriptive replay isolated opening-lot copies, but its holdout had already been exposed. The NW-021V first attempt, invalid diagnostic outcomes, corrected replay and overall FAIL remain intact in the separate NW-021V artifact directory.

The narrow correction is an evaluation-boundary deep copy of each opening `StockLot` for each policy execution. This keeps the simulator algorithm and candidate policy unchanged, prevents one arm from mutating another arm's input, and covers every `StockLot` field. The new regression suite fingerprints the complete serialized scenario bundle plus budget/profile parameters, actively mutates the copy after each run, compares all three policies alone, paired and under all execution-order permutations, and repeats each order. It also checks demand, supplier terms, opening batches, inbound schedule and budget through the canonical case fingerprint. The tests fail against the prior NW-021V evaluation loop and pass with its per-arm `_copy_opening_lots` boundary.

#### Corrected frozen development replay

The full v1.1.0 development factorial was replayed in a temporary workspace with the original seeds 52–61, all 56 arms, original policy selection rules, and isolated opening-lot copies. The original NW-021A output directory and files were not modified. All **560/560** simulations, all **8/8** deterministic fixtures and COV passed; failed runs and critical invariants were zero. Corrected seed manifest mappings and the original source fingerprint match the historical NW-021A run. The separate corrected results and complete artifact manifest are under `data/processed/policy-evaluation/nw021a-v1.1.0-corrected/`.

| Corrected replay arm | Risk fulfillment | Risk Δ vs baseline | Risk expiry waste / baseline kg | Normal fulfillment | Normal Δ vs baseline | All-ten fulfillment | All-ten Δ vs baseline | Critical violations |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Historical selected trailing-mean/shared-marginal candidate | 68.566035% | +9.637902 pp | 27.364 / 26.018 | 73.423129% | +11.562957 pp | 70.499755% | +10.404310 pp | 0 |
| Corrected selected seasonal-naive/lead-horizon/stock-guard/priority-budget candidate | 58.772469% | -0.155664 pp | 20.018 / 26.018 | 61.837380% | -0.022792 pp | 59.992680% | -0.102764 pp | 0 |

Under the original selection rule, the historical selected arm now fails the strict risk-waste criterion (27.364 kg is greater than the 26.018 kg baseline). The corrected replay selects `FACTORIAL:daily_seasonal_naive_lag_7-lead-review-current-objective-stock-guard-priority-budget`, with `forecast_method=daily_seasonal_naive_lag_7`, lead-time horizon enabled, current objective, terminal stock guard enabled and shared-marginal allocation disabled. Its corrected development numeric gates pass. Its candidate canonical configuration SHA-256 is `04658a749e775a773e2617af2eeff2bdae6181279d7c9b11f360b882f400ff30`, different from the historical selected candidate hash `fdf5e991adb89a13dc946dbe5b172ead3273b8b2713c1fde71461382f7b8a2cb`.

Because corrected development selected a different candidate, no NW-021V2 protocol, candidate freeze, or seeds 72–81 assignment is prepared here. Their prior generation/use status is **NOT VERIFIED**; no seeds 72–81 were generated, inspected or evaluated during NW-021VR. Owner approval is required to accept the corrected development selection as the proposed candidate (or direct a new development decision) before freezing a fresh validation protocol. NW-021V remains FAIL and is not confirmation for the corrected candidate. Public benchmark/model requirements remain mandatory.

The corrected replay's `primary_results.json`, selected candidate, every simulation/fixture/scenario output and artifact manifest are versioned separately. Its corrected candidate file SHA-256 is `275612d04bc140bc1d46fbe3cf592b057d37b40bf0d1aac32aef15477880925f`; corrected primary results SHA-256 is `57a12fb5bd2a6e6545c41c8ed6b44bfe5be12dab9272f23496cb6056f69f366e`; corrected artifact manifest SHA-256 is `3ed2e70f8014878c60f9c05f8bcfd1c98094b301d9e5b8ff2def3c21e1c652a2`. The replay wrapper and correction manifest record the isolation method and candidate comparison.

Final NW-021VR verification: all 7 original NW-021, 11 historical NW-021A, 16 NW-021V, and 12 corrected NW-021A manifest entries matched their files or canonical scenario-manifest digest. Focused evaluation-isolation tests passed **11/11**; the permutation/replay test includes the corrected selected candidate. `scripts/verify.sh` passed (exit 0) against guarded isolated PostgreSQL `nirwaste_nw016r_verify_nw018_20261213_a1`: **161 backend tests**, **3 frontend smoke tests**, Pyright **0 diagnostics**, Alembic head `1eac8a05914a`, Ruff, formatting, locked dependencies, backend build, frontend lint/format/typecheck/build passed. Read-only development verification remained database `nirwaste`, Alembic head `1eac8a05914a`, `nw002_probe=16016`. `git diff --check` passed. No validation seeds 72–81 were generated or inspected.

### NW-021V2 frozen protocol (2026-12-22)

Owner accepted the corrected NW-021A candidate as the sole experimental arm for a fresh independent synthetic validation. This does not authorize production integration. NW-021V remains FAIL, and all previous NW-021, NW-021A and NW-021V artifacts and outcomes remain historical evidence.

#### Holdout eligibility review

Before any NW-021V2 scenario generation, repository text was searched for exact seed-72 through seed-81 identifiers; no matches or NW-021V2 artifact directory were found. Available `main` and `origin/main` refer to one Git commit. The measured result-artifact seed sets were NW-021 42–51, NW-021A 52–61, and NW-021V 62–71. This supports repository-local eligibility only; removed local files and external experiments cannot be ruled out. No V2 seed scenario or outcome was generated or inspected during preflight. The artifact freeze records this scope limit.

#### Frozen design

The methodology is the owner-approved NW-021P v1.1.0 protocol (base hash `824a73b647d4f4b5a253bfd6ebc02d09e6e58473d1cd4a1d2fdb8c87783bcbdd`). V2 assigns normal-control seeds **72–75** and expiry-risk seeds **76–81**. Risk profiles are preassigned: 76–77 demand spike; 78–79 demand decrease with short shelf life; 80 supplier pack/MOQ; 81 constrained budget with confirmed inbound. The ten scenarios use the existing generator and parameter ranges, with the frozen v1.1.0 validation stream namespace and seed-separated deterministic streams.

Exactly three unchanged policy arms are compared: `baseline-v1.0`, `nirwaste-v1.0`, and `FACTORIAL:daily_seasonal_naive_lag_7-lead-review-current-objective-stock-guard-priority-budget`. The candidate configuration SHA-256 is `04658a749e775a773e2617af2eeff2bdae6181279d7c9b11f360b882f400ff30`. Its parameters are seasonal-naive lag 7, lead-time planning horizon enabled, current objective, terminal stock guard enabled, and shared-marginal allocation disabled. The provisional forecast model is not selected for production.

The harness hashes canonical scenario inputs before and after each policy run and deep-copies mutable opening `StockLot` and confirmed `PendingOrder` inputs. Development-only preflight checks standalone, paired, repeated and all six policy-order permutations; mass balance, budget conservation and temporal cutoffs; and all eight deterministic fixtures plus the COV oracle. Validation runs exactly 30 policy/seed combinations. Repeated deterministic replay uses the same frozen scenarios and requires identical result artifact hashes. An integrity failure is preserved as FAIL; the same holdout is never repaired and presented as independent evidence.

The acceptance gates remain unchanged: candidate pooled risk-stratum expiry waste must be strictly below baseline; fulfillment degradation must be no greater than 1.00 percentage point; critical invariant violations must equal zero; all 30 runs and all eight fixtures plus COV must pass. Zero-baseline waste is UNDEFINED and cannot satisfy the strict-waste gate. Report normal-four, risk-six, all-ten, every seed and item, plus commitment/received/waste cost, physical/usable terminal stock and outstanding inbound. Synthetic results are not evidence of observed restaurant performance. NW-005/NW-011 public benchmark and applicable-model selection requirements remain mandatory.

The configuration, source/test implementation hashes, selected candidate, preflight result and seed eligibility review are frozen in ignored `data/processed/policy-evaluation/nw021v2-v1.2.0/` before scenario generation. Canonical protocol and freeze-manifest hashes are in `config.json` and `freeze_manifest.json` there. A separate NW-021V2 results section is appended only after the holdout execution; it does not alter this frozen protocol section.
### NW-021V2 validation results

The NW-021V2 freeze was verified before generation: protocol configuration SHA-256 `5ad98c8eac8f22c3157c47dff684c9f8de8bab79aa8b86775541d3b1807db8f9`; freeze manifest SHA-256 `971ede710a5e5f75b5cd04b848a6ec559a0da797f8aea710a758303522cd9d06`; corrected candidate configuration SHA-256 `04658a749e775a773e2617af2eeff2bdae6181279d7c9b11f360b882f400ff30`. Candidate policy parameters and historical evidence hashes are frozen in the configuration. The development-only preflight passed 30 runs on seeds 52–61, all eight deterministic fixtures and COV, and standalone/paired/all-order permutation equivalence. It generated no holdout inputs.

After freeze verification, seeds 72–81 were generated once and evaluated against exactly the three frozen arms. **30/30 primary simulations completed**; 150 per-seed-item rows and 27,000 daily rows were recorded. The same saved scenarios were replayed for determinism; all seven simulation output hashes matched. The 60-call input-isolation trace (30 primary plus 30 repeat) reports unchanged canonical inputs and isolated mutable opening batches and inbound objects for every call. No validation execution error occurred. Validation integrity is **INTACT**; the policy acceptance result is **FAIL** because the strict expiry-waste gate failed.

#### Pooled results

| Policy | Pool | Fulfillment | Δ vs baseline (pp) | Expiry waste (kg) | Commitment cost (IDR) | Received cost (IDR) | Waste cost (IDR) | Ending physical / usable (kg) | Outstanding inbound (kg) | Critical violations |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline | Risk six | 63.987764% | 0.000000 | 30.752 | 176,435,000 | 176,744,000 | 630,740 | 113.653 / 113.653 | 178 | 0 |
| Baseline | Normal four | 62.189129% | 0.000000 | 0 | 119,500,000 | 119,125,000 | 0 | 46.979 / 46.979 | 141 | 0 |
| Baseline | All ten | 63.271645% | 0.000000 | 30.752 | 295,935,000 | 295,869,000 | 630,740 | 160.632 / 160.632 | 319 | 0 |
| Current NIRWASTE | Risk six | 62.368845% | -1.618919 | 140.009 | 176,307,000 | 175,540,000 | 2,913,922 | 404.077 / 404.077 | 185 | 0 |
| Current NIRWASTE | Normal four | 60.494203% | -1.694926 | 0.620 | 118,155,000 | 116,980,000 | 12,400 | 226.979 / 226.979 | 152 | 0 |
| Current NIRWASTE | All ten | 61.622465% | -1.649181 | 140.629 | 294,462,000 | 292,520,000 | 2,926,322 | 631.056 / 631.056 | 337 | 0 |
| Corrected candidate | Risk six | 63.818028% | -0.169737 | 32.277 | 175,727,000 | 176,320,000 | 711,240 | 68.195 / 68.195 | 169 | 0 |
| Corrected candidate | Normal four | 62.078307% | -0.110822 | 0 | 119,425,000 | 119,275,000 | 0 | 21.700 / 21.700 | 136 | 0 |
| Corrected candidate | All ten | 63.125365% | -0.146280 | 32.277 | 295,152,000 | 295,595,000 | 711,240 | 89.895 / 89.895 | 305 | 0 |

The candidate met the fulfillment and zero-invariant gates in all three pools, but risk-six waste was **1.525 kg higher** than baseline (32.277 versus 30.752 kg), so it did not meet the strict lower-waste requirement. In the normal-four pool both candidate and baseline waste were zero; relative reduction is **UNDEFINED**, and the normal pool is not used to override the risk gate.

#### Candidate per-seed results

| Seed | Profile | Fulfillment | Δ vs baseline (pp) | Expiry waste (kg) | Critical violations |
|---:|---|---:|---:|---:|---:|
| 72 | Normal control | 63.205965% | -0.302267 | 0 | 0 |
| 73 | Normal control | 62.994579% | +0.350944 | 0 | 0 |
| 74 | Normal control | 61.320621% | -0.079043 | 0 | 0 |
| 75 | Normal control | 60.863206% | -0.409114 | 0 | 0 |
| 76 | Demand spike | 60.907240% | -0.092805 | 15.250 | 0 |
| 77 | Demand spike | 63.088076% | +0.279197 | 0 | 0 |
| 78 | Demand decrease / short shelf | 61.270846% | -0.538897 | 0 | 0 |
| 79 | Demand decrease / short shelf | 63.065979% | +0.589001 | 2.628 | 0 |
| 80 | Supplier pack / MOQ | 71.990174% | -1.766590 | 4.095 | 0 |
| 81 | Constrained budget / confirmed inbound | 62.509328% | +0.548908 | 10.304 | 0 |

Complete 30-row per-seed controls/candidate results, all 150 per-seed-item results, all daily outcomes, scenario manifests, isolation trace and output manifest are preserved under the versioned artifact directory. The report files are `per_seed_policy_results.csv`, `per_seed_item_results.csv`, `pooled_policy_results.csv`, `pooled_item_results.csv`, `daily_outcomes.csv`, `scenario_manifests.json`, `input_isolation_trace.json`, and `artifact_manifest.json`. The artifact-manifest file SHA-256 is `a407509a36954f2ec40b84a2fb8637012b7ea7350baee5d4e8bf23b0265a6726`; all 16 manifest entries were verified. The primary-results SHA-256 is recorded in the manifest.

Development-to-validation comparison on the risk pool: development baseline fulfillment 58.928133% and candidate 58.772469% (candidate delta -0.155664 pp), with baseline/candidate waste 26.018/20.018 kg. Validation baseline/candidate fulfillment was 63.987764%/63.818028% (delta -0.169737 pp), with waste 30.752/32.277 kg. The candidate delta generalized within 0.014073 pp, while its waste result reversed from 6.000 kg below baseline in development to 1.525 kg above baseline in validation. This synthetic result is an independent **FAIL**, not observed restaurant performance. No tuning or replacement seed was performed. The public benchmark and final applicable-model requirements remain outstanding.

Final verification: focused NW-021V2 tests **4 passed**. `scripts/verify.sh` passed (exit 0) against guarded isolated PostgreSQL `nirwaste_nw016r_verify_nw018_20261213_a1`: **165 backend tests**, **3 frontend smoke tests**, Pyright **0 diagnostics**, Ruff/format, locked dependencies, backend build, frontend lint/format/typecheck/build all passed. Read-only development check remained database `nirwaste`, Alembic head `1eac8a05914a`, `nw002_probe=16016`. `git diff --check` passed. No production policy, database schema, or credentials were changed.

### NW-021D procurement policy decision review (2026-12-22; diagnostic only; Option A owner-approved 2026-12-24)

This section consolidates existing NW-021 evidence. It does not modify, supersede, or relabel any earlier protocol, run, artifact, manifest, or acceptance outcome. In particular, **NW-021 v1.0 remains FAIL**; NW-021A's original development results and the separately corrected replay remain distinct; NW-021V's invalid first execution, corrected descriptive replay, and overall FAIL due to compromised holdout integrity remain preserved. NW-021V2 is recorded in three separate dimensions: **validation integrity PASS; numeric policy acceptance FAIL; production promotion NOT AUTHORIZED**. Seeds 72–81 are exposed diagnostic evidence from this point onward and must never again be described as untouched validation data. No new scenarios or simulations were generated for this review.

#### Bounded diagnosis from NW-021V2 artifacts

The pooled risk-six comparison shows that the current NIRWASTE policy is not established as a waste-reducing policy relative to baseline. Current NIRWASTE recorded 140.009 kg expiry waste versus baseline 30.752 kg, with 62.368845% versus 63.987764% fulfillment. The frozen corrected candidate recorded 32.277 kg and 63.818028% fulfillment. Its fulfillment degradation was within the one-point limit (-0.169737 percentage points), and critical invariant violations remained zero, but its waste was 1.525 kg above baseline; therefore the strict lower-waste requirement failed. Normal-pool baseline waste is zero, so relative reduction remains **UNDEFINED**. These are synthetic results, not measured restaurant outcomes.

Risk-pool item contributions (kg; pooled across seeds 76–81) localize the waste difference:

| Item | Baseline expiry | Current NIRWASTE expiry | Corrected candidate expiry | Baseline unmet | Current NIRWASTE unmet | Candidate unmet |
|---|---:|---:|---:|---:|---:|---:|
| Rice | 0 | 0 | 0 | 0.853 | 0 | 51.772 |
| Chicken | 0.628 | 4.628 | 2.628 | 960.495 | 943.383 | 979.644 |
| Vegetables | 30.124 | 134.402 | 29.649 | 1,003.384 | 1,160.981 | 940.210 |
| Eggs | 0 | 0 | 0 | 1,164.755 | 1,159.501 | 1,176.147 |
| Milk | 0 | 0.979 | 0 | 937.297 | 985.740 | 938.179 |

Vegetables account for nearly all pooled expiry in all three arms. The candidate lowers vegetable expiry by 0.475 kg against baseline, but adds 2.000 kg of chicken expiry, which reverses the pooled result. Unmet demand remains concentrated in chicken, vegetables, eggs, and milk; pooled fulfillment therefore hides material item differences. The current policy's 134.402 kg vegetable expiry is the largest observed synthetic concern, but this comparison changes multiple policy/forecast settings and does not isolate one cause.

Three preassigned scenarios illustrate the tradeoffs; these seeds are diagnostic only:

| Seed / profile | Existing input conditions | Baseline result | Current NIRWASTE result | Corrected candidate result |
|---|---|---|---|---|
| 76 / demand spike | Rp500,000 daily budget; five supplier terms with 1–2 day leads; vegetable pack/MOQ 1 kg, 4-day shelf life; evaluation opening vegetables 21.720 kg, expiry 2026-05-02; no confirmed inbound. | 61.000044% fulfillment, 15.250 kg expiry (vegetables), 739.617 kg unmet. | 59.719972%, 15.250 kg expiry (vegetables), 763.893 kg unmet. | 60.907240%, 15.250 kg expiry (vegetables), 741.377 kg unmet. |
| 80 / supplier pack and MOQ | Rp500,000 daily budget; chicken lead 3 days, pack 4 kg, MOQ 12 kg, shelf life 6 days; vegetables lead 1 day, pack 2 kg, MOQ 4 kg, shelf life 3 days; evaluation opening vegetables 6 kg, expiry 2026-05-03; no confirmed inbound. | 73.756764%, 4.570 kg vegetable expiry, 500.089 kg unmet. | 71.193152%, 105.522 kg expiry (104.543 vegetables, 0.979 milk), 548.941 kg unmet. | 71.990174%, 4.095 kg vegetable expiry, 533.753 kg unmet. |
| 81 / constrained budget and confirmed inbound | Rp500,000 daily budget; vegetables have 1-day lead, 1 kg pack/MOQ and 2-day shelf life; eggs have confirmed inbound of 2 kg, arrival 2026-05-04, expiry 2026-05-11; evaluation opening vegetables 15.240 kg, expiry 2026-05-02. | 61.960420%, 10.304 kg vegetable expiry, 714.696 kg unmet. | 60.171214%, 14.609 kg vegetable expiry, 748.312 kg unmet. | 62.509328%, 10.304 kg vegetable expiry, 704.383 kg unmet. |

Across these three runs, recorded critical invariant violations were zero. For seed 80, the current policy's added vegetable volume aligns with the large expiry increase, while the candidate's pack-constrained orders still leave 4.095 kg expiry and greater unmet demand than baseline. For seed 81, the candidate improves pooled fulfillment and unmet demand against baseline while retaining the same 10.304 kg vegetable expiry; the confirmed 2 kg egg inbound is separate from new orders. Daily files retain forecast method, horizon, trailing-mean evidence, order quantities, receipts, and inventory transitions. They show the baseline `trailing_7_day_mean_order_up_to` at seven days, current NIRWASTE `last_observation_naive` at seven days, and candidate `daily_seasonal_naive_lag_7` with per-item horizons of 2–5 days in these cases. Persisted synthetic forecast evidence is not actual demand and does not establish public benchmark accuracy.

#### Findings and confidence

- **Confirmed implementation defect, corrected in evaluation harness:** mutable opening `StockLot` inputs were shared and mutated across policy arms. NW-021 v1.0 did not pass these opening lots and its historical FAIL is unaffected. NW-021A did pass the shared object, so its historical arm ordering and selection could be affected; the corrected full development replay is stored separately and selected a different candidate. The defect was fixed at the harness boundary and NW-021VR regression evidence records isolation, input fingerprints and order-permutation checks. NW-021V's first attempt is retained as invalid; its exposed results are not independent validation. V2 used the corrected harness and passed its recorded integrity checks.
- **Confirmed policy limitation:** V2 candidate's strict pooled risk-waste gate fails despite passing the fulfillment tolerance and zero-invariant gate. Current NIRWASTE has substantially more pooled risk expiry than the baseline in this synthetic validation. Item-level outcomes show vegetable waste and low service in multiple items, with supplier MOQ/pack, short shelf life, lead time, budget and fixed priority affecting feasible choices.
- **Objective assessment:** the approved procurement contract lexicographically minimizes projected unmet demand before projected expiry waste. Thus, by definition, expiry is subordinate when those objectives conflict. Existing comparisons are consistent with a service-first objective failing to contain expiry in some synthetic cases, especially current-policy seed 80. They do **not** prove that the objective alone caused observed outcomes or that it systematically underweights expiry across operational settings: candidate comparisons also vary forecast method/horizon, stock guard and allocation behavior, and no objective-only causal result establishes that claim. This remains a research question, not an implementation defect finding.
- **Not demonstrated:** no artifact in this bounded review confirms a new accounting, unit, budget, supplier-constraint, or persistence defect. Zero recorded invariant violations are evidence for the checks exercised, not a general correctness or safety guarantee.

#### Product and research readiness

| Dimension | Evidence-based status |
|---|---|
| Functional implementation | NW-001–NW-020 implementation evidence exists; core inventory, inbound, forecasting, risk, procurement, proposal, and local UI workflows have recorded tests. NW-020's live Gemini/browser acceptance passed on 2026-12-24 against isolated synthetic operational data; this is functional evidence, not policy-efficacy or real-world performance evidence. |
| Security and data integrity | Existing authorization, CSRF, transaction, idempotency, migration and invariant tests are documented as passing at their respective gates. This is bounded test evidence and does not close outstanding operational acceptance. |
| Forecasting accuracy | Synthetic mechanics remain provisional. FreshRetailNet retail forecast comparison is complete; accuracy for restaurant ingredient demand and final applicable operational model selection remain outstanding. |
| Procurement policy efficacy | Not established. NW-021 and NW-021V2 remain numeric FAIL; the current policy is not proven to reduce waste relative to baseline. |
| Agent reliability | NW-016 has live tool/proposal evidence. NW-020's successful live run, pending proposal review, and exact same-key browser recovery passed on 2026-12-24. NW-022 still owns saved screenshot export and the separately tracked NW-018 supplier lifecycle check. |
| Public benchmark evidence | NW-005 rights review, official acquisition and profile completed; NW-011 retail forecast comparison and one-time official score are complete. Local ingredient-demand applicability and operational model integration remain unproven. |
| Production readiness | Not established or authorized. Policy candidate promotion is explicitly NOT AUTHORIZED; operational model applicability, downstream reruns, full acceptance, and NW-022/NW-023 gates remain outstanding. |

#### Owner decision record

The owner approved **A — retain the existing production configuration and defer experimental candidate promotion** on 2026-12-24. This is the smallest defensible response to the failed strict-waste gate and leaves the deployed behavior unchanged while evidence is incomplete. It is not a claim that the current configuration meets the waste-reduction requirement. Options B and C remain unapproved.

| Option | Decision and evidence | Implications |
|---|---|---|
| A. Retain current configuration; defer promotion | **Owner-approved 2026-12-24.** Preserves existing behavior; neither candidate nor baseline is promoted based on V2. V2 remains a numeric FAIL and the current policy is not proven better than baseline. | No policy implementation change. Keep NW-021I blocked; complete required public benchmark/model work and broader acceptance separately. |
| B. Consider baseline as a conservative operational policy | Possible only after explicit owner approval, contract review, integration/security tests, and satisfaction or formal disposition of applicable acceptance requirements. V2's baseline is a comparison control, not an approved operational replacement. | Requires an explicit policy/default decision and verification of API/UI/agent behavior, constraints, stale evidence and downstream evaluations. No change is authorized here. |
| C. Separate procurement-objective research phase | Possible as a separately approved research task, preferably after NW-005/NW-011 public forecasting benchmarking. Existing artifacts suggest a service-first objective can coincide with expiry, but do not isolate its causal effect. | Freeze a new objective-only design and protocol before any experiment. Preserve all current thresholds and exposed-seed restrictions; do not tune against seeds 72–81 as holdout data. |

#### Remaining blockers and dependencies

| Gate | Status and consequence |
|---|---|
| NW-005 | Complete under NW-005R for the conditionally approved FreshRetailNet-50K replacement: source rights reviewed, pinned official files acquired and profiled. M5 remains unacquired because access and applicable terms were not established. |
| NW-011 | Complete for the approved FreshRetailNet retail sales benchmark. The train-selected method is not thereby approved as the operational ingredient-demand model. |
| NW-020 | Complete for its agent/overview acceptance as of 2026-12-24. NW-022 still owns screenshot export and the separately tracked NW-018 supplier lifecycle evidence; these do not alter the NW-021 policy decision. |
| NW-021I | Not authorized / blocked: production policy integration must wait for owner disposition, applicable public model selection, contract review and integration acceptance. No candidate promotion follows from synthetic V2. |
| NW-022 | NW-020 agent/overview acceptance is complete. NW-022 remains blocked by NW-021I and its other existing gates; it still requires full acceptance, reruns affected by public model/policy disposition, end-to-end and visual evidence. NW-011 retail benchmarking is complete but does not select a production ingredient-demand model. |
| NW-023 | Blocked on NW-022; release-candidate and rollback/reproducibility requirements remain outstanding. |

NW-022P is a separate pre-acceptance/demo-readiness review and does not close or replace NW-022. On 2026-12-25, the owner approved keeping `last_observation_naive` / `baseline-v1` as the current provisional operational forecasting default; no candidate forecasting method or experimental procurement policy is promoted. The 87 focused PostgreSQL workflow/security tests passed. Browser review of implemented routes and selected 390×844 views, coverage limits, a repeatable synthetic demonstration outline, and outstanding screenshots/accessibility checks are recorded in TESTING_STRATEGY.md. This evidence is limited to the reviewed routes, data, tests and viewports; it does not establish full acceptance, production readiness, or real-world waste-reduction efficacy.

All original policy acceptance thresholds remain unchanged: at most one percentage point fulfillment degradation, strictly lower pooled expiry waste on the designated expiry-risk evaluation, zero critical invariant violations, and all required stress-fixture checks. Historical NW-021 FAIL outcomes remain unchanged. NW-005/NW-011 public benchmark work is complete; operational applicability and downstream policy gates remain separate. The V2 artifact directory and manifests remain the source for historical results.

### NW-011 FreshRetailNet public forecast protocol freeze

The owner-approved NW-011 dataset-specific protocol is frozen before forecasting experiments. Canonical configuration SHA-256: `000b356d27b5eacacd65c468104c1d006b8ec82646e734d289965d43e433a229`. Protocol version: `freshretailnet-observed-sales-v1.0.0`; dataset revision: `c374e85975c82816c495acfa904cc55ab14a47d3`; acquisition manifest SHA-256: `5a3d6b69ac00251ed7fc33d1fd3a0ce2807418ede43cf21394f526f108c06189`.

Use all 50,000 complete `(city_id, store_id, product_id)` series, no exclusions, and observed globally normalized `sale_amount` only. Forecast dates use the frozen four expanding origins 2024-05-30, 2024-06-06, 2024-06-13 and 2024-06-20. Each origin receives only observations strictly before the forecast date. The first three blocks score seven dates each; the final block scores the six remaining training dates through 2024-06-25. Compare last-observation naive, daily seasonal naive lag 7, and recursive trailing seven-day mean at horizons 1–7. Any missing, duplicate, invalid or incomplete required series/date aborts the run; zero sales remain observed zeros and are never imputed. Stockout labels are excluded from forecast inputs and used only for post-forecast descriptive stratification.

Candidate selection is train-only, ordered by lowest micro-pooled MAE, then lowest micro-pooled WAPE on an exact MAE tie, then the frozen simplicity order last observation, seasonal naive, trailing mean on an exact metric tie. WAPE is undefined when summed actual sales are zero. Report per-series, per-horizon, pooled and stockout/non-stockout diagnostics; no retail result is interpreted as restaurant ingredient demand or kg. After recording the selected candidate's exact configuration hash, score all three frozen methods once on the official 2024-06-26–2024-07-02 partition. Official outcomes are final reporting only and cannot tune or replace the candidate. Existing procurement acceptance thresholds and all historical NW-021 FAIL outcomes are unaffected.

#### NW-011 train-only validation and candidate freeze

The train-only validation was executed twice with the frozen protocol and identical outputs. It retained 50,000 series, scored 1,350,000 paired forecast/actual observations across the four cutoffs, and selected `trailing_7_day_mean` (existing `baseline-v1`). Candidate configuration SHA-256: `2905fc71a1bb1e1e61d7a30da127264aef099fd949e0a20bdde7f0c0d33bd398`. Pooled validation MAE: 0.3887168882097357033947443176 normalized sales units; WAPE: 35.63751840031482026629050577%. The candidate changes no production default. The official evaluation labels had not been parsed at this point.

Validation artifact hashes: protocol `160f05a419913656f83a403c867c1d09164c7810d5cd8a10b1ba5325c33cbc3d`; candidate `9dd2f68ba77f1edf468348c708b2bbcd8e689f64bbe7eed7f97fbf8a504a48fe`; pooled metrics `b421a6bcb8771552bfb4222f1fb368257ae73eb23affc0de93060d250fd22af7`; per-series metrics `7824d05345e8e05d96692d005b2d7d800f56c735895dfe88ccd8b2bb8ae843bc`; validation artifact manifest `0a0617a7cae880ad8658942f947bc42e3260ece5a032c8252aea17c0931bcb1e`. Raw/processed files remain ignored outside Git.

#### NW-011 benchmark measurements (2026-12-24)

The frozen protocol was executed on all training series and the official partition once after candidate freeze. MAE is in globally normalized retail-sales units; WAPE is percent. Validation uses 1,350,000 paired points; official evaluation uses 350,000. Exact per-series, per-horizon, pooled and stockout-stratum records are in ignored `data/processed/public-forecast-benchmark/c374e85975c82816c495acfa904cc55ab14a47d3/`.

| Method | Train-only validation MAE | Train-only validation WAPE | Official eval MAE | Official eval WAPE |
|---|---:|---:|---:|---:|
| Last observation naive | 0.4588894481 | 42.0709304% | 0.5116443257 | 42.8853000% |
| Daily seasonal naive, lag 7 | 0.4614169711 | 42.3026534% | 0.4990708057 | 41.8314055% |
| Recursive trailing 7-day mean | **0.3887168882** | **35.6375184%** | **0.4299361201** | **36.0366344%** |

The train-only rule selected the trailing mean. It also had the lowest official MAE and WAPE, but official results are descriptive final reporting only; they did not alter selection. Validation-to-official candidate differences were MAE +0.0412192319 and WAPE +0.3991160 percentage points. These are fresh-retail normalized sales results only and do not establish restaurant or ingredient-demand performance.

Official per-horizon pooled results (MAE / WAPE):

| Horizon | Last observation | Seasonal naive | Trailing 7-day mean |
|---:|---:|---:|---:|
| 1 | 0.456108 / 41.4817% | 0.448743 / 40.8119% | 0.372631 / 33.8897% |
| 2 | 0.469687 / 42.3809% | 0.460676 / 41.5678% | 0.380212 / 34.3074% |
| 3 | 0.458711 / 41.3544% | 0.473751 / 42.7103% | 0.389125 / 35.0810% |
| 4 | 0.555719 / 40.8787% | 0.546428 / 40.1952% | 0.457210 / 33.6324% |
| 5 | 0.641213 / 42.1782% | 0.585965 / 38.5440% | 0.559095 / 36.7765% |
| 6 | 0.492339 / 46.7580% | 0.470200 / 44.6553% | 0.410382 / 38.9744% |
| 7 | 0.507733 / 46.0854% | 0.507733 / 46.0854% | 0.440898 / 40.0190% |

Stockout labels are diagnostic strata only. In validation, 557,984 points were stockout-labelled and 792,016 were not; candidate stratum MAE/WAPE were 0.421817/37.5462% and 0.365397/34.2226%, respectively. Officially, 143,438 were stockout-labelled and 206,562 were not; candidate stratum MAE/WAPE were 0.468917/41.5119% and 0.402867/32.5650%. The status is observed after prediction and never used as an input. Macro per-series means and each series/horizon record are available in `validation_series_metrics.csv.gz` and `official_eval_series_metrics.csv.gz`; WAPE is undefined for a series with zero actual total (61 official series; none in validation).

A first official-run preflight stopped before metric rows because two DuckDB queries shared one cursor. The header-only failed output and sanitized attempt record are preserved as `official_eval_preflight_failure_series_metrics.csv.gz` and `official_eval_attempt_01.json`. The cursor isolation regression passed before the successful score. No partial official scores were included. The successful official result and validation files have SHA-256 values in `artifact_manifest.json` (manifest SHA-256 `d1771c42b0e5193b4fa4eab057b6326e3afa6c69388605debfc655dae0cf44a8`). The official eval structural profile confirmed 350,000 rows, 50,000 series, seven dates, no nulls, no duplicate series/date keys, and no malformed 24-hour arrays.

### NW-011I operational applicability diagnostic (previously exposed synthetic evidence)

This is descriptive only. It reuses the ten already exposed NW-021A development scenarios (seeds 52–61) and the existing `nirwaste-v1.0` arm versus its isolated `ISOLATED:F2` ablation, which changes only the forecast method from last-observation to trailing seven-day mean. No new scenario, holdout, or policy simulation was generated, and this does not alter any NW-021 or NW-021V2 acceptance result.

For rolling forecast accuracy, every day in the 60-day evaluation period is an origin; only history strictly before the cutoff is passed to each method, and available actuals within the next seven days are scored. Later origins may use prior actuals only after those days have passed. Over 19,950 paired observations, last observation had MAE 2.0300325313 and WAPE 32.4725802%; trailing seven-day mean had MAE 1.5333974707 and WAPE 24.5283618%. These are simulated kg target mechanics for exposed seeds, not independent validation.

| Existing paired arm | Fulfillment | Expiry waste | Commitments | Received cost | Waste cost | Terminal physical / usable | Outstanding inbound | Critical violations |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Current last-observation default | 59.027803% | 22.018 kg | Rp280,129,000 | Rp278,944,000 | Rp431,058 | 601.565 / 601.565 kg | 320 kg | 0 |
| Isolated trailing-mean ablation | 59.539935% | 58.997 kg | Rp281,960,000 | Rp281,520,000 | Rp1,170,638 | 559.927 / 559.927 kg | 319 kg | 0 |
| Selected minus current | +0.512133 pp | +36.979 kg | +Rp1,831,000 | +Rp2,576,000 | +Rp739,580 | −41.638 / −41.638 kg | −1 kg | 0 |

This previously exposed diagnostic shows better simulated forecast accuracy and fulfillment alongside higher expiry waste and waste cost. It does not satisfy or overturn procurement acceptance, establish real restaurant performance, or authorize a production change. Original NW-021 FAIL and NW-021V2 validation-integrity/numeric FAIL outcomes are preserved.

The reproducible diagnostic and its input checksums are in ignored `data/processed/forecast-integration-review/nw011i-v1/`; it verifies the NW-021A artifact manifest and each existing scenario file before computing. The isolated test-only service integration verifies model identity/version, forecast retrieval, risk/FEFO evidence, budget/supplier bounds, proposal linkage, idempotent replay, and zero decision records. Production defaults remain unchanged.


NW-011I diagnostic artifact identity: `diagnose.py` SHA-256 `2e43f6c009067350e00304e217d7777fab3e7dfa4d3eba00539890c4fd5e8cab`; `diagnostic_results.json` SHA-256 `9544fd80237f588262096a400b9294cc659f5c53bbd7e399bb9b507e426f3d4b`; `artifact_manifest.json` SHA-256 `80d7f3df398cb4c32081d5f630ffc309d5aab5d34812556c219faf62ebc2939c`. Each metric is diagnostic-only from already exposed seed 52–61 evidence.

**Owner-approved operational forecasting default (2026-12-25).** Keep `last_observation_naive` / `baseline-v1` as the current provisional operational default. Do not promote the public retail benchmark candidate `trailing_7_day_mean` or any experimental procurement policy. NW-011's FreshRetailNet results remain the unchanged normalized retail-sales benchmark; they do not establish restaurant ingredient-demand accuracy. The NW-021 and NW-021V2 policy numeric acceptance outcomes remain **FAIL**, with NW-021V2 validation integrity **PASS** and production promotion **NOT AUTHORIZED**. The corrected NW-021A evidence remains the relevant development comparison; mutation-affected historical NW-021A output is not used to reinterpret the corrected diagnostic. No experiment, threshold, artifact, or production setting changed for this decision.
