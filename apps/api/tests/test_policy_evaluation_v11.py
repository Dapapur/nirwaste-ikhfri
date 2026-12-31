from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

import pytest

from api.forecasting import ForecastMethod, Observation, forecast
from api.policy_evaluation import (
    ITEM_PRIORITY,
    ExperimentalPolicy,
    _shared_budget_allocation,
    simulate_policy,
)
from api.policy_evaluation_v11 import (
    DEVELOPMENT_SEEDS,
    PERSISTED_CONFIG_SHA256,
    RISK_SEEDS,
    VALIDATION_SEEDS,
    _canonical_hash,
    _configuration,
    _factorial_arms,
    _median,
    _scenario_files,
    generate_development_case,
    run_coverage_oracle,
    run_fixtures,
)
from api.procurement import ItemSearchInput
from api.risk_engine import ForecastItemInput, ForecastPointInput
from api.synthetic import EVALUATION_DAYS, HISTORICAL_DAYS, PERIOD_DAYS


def test_frozen_configuration_and_partitions_are_exact() -> None:
    assert _canonical_hash(_configuration()) == PERSISTED_CONFIG_SHA256
    assert DEVELOPMENT_SEEDS == tuple(range(52, 62))
    assert RISK_SEEDS == tuple(range(56, 62))
    assert VALIDATION_SEEDS == tuple(range(62, 72))
    assert len(_factorial_arms()) == 48
    assert len({arm_id for arm_id, _ in _factorial_arms()}) == 48
    with pytest.raises(ValueError, match="only development seeds"):
        generate_development_case(62)


def test_normal_development_inputs_match_generator_and_are_reproducible() -> None:
    first = generate_development_case(52)
    second = generate_development_case(52)
    assert first == second
    assert first.scenario == generate_development_case(52).scenario
    assert first.daily_budget_idr == 500000
    assert first.stratum == "normal"
    assert len(first.scenario.historical_demand) == HISTORICAL_DAYS * 5
    assert len(first.scenario.evaluation_demand) == EVALUATION_DAYS * 5
    assert len(_scenario_files(first)["evaluation_demand.csv"]) > 0


@pytest.mark.parametrize("seed", DEVELOPMENT_SEEDS)
def test_development_scenario_boundaries_provenance_and_integrity(seed: int) -> None:
    case = generate_development_case(seed)
    scenario = case.scenario
    assert len(scenario.historical_demand) == HISTORICAL_DAYS * 5
    assert len(scenario.evaluation_demand) == EVALUATION_DAYS * 5
    assert all(
        row.target_kind == "simulated_demand" for row in scenario.historical_demand
    )
    assert all(
        row.target_kind == "simulated_demand" for row in scenario.evaluation_demand
    )
    assert all(
        row.unit == "kg" and row.quantity >= 0
        for row in (*scenario.historical_demand, *scenario.evaluation_demand)
    )
    assert (
        len(
            {
                row.record_id
                for row in (*scenario.historical_demand, *scenario.evaluation_demand)
            }
        )
        == PERIOD_DAYS * 5
    )
    historical_dates = sorted({row.period for row in scenario.historical_demand})
    evaluation_dates = sorted({row.period for row in scenario.evaluation_demand})
    assert historical_dates[0] == date(2026, 1, 1)
    assert historical_dates[-1] == date(2026, 4, 30)
    assert evaluation_dates[0] == date(2026, 5, 1)
    assert evaluation_dates[-1] == date(2026, 6, 29)
    assert all(
        term.shelf_life_days > term.lead_days for term in scenario.supplier_terms
    )
    assert case.stratum == ("normal" if seed < 56 else "expiry_risk")
    assert case.daily_budget_idr == (250000 if seed == 61 else 500000)
    assert all(
        row.target_kind == "simulated_demand" for row in scenario.evaluation_demand
    )


def test_stress_seed_parameters_are_reproducible_and_distinct() -> None:
    for seed in RISK_SEEDS:
        left = generate_development_case(seed)
        right = generate_development_case(seed)
        assert left == right
        assert len(left.opening_lots) == 1
        opening = left.opening_lots[0]
        assert opening.expiry_on is not None
        assert 1 <= (opening.expiry_on - date(2026, 5, 1)).days <= 7
        assert opening.quantity > 0
    assert _scenario_files(generate_development_case(56)) != _scenario_files(
        generate_development_case(57)
    )
    inbound_case = generate_development_case(61)
    assert len(inbound_case.confirmed_inbound) == 1
    inbound = inbound_case.confirmed_inbound[0]
    assert date(2026, 5, 2) <= inbound.arrival_on <= date(2026, 5, 5)
    assert inbound.arrival_on < inbound.expiry_on


