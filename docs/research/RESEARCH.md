# NIRWASTE — Research and Problem Validation

Version: 0.1.0 | Status: Draft | Date: 2026-12-11

## Scope
NIRWASTE targets avoidable food waste associated with procurement and perishable inventory in a single food-service location. This is a proposed product scope, not a validated customer requirement.

## Evidence
- Bappenas (2021), *Food Loss and Waste di Indonesia*: estimated 23–48 million tonnes of annual food loss and waste and IDR 213–551 trillion annual economic losses across the supply chain during 2000–2019. These figures are not restaurant-only statistics. https://lcdi-indonesia.id/wp-content/uploads/2021/06/Report-Kajian-FLW-FINAL-4.pdf
- UNEP (2024), *Food Waste Index Report*: approximately 1.05 billion tonnes of consumer-facing food waste in 2022, including 290 million tonnes in food service. https://wedocs.unep.org/handle/20.500.11822/45230
- Rodrigues et al. (2024), *Machine learning models for short-term demand forecasting in food catering services*, Journal of Cleaner Production 435, 140265. Case-study forecasts suggested 14–52% fewer wasted meals and 3–16% less unmet demand. The underlying data are confidential. These are not NIRWASTE results. https://doi.org/10.1016/j.jclepro.2023.140265
- Malefors et al. (2021), *Potential for using guest attendance forecasting in Swedish public catering to reduce overcatering*, Sustainable Production and Consumption 25, 162–172. The study tested conventional and complex forecasting methods in 21 school kitchens; simple methods performed best in some cases. https://doi.org/10.1016/j.spc.2020.08.008

## Product hypotheses
H1: Forecast-informed procurement can reduce simulated expiry waste relative to a defined baseline without unacceptable deterioration in demand fulfillment.
H2: Batch-level expiry-aware allocation can identify actionable risks missed by aggregate stock counts.
H3: A tool-grounded agent can explain and propose feasible procurement decisions without inventing numeric outputs or bypassing human approval.

## Evaluation direction
Compare seasonal-naive and moving-average forecasting against one justified ML candidate using chronological held-out periods. Compare procurement policies under identical exogenous demand, initial inventory, supplier constraints and random draws. Report waste mass, unmet demand, purchase cost and terminal stock jointly. Distinguish simulated outcomes from measured operational outcomes. Test agent calculations against deterministic tools and authorization constraints.

## Outstanding validation
Interview food-service operators; verify inventory practices, data availability and willingness to adopt. Review competition requirements and competing products. No field study or model training has been completed. The public FreshRetailNet-50K source was profiled under NW-005R, but this profile is not evidence of restaurant demand or local effectiveness. Literature supports feasibility, not a claim of novelty or local effectiveness. The Bappenas text was accessible but the web PDF screenshot request failed.

## NW-005 public benchmark rights review (2026-12-24)

The official M5 data and rules pages were checked, but returned no readable terms in the unauthenticated review environment. Kaggle's competition guide states that rules must be accepted before data download. The local environment had no Kaggle CLI, recognized Kaggle credential variables, standard API token file, or M5 raw-data directory. No authentication or download was attempted. M5 research use, processing, retention, and redistribution permissions for this project therefore remain unverified. Its daily Walmart item/store sales make it a useful proxy forecasting benchmark, but not restaurant consumption, latent demand, or Indonesian ingredient demand. The source and owner prerequisites are recorded in `DATASET_VALIDATION.md`.

Three alternatives were checked without downloading data. [FreshRetailNet-50K's dataset card](https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K) identifies CC BY 4.0 and a fresh-retail forecasting purpose, making it the strongest rights-transparent candidate for a future owner-approved benchmark; however, it has 90-day store-product series, normalized retail sales, and stockout annotations, and cannot represent local restaurant ingredient demand. The [Mendeley Italian pasta series](https://data.mendeley.com/datasets/s8dgbs3rng/1) offers five years of daily SKU sales but its source landing page displays CC BY-NC 3.0, so use is not cleared for this product context. The [Genpact challenge](https://www.analyticsvidhya.com/datahack/contest/genpact-machine-learning-hackathon-1/) has food-service relevance, but the original page requires registration and the reviewed page did not establish a dataset license or project-use permission; its weekly target also differs from the current daily benchmark. The [Finland school food-waste series](https://zenodo.org/records/20825233) is supporting outcome data, not a demand forecast target.

At the end of the initial eligibility review, before the NW-005R owner decision, no alternative had been substituted for M5. No local dataset profile, model accuracy result, or final forecasting model selection existed at that point; the subsequent NW-005R acquisition and current NW-011 status are recorded below.

## NW-005R resolution (2026-12-24)

The owner conditionally approved FreshRetailNet-50K as the replacement if rights, acquisition, profile, and benchmark fit passed. The pinned Hugging Face card declares CC BY 4.0 and commercial/non-commercial use; the exact source revision, dataset README snapshot, attribution obligations, acquired files, hashes, and actual profile are recorded in `docs/research/DATASET_VALIDATION.md` and the ignored local manifest. M5 remains unacquired because authenticated access and applicable project permissions were not established. The FreshRetailNet profile confirms a daily retail-sales benchmark with a seven-day official evaluation split, but its globally normalized values and stockout annotations do not establish restaurant ingredient demand or local food-service performance. All prior synthetic policy experiment artifacts and NW-021/NW-021V2 outcomes, including FAIL outcomes, remain unchanged. A dataset-compatible public benchmark protocol is proposed in `docs/data/EVALUATION.md`; no public forecasting experiment or model selection was run. NW-005 is complete for source eligibility, acquisition, and profiling; NW-011 remains unstarted.

### NW-011 benchmark protocol freeze

The owner approved the FreshRetailNet dataset-specific NW-011 protocol. Its frozen canonical configuration SHA-256 is `000b356d27b5eacacd65c468104c1d006b8ec82646e734d289965d43e433a229`. The benchmark measures normalized observed retail sales only, not restaurant ingredient demand. Train-only selection and the single held-out report remain separate; no benchmark result is recorded until execution completes. NW-021 historical acceptance outcomes remain unchanged.

NW-011 train-only validation selected the existing recursive trailing seven-day mean for the FreshRetailNet retail target. Its candidate configuration SHA-256 is `2905fc71a1bb1e1e61d7a30da127264aef099fd949e0a20bdde7f0c0d33bd398`. This remains a benchmark candidate only; no official evaluation outcomes were used for selection, and it is not evidence for local ingredient demand or a production-default change.

NW-011 completed its owner-approved FreshRetailNet public forecasting benchmark. The trailing seven-day mean was selected on train-only rolling validation and reported once on the official partition. It led the compared retail baselines on pooled official MAE/WAPE, but these normalized sales results cannot be interpreted as restaurant ingredient demand or local performance. No production default, procurement policy, or historical experiment result changed; see EVALUATION.md and DATASET_VALIDATION.md for measurements and hashes.
