# NIRWASTE — Dataset Validation

Version: 0.1.0 | Status: Source-level screening only | Date: 2026-12-11

## Candidate sources
| Source | Observed granularity | Intended role | Limitation | Decision |
|---|---|---|---|---|
| M5 Forecasting Accuracy | Daily item-store unit sales, calendar, weekly selling prices | Daily forecasting benchmark using a bounded FOODS subset | US retail sales, not ingredient usage or unconstrained demand; competition terms | Conditional primary benchmark |
| Genpact Food Demand Forecasting | Weekly meal-center orders and promotional features | Food-service forecasting benchmark | Cannot validate daily expiry planning; recipe and inventory absent; license pending | Conditional secondary benchmark |
| Finland school food waste 2024–2025 | 155 school days, diners, menu ID, plate and kitchen/serving waste mass | Waste measurement reference | No ingredient-level procurement or expiry records described; different country and intervention | Supporting source |
| Olist Brazilian E-Commerce | Order and product records, 2016–2018 | Generic transaction pipeline reference only | Not food-service demand; CC BY-NC-SA 4.0 | Reject as core dataset |
| Synthetic perishable inventory | Daily ingredient demand, lots, movements, receipts, expiry, supplier constraints | End-to-end simulator and deterministic tests | Assumptions, not actual observations | Required for controlled demo unless real operational data becomes available |

## Source URLs
- M5: https://www.kaggle.com/competitions/m5-forecasting-accuracy/data (license subject to competition rules)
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

## Status
Source descriptions reviewed. Raw files not downloaded or inspected; no EDA, experiments, or licensing clearance completed. M5 is provisionally preferred for daily cadence, Genpact for food-service relevance. Final choice depends on actual files, permissions and competition constraints.
