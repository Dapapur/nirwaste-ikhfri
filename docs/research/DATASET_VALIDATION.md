# NIRWASTE — Dataset Validation

Version: 0.1.0 | Status: Blocked pending authorized access and terms verification | Date: 2026-12-24

## Candidate sources
| Source | Observed granularity | Intended role | Limitation | Decision |
|---|---|---|---|---|
| M5 Forecasting Accuracy | Daily item-store unit sales, calendar, weekly selling prices | Historical candidate for daily retail benchmark | Access and applicable competition permissions unverified; not ingredient demand | Not acquired; superseded as conditional primary |
| FreshRetailNet-50K | Daily normalized store-product sales, 24 hourly sales/status values, covariates | Conditional public daily sales benchmark | 90 train days plus 7 public eval days; normalized sales, stockout-censored, not restaurant/ingredient demand | Owner-conditionally approved replacement; acquired and profiled under NW-005R |
| Genpact Food Demand Forecasting | Weekly meal-center orders and promotional features | Food-service forecasting benchmark | Cannot validate daily expiry planning; recipe and inventory absent; license pending | Conditional secondary benchmark |
| Finland school food waste 2024–2025 | 155 school days, diners, menu ID, plate and kitchen/serving waste mass | Waste measurement reference | No ingredient-level procurement or expiry records described; different country and intervention | Supporting source |
| Olist Brazilian E-Commerce | Order and product records, 2016–2018 | Generic transaction pipeline reference only | Not food-service demand; CC BY-NC-SA 4.0 | Reject as core dataset |
| Synthetic perishable inventory | Daily ingredient demand, lots, movements, receipts, expiry, supplier constraints | End-to-end simulator and deterministic tests | Assumptions, not actual observations | Required for controlled demo unless real operational data becomes available |

## Source URLs
- M5: https://www.kaggle.com/competitions/m5-forecasting-accuracy/data (license subject to competition rules)
- FreshRetailNet-50K: https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K (dataset card and pinned source revision declare CC BY 4.0)
- FreshRetailNet-50K paper: https://arxiv.org/abs/2505.16319
- FreshRetailNet-50K baseline/code documentation: https://github.com/Dingdong-Inc/frn-50k-baseline (Apache-2.0 applies to code, not dataset data)
- CC BY 4.0 legal code: https://creativecommons.org/licenses/by/4.0/legalcode
- Genpact: https://www.analyticsvidhya.com/datahack/contest/genpact-machine-learning-hackathon-1/ (weekly schema corroboration: https://github.com/NishantBhavsar/Genpact-ML-hackathon; verify original archive)
- Finland: https://zenodo.org/records/20825233 (verify license and raw workbook before use)
- Olist: https://www.kaggle.com/olistbr/brazilian-ecommerce

## Data contract for MVP (proposed)
- Demand observations: date or week, location, item, quantity, unit, provenance, availability/stockout flag if known.
- Ingredient master: ingredient ID, canonical unit, optional verified unit-to-mass conversion, storage requirements.
- Inventory batches: lot ID, ingredient ID, receipt time, expiry boundary, received quantity, remaining quantity, eligibility status.
- Inventory movements: event ID, lot ID, timestamp, movement type, positive quantity, reason.
- Supplier terms: ingredient ID, supplier ID, lead time, order multiple, minimum order, purchase unit cost, currency.
- Recipe mapping only when observed demand is meal-level and ingredient requirements are needed: meal ID, ingredient ID, quantity per portion, unit, recipe version.
- Waste events: event ID, batch ID where applicable, quantity, unit, reason, timestamp, measured/estimated status.

## Data integrity and provenance
Preserve raw archives and hash manifests locally; verify permissions before downloading or redistributing. Do not commit restricted data. Record source, version, acquisition date, license, checksum, transformations and synthetic generator configuration. Do not treat missing records as zero demand without evidence. Sales may be censored by availability. Never convert retail units into kg without a validated conversion. Do not assign fictional calendar dates to weekly indices. Never label generated expiry, stock, prices, recipes or waste as observed data. A mixed-provenance scenario must identify generated fields explicitly.