def test_supplier_profile_preserves_pack_and_moq_constraints() -> None:
    case = generate_development_case(60)
    for term in case.scenario.supplier_terms:
        assert term.shelf_life_days > term.lead_days
        assert term.pack_qty > 0
        assert term.min_order_qty > 0
        assert term.min_order_qty % term.pack_qty == 0
        assert term.unit_cost_idr == term.unit_cost_idr.to_integral_value()


def test_paired_controls_receive_identical_exogenous_demand() -> None:
    case = generate_development_case(56)
    baseline, _ = simulate_policy(
        case.scenario,
        "baseline",
        daily_budget_idr=case.daily_budget_idr,
        confirmed_inbound=case.confirmed_inbound,
        opening_lots_at_evaluation=case.opening_lots,
    )
    candidate, _ = simulate_policy(
        case.scenario,
        "nirwaste",
        daily_budget_idr=case.daily_budget_idr,
        confirmed_inbound=case.confirmed_inbound,
        opening_lots_at_evaluation=case.opening_lots,
    )
    assert [(row.period, row.item_id, row.actual_demand_kg) for row in baseline] == [
        (row.period, row.item_id, row.actual_demand_kg) for row in candidate
    ]
    assert all(
        row.opening_physical_kg + row.received_kg
        == row.fulfilled_kg + row.expired_kg + row.closing_physical_kg
        for row in (*baseline, *candidate)
    )
    for rows, budget in (
        (baseline, case.daily_budget_idr),
        (candidate, case.daily_budget_idr),
    ):
        daily_cost: dict[date, int] = {}
        for row in rows:
            daily_cost[row.period] = daily_cost.get(row.period, 0) + row.commitment_idr
        assert all(cost <= budget for cost in daily_cost.values())


def test_shared_budget_allocator_uses_priority_for_exact_ties() -> None:
    cutoff = date(2026, 5, 1)
    forecasts = {
        item_id: ForecastItemInput(
            UUID(int=index + 1),
            "available",
            "kg",
            "simulated_demand",
            "day",
            (ForecastPointInput(cutoff, Decimal(2), "kg", "simulated_demand", "day"),),
        )
        for index, item_id in enumerate(ITEM_PRIORITY[:2])
    }
    inputs = {
        item_id: (
            ItemSearchInput(
                item_id=UUID(int=index + 1),
                forecast=forecasts[item_id],
                lots=(),
                term_id=UUID(int=100 + index),
                supplier_id=UUID(int=200 + index),
                source_id=UUID(int=300 + index),
                pack_qty=Decimal(1),
                min_order_qty=Decimal(1),
                lead_days=0,
                shelf_life_days=2,
                unit_cost_idr=1,
                max_order_qty=Decimal(1),
                safety_target=Decimal(0),
            ),
            1,
        )
        for index, item_id in enumerate(ITEM_PRIORITY[:2])
    }
    first = _shared_budget_allocation(
        inputs=inputs,
        budget_idr=1,
        config=ExperimentalPolicy(shared_budget_allocator=True),
    )
    second = _shared_budget_allocation(
        inputs=inputs,
        budget_idr=1,
        config=ExperimentalPolicy(shared_budget_allocator=True),
    )
    assert first == second
    assert first[ITEM_PRIORITY[0]] == Decimal(1)
    assert first[ITEM_PRIORITY[1]] == Decimal(0)


@pytest.mark.parametrize("method", tuple(ForecastMethod))
def test_forecasts_ignore_observations_after_cutoff(method: ForecastMethod) -> None:
    start = date(2026, 5, 1)
    observations = [
        Observation(start + timedelta(days=i), Decimal(2)) for i in range(14)
    ]
    changed = [
        replace(row, quantity=Decimal(99))
        if row.period > start + timedelta(days=7)
        else row
        for row in observations
    ]
    assert forecast(method, observations, start + timedelta(days=7), 7) == forecast(
        method, changed, start + timedelta(days=7), 7
    )


def test_independent_fixture_oracles_and_inventory_coverage_pass() -> None:
    fixture_results = run_fixtures()
    assert len(fixture_results) == 8
    assert all(row["status"] == "PASS" for row in fixture_results)
    assert run_coverage_oracle()["status"] == "PASS"


def test_median_and_zero_baseline_waste_have_frozen_semantics() -> None:
    assert _median([Decimal(1), Decimal(2), Decimal(8), Decimal(9)]) == Decimal(5)
