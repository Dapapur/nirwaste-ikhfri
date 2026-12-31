from dataclasses import replace
from datetime import date
from decimal import Decimal
from uuid import uuid4

from api.policy_evaluation import (
    ITEM_PRIORITY,
    PendingOrder,
    StockLot,
    _baseline_order,
    _caps,
    _fulfill,
    _policy_acceptance,
    _receive_and_expire,
    _State,
    _trailing_mean,
    simulate_policy,
)
from api.synthetic import generate_scenario


def test_protocol_caps_round_down_and_zero_mean_has_no_order_cap() -> None:
    scenario = generate_scenario(42)
    means = {item: Decimal(1) for item in ITEM_PRIORITY}
    caps = _caps(scenario, means)
    terms = {row.item_id: row for row in scenario.supplier_terms}
    for item_id in ITEM_PRIORITY:
        raw = Decimal(2) * (terms[item_id].lead_days + 1)
        assert caps[item_id] == raw // terms[item_id].pack_qty * terms[item_id].pack_qty
    assert _caps(
        scenario, {item: Decimal(0) for item in ITEM_PRIORITY}
    ) == dict.fromkeys(ITEM_PRIORITY, Decimal(0))


def test_first_seven_days_have_no_orders_and_warmup_state_is_carried() -> None:
    scenario = generate_scenario(42)
    outcomes, _ = simulate_policy(scenario, "baseline")
    first_week = [row for row in outcomes if row.period < date(2026, 1, 8)]
    assert first_week
    assert all(row.order_qty_kg == 0 for row in first_week)
    warmup_end = [row for row in outcomes if row.period == date(2026, 4, 30)]
    assert len(warmup_end) == 5
    assert any(row.closing_physical_kg > 0 for row in warmup_end)
    assert all(row.is_evaluation_day is False for row in warmup_end)


def test_future_demand_perturbation_does_not_change_prior_decisions() -> None:
    scenario = generate_scenario(43)
    altered = replace(
        scenario,
        evaluation_demand=tuple(
            replace(row, quantity=Decimal(9999))
            if row.period >= date(2026, 5, 15)
            else row
            for row in scenario.evaluation_demand
        ),
    )
    cutoff = date(2026, 5, 14)
    original_rows, _ = simulate_policy(scenario, "nirwaste", through=cutoff)
    altered_rows, _ = simulate_policy(altered, "nirwaste", through=cutoff)
    original_decisions = [
        (row.period, row.item_id, row.order_qty_kg)
        for row in original_rows
        if row.period < date(2026, 5, 15)
    ]
    altered_decisions = [
        (row.period, row.item_id, row.order_qty_kg)
        for row in altered_rows
        if row.period < date(2026, 5, 15)
    ]
    assert altered_decisions == original_decisions


def test_repeated_runs_are_identical_and_account_for_mass_balance() -> None:
    scenario = generate_scenario(44)
    first = simulate_policy(scenario, "nirwaste")
    second = simulate_policy(scenario, "nirwaste")
    assert first == second
    rows, summary = first
    assert len(rows) == 180 * 5
    assert summary.critical_invariant_violations == 0
    assert all(row.closing_physical_kg >= 0 for row in rows)
    assert all(row.outstanding_inbound_kg >= 0 for row in rows)
    assert all(
        row.opening_physical_kg + row.received_kg
        == row.fulfilled_kg + row.expired_kg + row.closing_physical_kg
        for row in rows
    )


def test_seven_day_reference_accepts_zero_and_requires_complete_history() -> None:
    assert _trailing_mean([Decimal(0)] * 7) == Decimal(0)
    assert _trailing_mean([Decimal(1)] * 6) is None


def test_policy_gate_fails_when_waste_is_not_lower_and_service_degrades() -> None:
    assert (
        _policy_acceptance(
            baseline_waste_kg=Decimal(0),
            candidate_waste_kg=Decimal("0.1"),
            fulfillment_difference_percentage_points=Decimal("-1.2"),
            critical_invariant_violations=0,
        )
        == "FAIL"
    )
    assert (
        _policy_acceptance(
            baseline_waste_kg=Decimal(0),
            candidate_waste_kg=Decimal(0),
            fulfillment_difference_percentage_points=None,
            critical_invariant_violations=0,
        )
        == "NOT EVALUABLE"
    )


def test_baseline_order_rounds_to_packs_and_respects_budget_and_cap() -> None:
    scenario = generate_scenario(42)
    item_id = "SYN-RICE"
    period = date(2026, 2, 1)
    state = _State(
        [
            StockLot(
                item_id,
                uuid4(),
                period,
                period + date.resolution * 10,
                Decimal(15),
                Decimal(15000),
            ),
        ],
        [],
    )
    term = next(row for row in scenario.supplier_terms if row.item_id == item_id)
    actual = _baseline_order(
        item_id=item_id,
        period=period,
        mean=Decimal(10),
        state=state,
        scenario=scenario,
        cap=Decimal(60),
        budget_left=150_000,
    )
    # Target 40 kg (30 kg lead/review cover plus 10 kg safety), less 15 kg
    # eligible stock gives 25 kg; the budget only funds two five-kg packs.
    assert term.pack_qty == Decimal(5)
    assert actual == Decimal(10)


def test_fefo_expiry_and_inbound_receipt_are_counted_once() -> None:
    item_id = "SYN-RICE"
    day0 = date(2026, 1, 1)
    state = _State(
        [
            StockLot(
                item_id,
                uuid4(),
                day0,
                day0 + date.resolution,
                Decimal(5),
                Decimal(1),
            ),
            StockLot(
                item_id,
                uuid4(),
                day0,
                day0 + date.resolution * 4,
                Decimal(10),
                Decimal(1),
            ),
        ],
        [],
    )
    expired0, _, _, _ = _receive_and_expire(state, item_id, day0)
    fulfilled0, unmet0 = _fulfill(state, item_id, day0, Decimal(3))
    expired1, _, _, _ = _receive_and_expire(state, item_id, day0 + date.resolution)
    fulfilled1, unmet1 = _fulfill(state, item_id, day0 + date.resolution, Decimal(4))
    _, _, _, _ = _receive_and_expire(state, item_id, day0 + date.resolution * 2)
    fulfilled2, unmet2 = _fulfill(
        state, item_id, day0 + date.resolution * 2, Decimal(6)
    )
    assert expired0 == 0
    assert expired1 == Decimal(2)
    assert fulfilled0 + fulfilled1 + fulfilled2 == Decimal(13)
    assert unmet0 + unmet1 + unmet2 == Decimal(0)
    assert sum((row.quantity for row in state.lots), Decimal(0)) == Decimal(0)
    assert state.expired_kg == Decimal(2)

    inbound_state = _State(
        [],
        [
            PendingOrder(
                item_id,
                uuid4(),
                day0,
                day0 + date.resolution,
                day0 + date.resolution * 4,
                Decimal(2),
                Decimal(10),
            )
        ],
    )
    _, received_qty, received_cost, _ = _receive_and_expire(
        inbound_state, item_id, day0 + date.resolution
    )
    _, received_qty_again, received_cost_again, _ = _receive_and_expire(
        inbound_state, item_id, day0 + date.resolution
    )
    assert received_cost == 20
    assert received_cost_again == 0
    assert received_qty == Decimal(2)
    assert received_qty_again == Decimal(0)
    assert sum((row.quantity for row in inbound_state.lots), Decimal(0)) == Decimal(2)