## Acquisition and validation tasks for Codex
1. Confirm competition permits external and synthetic data. Review each source's current access and usage terms before ingestion.
2. Acquire authorized raw files. Record file hashes and source metadata. Verify actual headers, data types, keys, duplicates, missing values, time coverage, target units and join cardinalities.
3. Select a deterministic single-location subset; record selection criteria before evaluating models. Preserve original granularity. Do not merge unrelated datasets as if they described the same operation.
4. Build chronological train/validation/test splits. Fit preprocessing on training data only. Verify lag and rolling features exclude future observations; future covariates must be available at prediction time. Keep final test untouched during selection.
5. Evaluate daily retail forecasting separately from weekly meal forecasting. Treat M5 as a proxy benchmark rather than Indonesian food-service validation. Do not compare metrics directly across incompatible targets or periods.
6. Build a seeded, event-driven perishable inventory simulator with documented assumptions. Use identical demand and supplier conditions for competing policies. Enforce nonnegative stock, expiry eligibility, FEFO, mass balance and no double counting. Test zero demand, missing data, insufficient budget, long lead time, expired stock and infeasible constraints.
7. Report forecast MAE and WAPE (undefined when total observed demand is zero), waste mass, demand fulfillment, procurement cost and terminal inventory. Report simulator results as estimates, not measured waste reduction.

## Acceptance gate
Raw data acquired and profiled; provenance and license recorded; temporal splits verified; units and target semantics documented; synthetic assumptions separated; all critical data invariants tested. No benchmark accuracy, operational effectiveness or dataset approval may be claimed before this gate passes.

## Status as of 2026-12-11
Source descriptions reviewed. Raw files not downloaded or inspected; no EDA, experiments, or licensing clearance completed. Proposed use, owner-approved; competition compliance and dataset permissions remain external gates: licensed public data is only a forecasting benchmark or research reference; reproducible synthetic operational data is used for controlled simulation. M5 is a candidate for daily cadence and Genpact for weekly food-service relevance, but neither validates local ingredient demand. Final benchmark choice depends on actual files, permissions and competition constraints. No source is cleared for acquisition or redistribution.

## NW-005 acquisition status (2026-12-11)

Acquisition is blocked. The official Kaggle M5 data page lists five CSV files (450.47 MB in total) and labels the license “Subject to Competition Rules”; it also requires sign-in and rule acceptance to inspect at least the sales file. This is not a standalone license grant. The rules page returned no readable terms text in this review, so permission for this project's non-competition benchmark/research use, local processing, retention, and redistribution is unverified. Kaggle's official getting-started guide says competition rules must be accepted before data access. No Kaggle CLI executable or standard user API token file was present in the execution environment. No files were acquired; local file sizes, SHA-256 checksums, and all data-derived profile results are therefore NOT AVAILABLE. The 450.47 MB and file listing are source-page catalog metadata, not a local dataset manifest.

Before acquisition, the owner must sign into the M5 competition page, accept its rules, and verify that benchmark/research use and local processing are permitted for this project. Then configure an authorized Kaggle API token outside the repository and install the official Kaggle CLI. The authorized acquisition command is `kaggle competitions download -c m5-forecasting-accuracy -p data/raw/m5`. Keep the archive and extracted files out of Git. Recheck current rules and any file-specific license before processing or redistribution. This does not establish competition-organizer approval for NIRWASTE or permission to redistribute the dataset.

## NW-005 eligibility review (2026-12-24)

### M5 status

