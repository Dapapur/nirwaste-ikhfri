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
Interview food-service operators; verify inventory practices, data availability and willingness to adopt. Review competition requirements and competing products. No field study, raw dataset analysis, or model training has been completed. Literature supports feasibility, not a claim of novelty or local effectiveness. The Bappenas text was accessible but the web PDF screenshot request failed.