The official [M5 data page](https://www.kaggle.com/competitions/m5-forecasting-accuracy/data) and [rules page](https://www.kaggle.com/competitions/m5-forecasting-accuracy/rules) were checked on this review date. Both pages returned no readable terms/data content in the unauthenticated review environment. Kaggle's official [competition guide](https://www.kaggle.com/docs/competitions) says participants must accept a competition's rules before downloading its data. Therefore the current signed-in access state and the M5 terms applicable to NIRWASTE remain unverified. In particular, this review cannot establish permission for this project's research/benchmark use, local processing, retention, or redistribution/publication of raw data or derived artifacts. Public listing is not treated as a license grant.

The Kaggle CLI, `KAGGLE_API_KEY`, `KAGGLE_USERNAME`, and `~/.kaggle/kaggle.json` were absent when checked; `data/raw/m5` is absent. No authentication attempt or download was made. The prior page-catalog figure of five CSV files / 450.47 MB is historical catalog metadata only, not a current or local manifest. No source version, acquisition date, local byte count, checksum, schema, row count, series count, coverage, missingness, duplicates, zero frequency, invalid-value count, or processed subset is available. No M5 profiling result is claimed.

M5 remains a technically suitable *proxy* benchmark for daily item/store retail-sales forecasting and the approved FOODS-subset workflow. Walmart unit sales do not measure latent demand, Indonesian food-service consumption, or ingredient-level demand; stockouts can censor realized sales. It cannot establish restaurant efficacy. Its dataset history and daily cadence make it the best match among the reviewed candidates for the existing benchmark specification, conditional on rights/access clearance.

### Alternative public sources reviewed

These are assessments only. None replaces the owner-approved conditional M5 benchmark, and none was downloaded.

| Candidate | Rights/access evidence reviewed | Forecasting fit and limitations | NW-005 disposition |
|---|---|---|---|
| [FreshRetailNet-50K](https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K) | Dataset card identifies CC BY 4.0, version 1.0 (2025-05-08), Dingdong-Inc as data developer, and a research/demand-forecasting purpose. Attribution and any third-party-rights limits still apply; current card/repository revision must be pinned and license provenance checked before use. | Fresh retail, encoded store/product identifiers, daily and hourly sales plus stockout status and covariates; approximately 50,000 store-product 90-day series. This is realized retail sales with stockout annotations/latent-demand research context, not restaurant consumption or ingredient demand. Ninety days is shorter than the existing long-history benchmark design; sale quantities are normalized in the published schema, so they are not directly comparable physical units. | Strongest rights-transparent *candidate* for a separately approved additional benchmark. Not selected or acquired; owner and, if relevant, organizer approval still required. |
| [Hierarchical sales data of an Italian grocery store](https://data.mendeley.com/datasets/s8dgbs3rng/1) | Mendeley landing page identifies version 1 / DOI `10.17632/s8dgbs3rng.1` and displays CC BY-NC 3.0. This is noncommercial licensing; compatibility with the commercially intended product/research context is not established. Do not infer broader permission from mirrors or secondary catalogues. | 118 daily pasta SKU series from 2014-01-01 through 2018-12-31, with promotion indicators. Useful daily food-retail history and stable SKU-level series, but one Italian grocery store and pasta-only; recorded quantities are retail sales, not latent demand, restaurant consumption, or ingredient usage. | Not rights-cleared for this project absent explicit rights-holder clarification or separate authorization. Not acquired. |
| [Genpact food-demand forecasting challenge](https://www.analyticsvidhya.com/datahack/contest/genpact-machine-learning-hackathon-1/) | Public challenge landing page is visible, but data access is registration/login gated and the reviewed source did not expose a dataset license or project-use permission. A third-party mirror does not establish rights. | Food-service/delivery context is closer to meal orders than retail; existing project notes describe weekly granularity and absent recipe/inventory linkage. It does not satisfy the daily perishable-ingredient benchmark contract without a separately approved change. Observed orders are not ingredient-level demand. | Access, license, schema, and granularity must be verified from the original source. Not acquired or selected. |

The Finland school food-waste dataset remains a supporting waste-measurement reference, not a forecasting benchmark: its Zenodo record describes 155 school days of measured plate and kitchen/serving waste and diners, and lists CC BY 4.0. It measures waste outcomes rather than demand or sales and does not satisfy the existing benchmark target.

### Owner checklist and recommendation

Keep NW-005 and its NW-011 dependency blocked. Preserve M5 as the approved conditional primary dataset. Before M5 acquisition, the owner must: (1) sign into Kaggle and accept the M5 rules; (2) save/review the actual applicable rules and data terms; (3) confirm in writing that NIRWASTE's research and benchmark use, local processing, retention, and intended reporting are allowed; (4) separately resolve raw/processed redistribution and publication limits; (5) ask the competition organizer whether this use is eligible if competition compliance is claimed; and (6) provide authorized credentials outside Git. After that evidence is available, pin the source/release, use the authorized Kaggle CLI command recorded above, keep raw and processed files outside Git, and record acquisition date, file sizes, SHA-256, and actual profiles before any model evaluation.

If those rights cannot be established, the owner may separately authorize FreshRetailNet-50K as an additional or replacement benchmark. That decision must explicitly accept the 90-day history, normalized sales target, stockout-censored retail semantics, and incompatibility with ingredient-level operational claims. Pin an immutable repository revision and verify attribution and organizer rules before acquisition. The current task does not authorize substitution. Pasta is not recommended without a rights-holder clarification because its displayed license is CC BY-NC 3.0. No candidate can stand in for actual restaurant or Indonesian ingredient demand.

**Disposition:** access/eligibility review complete; dataset acquisition and measured profiling remain blocked. No raw data, processed data, manifest, checksum, or benchmark result was created.

## NW-005R acquisition and measured profile (2026-12-24)

### Rights and provenance

M5 remains unacquired because signed-in access and applicable competition permissions could not be established. Following the owner's conditional replacement approval, FreshRetailNet-50K was acquired from the official Hugging Face dataset repository at immutable revision `c374e85975c82816c495acfa904cc55ab14a47d3`. The source revision was last modified `2026-10-09T08:02:41Z`; the dataset card calls the release version `1.0 (2025-05-08)`. Acquisition completed `2026-12-24T06:12:55.025529Z` using direct HTTPS `resolve/<revision>` URLs. No credentials were used.

The pinned dataset README declares CC BY 4.0, explicitly says commercial/non-commercial use, and describes latent-demand recovery and demand forecasting as intended uses. The license permits local copying, processing, retention, adaptation, and publication/sharing while compliant with its attribution and other terms; it is irrevocable subject to the license's termination provisions. It requires attribution, a license link, and identification of changes when sharing adapted material; do not imply endorsement or impose additional restrictions. The README is included locally as `README.md` with SHA-256 `655d967d41d9faf1fbb1b5f725a4d3567b76ecceac6dccdea1dd418a1c865210`. No separate dataset `LICENSE` file exists in the pinned dataset repository. The linked GitHub baseline repository declares Apache-2.0 for its code; that code license is not treated as the dataset license. No contradictory dataset-specific term was found in the pinned card or linked source documentation. CC BY grants only rights the licensor is authorized to grant, so provenance and third-party-rights caveats remain. Publication of this dataset or adaptations must retain CC BY attribution and indicate changes; benchmark summaries may be reported with the dataset citation and source revision. Raw data remains outside Git.

Required attribution: Wang, Yangyang; Gu, Jiawei; Long, Li; Li, Xin; Shen, Li; Fu, Zhouyu; Zhou, Xiangjun; Jiang, Xu. “FreshRetailNet-50K: A Stockout-Annotated Censored Demand Dataset for Latent Demand Recovery and Forecasting in Fresh Retail.” arXiv:2505.16319. Link the dataset repository and [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); identify transformations.

Pinned raw file manifest (exact bytes):

| File | Bytes | SHA-256 |
|---|---:|---|
| `train.parquet` | 106,436,287 | `6706832db892bbae4969c19d87e07975d2543d2ba7d7d4756360654785de5a3d` |
| `eval.parquet` | 8,440,124 | `1b118840664280c6b88bffc84c80ee1f54c05d911e354b7599e5da10995e960e` |
| Pinned `README.md` | 4,875 | `655d967d41d9faf1fbb1b5f725a4d3567b76ecceac6dccdea1dd418a1c865210` |

The complete local manifest is `data/raw/freshretailnet-50k/c374e85975c82816c495acfa904cc55ab14a47d3/manifest.json` (SHA-256 `5a3d6b69ac00251ed7fc33d1fd3a0ce2807418ede43cf21394f526f108c06189`). It records source, revision, release, acquisition time, license, attribution, expected Hugging Face LFS hashes, measured profile, and tool version. The directory is ignored by `.gitignore`. The actual profile used DuckDB 2.0.1 through ephemeral uv execution; reproduction can pin it without altering the project lock with `/home/fahri/.local/bin/uv run --no-project --with duckdb==2.0.1 python -`. Re-acquisition uses the official pinned endpoints, for example:

```bash
curl -fL 'https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K/resolve/c374e85975c82816c495acfa904cc55ab14a47d3/data/train.parquet' -o train.parquet
curl -fL 'https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K/resolve/c374e85975c82816c495acfa904cc55ab14a47d3/data/eval.parquet' -o eval.parquet
sha256sum train.parquet eval.parquet
```

### Actual profile

Profiled both Parquet files with DuckDB 2.0.1 in a temporary `uv run --no-project --with duckdb` environment; no project dependency or lockfile changed. The profile is from actual acquired rows, not dataset-card claims.

| Property | Train | Official eval |
|---|---:|---:|
| Rows | 4,500,000 | 350,000 |
| Series (`city_id`, `store_id`, `product_id`) | 50,000 | 50,000 |
| Dates | 90, 2024-03-28–2024-06-25 | 7, 2024-06-26–2024-07-02 |
| Rows per series | exactly 90 | exactly 7 |
| Null scalar/list fields | 0 | 0 |
| Duplicate series/date keys | 0 | 0 |
| Series with missing dates | 0 | 0 |
| Zero `sale_amount` rows | 200,760 | 14,563 |
| Rows with stockout hours (`stock_hour6_22_cnt > 0`) | 1,992,006 | 143,438 |
| Zero sales with stockout annotation | 153,816 | 10,771 |
| Zero sales without stockout annotation | 46,944 | 3,792 |
| Negative or non-finite daily sales rows | 0 | 0 |
| Stockout-hour count range | 0–16 | 0–16 |

Observed schema: integer identifiers (`city_id`, `store_id`, `management_group_id`, `first_category_id`, `second_category_id`, `third_category_id`, `product_id`); string `dt`; float64 `sale_amount`, `discount`, precipitation, temperature, humidity, wind and 24-element `hours_sale`; integer `stock_hour6_22_cnt`, `holiday_flag`, `activity_flag`; and 24-element `hours_stock_status` list. Train and eval have the same schema. All 24-element arrays have length 24; no invalid binary status values were found. The train `sale_amount` equaled the sum of hourly sales within 1e-6 for all 4.5 million rows. Train identifier cardinalities: 18 cities, 898 stores, 865 products, 7 management groups, 32 first-, 84 second-, and 233 third-level categories.

The card defines sales as globally normalized quantities multiplied by a coefficient; the files do not provide a physical unit. The zero-sales counts are recorded sales outcomes. A zero accompanied by positive out-of-stock hours is stockout-censored and is not zero latent demand. A zero without the recorded stockout flag is still only zero observed retail sales. Neither is restaurant consumption or ingredient demand. The public `eval.parquet` contains labels; profile checks read its schema, row structure, missingness and aggregate zero/stockout counts only. No held-out values were used to select or tune a model. The official eval remains reserved for one final report after the NW-011 protocol and candidate are frozen.

### Initial benchmark compatibility proposal for NW-011 (superseded by the approved freeze below)

This is a protocol proposal, not an NW-011 execution or model selection. Use the full set of 50,000 complete city/store/product series, preserving the source IDs and `sale_amount` target; do not map normalized values to kg or to an operational ingredient. Keep source train and official eval partitions separate. Within train only, use expanding rolling-origin validation: initial history 2024-03-28–2024-05-29 (63 dates); validation dates 2024-05-30–2024-06-25 (27 dates), with forecast-date cutoffs 2024-05-30, 2024-06-06, 2024-06-13, and 2024-06-20. The first three blocks score seven dates each and the final block is truncated to the six remaining dates. At each cutoff, only observations strictly before that date are forecast inputs. Later origins may use prior validation actuals only after those dates pass. Freeze model and all choices, then refit using all 90 train dates and report the official 2024-06-26–2024-07-02 seven-day eval once. No official eval outcome may be used for candidate selection or tuning.

Compare the existing last-observation naive, daily seasonal naive (lag 7), and recursive trailing seven-day mean baselines on identical series, cutoffs and horizons 1–7. A future feature is permitted only if independently documented as known at the forecast cutoff; the baseline comparison uses past sales and dates only. Treat sale values as observed normalized retail sales, retain rows with stockout annotations as observed censored targets, and do not impute latent demand. Report MAE and WAPE by horizon and series, plus micro-pooled metrics weighted over all paired series/date/step observations; any macro mean across series is secondary and labeled. WAPE is undefined when the corresponding actual-sales denominator is zero. Include descriptive stockout-stratified results after the freeze, but do not select/tune from those strata or future stockout annotations. Report series counts, exclusions, row coverage, target semantics, provenance, model/version, configuration hashes, runtime, and all negative results. The existing one-percentage-point fulfillment, strict lower-waste, and zero-critical-invariant gates apply only to their designated procurement policy evaluation and are not changed or reinterpreted as retail forecast accuracy thresholds.

**NW-005 disposition:** public source eligibility, acquisition and profiling passed for the conditional FreshRetailNet-50K replacement. Dataset suitability is limited to daily normalized fresh-retail sales forecasting. NW-005 is complete. The protocol above was the initial proposal; subsequent owner approval and NW-011 execution are recorded below.

### NW-011 owner-approved protocol freeze

Protocol version: `freshretailnet-observed-sales-v1.0.0`; canonical configuration SHA-256: `000b356d27b5eacacd65c468104c1d006b8ec82646e734d289965d43e433a229`. The train-validation profile reads only `train.parquet`; the runner verifies raw source hashes for both files but does not parse or profile official evaluation rows until the post-freeze official evaluation phase. No official score is included in this freeze record.

### NW-011 measured benchmark outcome

The frozen training runner selected `trailing_7_day_mean` / `baseline-v1` with candidate SHA-256 `2905fc71a1bb1e1e61d7a30da127264aef099fd949e0a20bdde7f0c0d33bd398` using 1,350,000 train-only paired observations. The candidate's validation MAE/WAPE were 0.3887168882 / 35.6375184%; on the one-time official seven-day report they were 0.4299361201 / 36.0366344% over 350,000 paired observations. Official evaluation also reports unchanged last-observation and seasonal-naive controls. Detailed per-series and per-horizon measurements and artifact hashes are in EVALUATION.md and the ignored benchmark directory. This is normalized retail-sales evidence, not local food-service demand; production defaults and NW-021 policy results were not changed. Recorded execution commands from repository root were `cd apps/api && /home/fahri/.local/bin/uv run --locked python -m api.public_forecast_benchmark freeze`, then `... validate` twice for train-only determinism, then `... evaluate` once after candidate freeze. Train-only validation can be reproduced with the `validate` stage; the official `evaluate` stage was intentionally executed once and must not be rerun for tuning or candidate selection. Preserve the ignored result manifest for this final score.
