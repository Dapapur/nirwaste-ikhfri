"""Paired synthetic procurement-policy simulation using domain services."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import subprocess
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from importlib.metadata import version
from itertools import pairwise
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid5

from api.forecasting import (
    FORECASTER_VERSION,
    ForecastMethod,
    Observation,
    forecast,
)
from api.procurement import (
    MAX_CANDIDATES_PER_ITEM,
    PROCUREMENT_ALGORITHM_VERSION,
    CandidateResult,
    ItemSearchInput,
    _candidate_projection,
    select_candidate,
)
from api.risk_engine import (
    ForecastItemInput,
    ForecastPointInput,
    LotInput,
    project_risk,
)
from api.synthetic import (
    EVALUATION_DAYS,
    GENERATOR_VERSION,
    HISTORICAL_DAYS,
    PERIOD_DAYS,
    Scenario,
    SupplierTerm,
    _render_files,
    generate_scenario,
)

ZERO = Decimal(0)
DAY = timedelta(days=1)
NAMESPACE = UUID("671c9ed0-2984-5e43-91d4-c98ed83350d1")
POLICIES = ("baseline", "nirwaste")
ITEM_PRIORITY = (
    "SYN-RICE",
    "SYN-CHICKEN",
    "SYN-VEGETABLES",
    "SYN-EGGS",
    "SYN-MILK",
)
POLICY_SIMULATOR_VERSION = "paired-procurement-v1"


@dataclass(frozen=True, slots=True)
class FrozenConfig:
    protocol_version: str
    seeds: tuple[int, ...]
    start_date: date
    warmup_days: int
    evaluation_days: int
    review_interval_days: int
    forecast_horizon_days: int
    forecast_method: ForecastMethod
    forecast_version: str
    daily_budget_idr: int
    budget_carryover: bool
    item_priority: tuple[str, ...]
    operational_timezone: str
    safety_multiplier_days: Decimal
    max_order_formula: str
    primary_aggregation: str

    def validate(self) -> None:
        if self.seeds != tuple(range(42, 52)):
            raise ValueError("the frozen primary seed set must be 42 through 51")
        if (
            self.warmup_days != HISTORICAL_DAYS
            or self.evaluation_days != EVALUATION_DAYS
        ):
            raise ValueError("frozen split differs from the approved 120/60 protocol")
        if self.review_interval_days != 1 or self.forecast_horizon_days != 7:
            raise ValueError("unsupported review interval or forecast horizon")
        if self.forecast_method is not ForecastMethod.LAST_OBSERVATION:
            raise ValueError(
                "the frozen provisional model must be last_observation_naive"
            )
        if self.forecast_version != FORECASTER_VERSION:
            raise ValueError("forecast model version differs from the frozen protocol")
        if self.daily_budget_idr != 500_000 or self.budget_carryover:
            raise ValueError(
                "daily budget or carryover differs from the frozen protocol"
            )
        if self.item_priority != ITEM_PRIORITY:
            raise ValueError("item priority differs from the frozen protocol")
        if self.operational_timezone != "Asia/Jakarta":
            raise ValueError("operational timezone differs from the frozen protocol")
        if self.safety_multiplier_days != Decimal(1):
            raise ValueError("safety stock must equal one trailing-mean day")
        if self.max_order_formula != "2*mean*(lead_days+1), rounded down to packs":
            raise ValueError("maximum-order formula differs from the frozen protocol")
        if self.primary_aggregation != "pooled across all seeds and scored days":
            raise ValueError("primary aggregation differs from the frozen protocol")


@dataclass(slots=True)
class StockLot:
    item_id: str
    identity: UUID
    received_on: date
    expiry_on: date
    quantity: Decimal
    unit_cost_idr: Decimal
    eligibility: str = "eligible"


@dataclass(slots=True)
class PendingOrder:
    item_id: str
    identity: UUID
    ordered_on: date
    arrival_on: date
    expiry_on: date
    quantity: Decimal
    unit_cost_idr: Decimal


@dataclass(frozen=True, slots=True)
class DailyOutcome:
    seed: int
    policy: str
    period: date
    item_id: str
    trailing_mean_kg: Decimal | None
    safety_target_kg: Decimal | None
    max_order_qty_kg: Decimal
    opening_physical_kg: Decimal
    actual_demand_kg: Decimal
    fulfilled_kg: Decimal
    unmet_kg: Decimal
    received_kg: Decimal
    expired_kg: Decimal
    waste_cost_idr: Decimal
    order_qty_kg: Decimal
    commitment_idr: int
    received_cost_idr: int
    closing_physical_kg: Decimal
    outstanding_inbound_kg: Decimal
    is_evaluation_day: bool


@dataclass(frozen=True, slots=True)
class PolicySummary:
    seed: int
    policy: str
    demand_kg: Decimal
    fulfilled_kg: Decimal
    unmet_kg: Decimal
    fulfillment_rate_percent: Decimal | None
    stockout_item_days: int
    expired_kg: Decimal
    commitment_cost_idr: int
    received_cost_idr: int
    waste_cost_idr: Decimal
    terminal_inventory_kg: Decimal
    outstanding_inbound_kg: Decimal
    warmup_closing_inventory_kg: Decimal
    critical_invariant_violations: int
    terminal_batches: tuple[tuple[str, str, str], ...]


@dataclass(frozen=True, slots=True)
class ExperimentalPolicy:
    forecast_method: ForecastMethod = ForecastMethod.LAST_OBSERVATION
    lead_time_horizon: bool = False
    expiry_first_objective: bool = False
    terminal_stock_guard: bool = False
    shared_budget_allocator: bool = False

    @property
    def configuration_id(self) -> str:
        return "-".join(
            (
                self.forecast_method.value,
                "lead-review" if self.lead_time_horizon else "seven-day",
                "expiry-first" if self.expiry_first_objective else "current-objective",
                "stock-guard" if self.terminal_stock_guard else "no-stock-guard",
                "shared-marginal"
                if self.shared_budget_allocator
                else "priority-budget",
            )
        )


@dataclass(slots=True)
class _State:
    lots: list[StockLot]
    pending: list[PendingOrder]
    expired_kg: Decimal = ZERO
    fulfilled_kg: Decimal = ZERO
    received_kg: Decimal = ZERO
    commitments: int = 0
    received_cost: int = 0
    waste_cost: Decimal = ZERO
    violations: int = 0


def _identity(value: str) -> UUID:
    return uuid5(NAMESPACE, value)


def _ceil_packs(quantity: Decimal, pack: Decimal) -> Decimal:
    return (quantity / pack).to_integral_value(rounding=ROUND_CEILING) * pack


def _floor_packs(quantity: Decimal, pack: Decimal) -> Decimal:
    return (quantity / pack).to_integral_value(rounding=ROUND_FLOOR) * pack


def _trailing_mean(history: list[Decimal]) -> Decimal | None:
    if len(history) < 7:
        return None
    return sum(history[-7:], ZERO) / Decimal(7)


def _manifest(bundle: Path, scenario: Scenario) -> dict[str, object]:
    manifest = json.loads((bundle / "manifest.json").read_text("utf-8"))
    if (
        manifest.get("seed") != scenario.seed
        or manifest.get("source_id") != scenario.source_id
        or manifest.get("generator_version") != GENERATOR_VERSION
        or manifest.get("provenance") != "synthetic"
        or manifest.get("public_dataset_inputs") is not False
        or manifest.get("demand_is_latent") is not True
        or manifest.get("historical_days") != HISTORICAL_DAYS
        or manifest.get("evaluation_days") != EVALUATION_DAYS
    ):
        raise ValueError(f"scenario manifest does not match seed {scenario.seed}")
    files = manifest.get("files")
    if not isinstance(files, dict):
        raise TypeError("scenario manifest file map must be an object")
    rendered = _render_files(scenario)
    digest = hashlib.sha256()
    for name, content in sorted(rendered.items()):
        path = bundle / name
        actual = path.read_bytes()
        expected = files.get(name)
        file_hash = hashlib.sha256(actual).hexdigest()
        if (
            actual != content
            or not isinstance(expected, dict)
            or expected.get("size_bytes") != len(actual)
            or expected.get("sha256") != file_hash
        ):
            raise ValueError(
                f"scenario file failed deterministic manifest check: {name}"
            )
        digest.update(name.encode() + b"\0" + actual)
    if digest.hexdigest() != manifest.get("dataset_sha256"):
        raise ValueError("scenario aggregate checksum does not match manifest")
    return manifest


def _validate_item_mapping(scenario: Scenario) -> None:
    names = {row.item_id: row.name for row in scenario.ingredients}
    expected_names = {
        "SYN-RICE": "Rice",
        "SYN-CHICKEN": "Chicken",
        "SYN-VEGETABLES": "Vegetables",
        "SYN-EGGS": "Eggs",
        "SYN-MILK": "Milk",
    }
    if names != expected_names or len(scenario.ingredients) != len(ITEM_PRIORITY):
        raise ValueError(
            "synthetic ingredient priority mapping is incomplete or ambiguous"
        )


def _caps(
    scenario: Scenario, means: Mapping[str, Decimal | None]
) -> dict[str, Decimal]:
    terms = {term.item_id: term for term in scenario.supplier_terms}
    result: dict[str, Decimal] = {}
    for item_id in ITEM_PRIORITY:
        mean = means[item_id]
        term = terms[item_id]
        if mean is None or mean == ZERO:
            result[item_id] = ZERO
            continue
        raw = Decimal(2) * mean * Decimal(term.lead_days + 1)
        result[item_id] = _floor_packs(raw, term.pack_qty)
    return result


def _forecast_input(
    item_id: str,
    history: list[Decimal],
    period: date,
    horizon: int,
    method: ForecastMethod = ForecastMethod.LAST_OBSERVATION,
) -> ForecastItemInput | None:
    observations = [
        Observation(period - timedelta(days=len(history) - index), qty)
        for index, qty in enumerate(history)
    ]
    try:
        points = forecast(method, observations, period, horizon)
    except ValueError:
        return None
    item_uuid = _identity(item_id)
    return ForecastItemInput(
        item_uuid,
        "available",
        "kg",
        "simulated_demand",
        "day",
        tuple(
            ForecastPointInput(
                point.period, point.quantity, "kg", "simulated_demand", "day"
            )
            for point in points
        ),
    )


def _search_input(
    item_id: str,
    state: _State,
    scenario: Scenario,
    term: SupplierTerm,
    forecast_input: ForecastItemInput,
    cap: Decimal,
    safety_target: Decimal,
) -> ItemSearchInput:
    return ItemSearchInput(
        item_id=_identity(item_id),
        forecast=forecast_input,
        lots=_candidate_lots(item_id, state, forecast_input.points[0].period),
        term_id=_identity(f"term:{scenario.seed}:{item_id}"),
        supplier_id=_identity(f"supplier:{item_id}"),
        source_id=_identity(f"source:{item_id}"),
        pack_qty=term.pack_qty,
        min_order_qty=term.min_order_qty,
        lead_days=term.lead_days,
        shelf_life_days=term.shelf_life_days,
        unit_cost_idr=int(term.unit_cost_idr),
        max_order_qty=cap,
        safety_target=safety_target,
    )


def _experimental_candidates(
    *,
    item: ItemSearchInput,
    period: date,
    horizon: int,
    budget_left: int,
    config: ExperimentalPolicy,
) -> tuple[CandidateResult, ...]:
    if not (config.expiry_first_objective or config.terminal_stock_guard):
        selected = select_candidate(
            item=item,
            cutoff=period,
            horizon_days=horizon,
            budget_idr=budget_left,
        )
        return (selected,) if selected is not None else ()
    if item.pack_qty is None or item.unit_cost_idr is None:
        return ()
    maximum_steps = int(item.max_order_qty // item.pack_qty)
    if maximum_steps > MAX_CANDIDATES_PER_ITEM:
        raise ValueError("configured order bound exceeds candidate search limit")
    quantities = [Decimal(0)]
    quantities.extend(
        item.pack_qty * step
        for step in range(1, maximum_steps + 1)
        if item.min_order_qty is not None and item.pack_qty * step >= item.min_order_qty
    )
    candidates = tuple(
        _candidate_projection(
            item=item, cutoff=period, horizon_days=horizon, quantity=qty
        )
        for qty in quantities
        if int(qty * item.unit_cost_idr) <= budget_left
        and (qty * item.unit_cost_idr).to_integral_value() == qty * item.unit_cost_idr
    )
    if config.terminal_stock_guard:
        candidates = tuple(
            candidate
            for candidate in candidates
            if candidate.quantity == ZERO
            or candidate.ending_stock <= item.safety_target
        )
    return candidates


def _select_experimental_candidate(
    candidates: tuple[CandidateResult, ...], config: ExperimentalPolicy
) -> CandidateResult | None:
    if not candidates:
        return None
    if not (config.expiry_first_objective or config.terminal_stock_guard):
        return candidates[0]
    if config.expiry_first_objective:
        return min(
            candidates,
            key=lambda row: (
                row.expiry_waste,
                row.unmet,
                row.safety_deficit,
                row.cost_idr,
                row.quantity,
            ),
        )
    return min(
        candidates,
        key=lambda row: (
            row.unmet,
            row.expiry_waste,
            row.safety_deficit,
            row.cost_idr,
            row.quantity,
        ),
    )


def _shared_budget_allocation(
    *,
    inputs: Mapping[str, tuple[ItemSearchInput, int]],
    budget_idr: int,
    config: ExperimentalPolicy,
) -> dict[str, Decimal]:
    """Allocate affordable MOQ/pack increments by marginal kg fulfillment per IDR."""
    selected = {item_id: ZERO for item_id in ITEM_PRIORITY}
    candidate_rows: dict[str, dict[Decimal, CandidateResult]] = {}
    next_quantities: dict[str, list[Decimal]] = {}
    current_results: dict[str, CandidateResult] = {}
    for item_id in ITEM_PRIORITY:
        entry = inputs.get(item_id)
        if entry is None:
            continue
        item, horizon = entry
        if item.pack_qty is None or item.min_order_qty is None:
            continue
        first = _ceil_packs(item.min_order_qty, item.pack_qty)
        steps = int(item.max_order_qty // item.pack_qty)
        if steps > MAX_CANDIDATES_PER_ITEM:
            raise ValueError("configured order bound exceeds candidate search limit")
        quantities = [
            item.pack_qty * step
            for step in range(1, steps + 1)
            if item.pack_qty * step >= first
        ]
        options: dict[Decimal, CandidateResult] = {}
        for quantity in quantities:
            cost = quantity * (item.unit_cost_idr or 0)
            if cost != cost.to_integral_value() or cost > budget_idr:
                continue
            result = _candidate_projection(
                item=item,
                cutoff=item.forecast.points[0].period,
                horizon_days=horizon,
                quantity=quantity,
            )
            if config.terminal_stock_guard and result.ending_stock > item.safety_target:
                continue
            options[quantity] = result
        zero = _candidate_projection(
            item=item,
            cutoff=item.forecast.points[0].period,
            horizon_days=horizon,
            quantity=ZERO,
        )
        candidate_rows[item_id] = options
        current_results[item_id] = zero
        next_quantities[item_id] = quantities

    remaining = budget_idr
    while True:
        choices: list[tuple[Decimal, int, str, Decimal, CandidateResult]] = []
        for priority, item_id in enumerate(ITEM_PRIORITY):
            entry = inputs.get(item_id)
            if entry is None:
                continue
            item, _ = entry
            options = candidate_rows.get(item_id, {})
            next_quantity = next(
                (qty for qty in next_quantities[item_id] if qty > selected[item_id]),
                None,
            )
            if next_quantity is None or next_quantity not in options:
                continue
            incremental = next_quantity - selected[item_id]
            incremental_cost = incremental * (item.unit_cost_idr or 0)
            if incremental_cost > remaining or incremental_cost <= ZERO:
                continue
            result = options[next_quantity]
            marginal = current_results[item_id].unmet - result.unmet
            ratio = marginal / incremental_cost
            choices.append((ratio, priority, item_id, next_quantity, result))
        if not choices:
            break
        _, _, item_id, quantity, result = min(
            choices, key=lambda choice: (-choice[0], choice[1], choice[2])
        )
        item = inputs[item_id][0]
        incremental_cost = (quantity - selected[item_id]) * (item.unit_cost_idr or 0)
        remaining -= int(incremental_cost)
        selected[item_id] = quantity
        current_results[item_id] = result
    return selected


def _candidate_lots(item_id: str, state: _State, period: date) -> tuple[LotInput, ...]:
    item_uuid = _identity(item_id)
    source_uuid = _identity("source:" + item_id)
    lots: list[LotInput] = []
    for lot in state.lots:
        if lot.item_id == item_id and lot.quantity > ZERO:
            lots.append(
                LotInput(
                    item_uuid,
                    "kg",
                    source_uuid,
                    lot.quantity,
                    lot.expiry_on,
                    lot.eligibility,
                    lot.identity,
                    received_on=lot.received_on,
                )
            )
    for order in state.pending:
        if order.item_id == item_id:
            lots.append(
                LotInput(
                    item_uuid,
                    "kg",
                    source_uuid,
                    order.quantity,
                    order.expiry_on,
                    "eligible",
                    order.identity,
                    arrival_on=order.arrival_on,
                    entity_kind="inbound",
                )
            )
    return tuple(lots)


def _baseline_order(
    *,
    item_id: str,
    period: date,
    mean: Decimal,
    state: _State,
    scenario: Scenario,
    cap: Decimal,
    budget_left: int,
) -> Decimal:
    term = next(row for row in scenario.supplier_terms if row.item_id == item_id)
    safety = mean
    target = mean * Decimal(term.lead_days + 1) + safety
    on_hand = sum(
        (
            lot.quantity
            for lot in state.lots
            if lot.item_id == item_id
            and lot.eligibility == "eligible"
            and lot.expiry_on > period
        ),
        ZERO,
    )
    inbound_horizon = period + timedelta(days=term.lead_days + 1)
    inbound = sum(
        (
            order.quantity
            for order in state.pending
            if order.item_id == item_id
            and order.arrival_on <= inbound_horizon
            and order.expiry_on > order.arrival_on
        ),
        ZERO,
    )
    need = max(ZERO, target - on_hand - inbound)
    if need == ZERO or cap < term.min_order_qty:
        return ZERO
    wanted = max(
        _ceil_packs(term.min_order_qty, term.pack_qty),
        _ceil_packs(need, term.pack_qty),
    )
    wanted = min(wanted, cap)
    affordable = (
        _floor_packs(Decimal(budget_left) / term.unit_cost_idr, term.pack_qty)
        if term.unit_cost_idr > ZERO
        else cap
    )
    quantity = min(wanted, affordable)
    return quantity if quantity >= term.min_order_qty else ZERO


def _receive_and_expire(
    state: _State, item_id: str, period: date
) -> tuple[Decimal, Decimal, int, Decimal]:
    expired_today = ZERO
    received_today = ZERO
    received_cost_today = 0
    waste_cost_today = ZERO
    retained: list[StockLot] = []
    for lot in state.lots:
        if lot.item_id == item_id and lot.expiry_on <= period:
            expired_today += lot.quantity
            state.expired_kg += lot.quantity
            cost = lot.quantity * lot.unit_cost_idr
            state.waste_cost += cost
            waste_cost_today += cost
        else:
            retained.append(lot)
    state.lots = retained

    arrived = [
        order
        for order in state.pending
        if order.item_id == item_id and order.arrival_on <= period
    ]
    state.pending = [order for order in state.pending if order not in arrived]
    for order in arrived:
        received_today += order.quantity
        state.received_kg += order.quantity
        cost = int(order.quantity * order.unit_cost_idr)
        state.received_cost += cost
        received_cost_today += cost
        if order.expiry_on <= period:
            expired_today += order.quantity
            state.expired_kg += order.quantity
            cost = order.quantity * order.unit_cost_idr
            state.waste_cost += cost
            waste_cost_today += cost
        else:
            state.lots.append(
                StockLot(
                    item_id,
                    order.identity,
                    order.arrival_on,
                    order.expiry_on,
                    order.quantity,
                    order.unit_cost_idr,
                )
            )
    return expired_today, received_today, received_cost_today, waste_cost_today


def _fulfill(
    state: _State, item_id: str, period: date, demand: Decimal
) -> tuple[Decimal, Decimal]:
    item_uuid = _identity(item_id)
    source_uuid = _identity("source:" + item_id)
    forecast_item = ForecastItemInput(
        item_uuid,
        "available",
        "kg",
        "simulated_demand",
        "day",
        (ForecastPointInput(period, demand, "kg", "simulated_demand", "day"),),
    )
    lot_inputs = tuple(
        LotInput(
            item_uuid,
            "kg",
            source_uuid,
            lot.quantity,
            lot.expiry_on,
            lot.eligibility,
            lot.identity,
            received_on=lot.received_on,
        )
        for lot in state.lots
        if lot.quantity > ZERO
    )
    projection = project_risk(
        cutoff=period,
        horizon_days=1,
        forecasts=(forecast_item,),
        lots=lot_inputs,
    )
    item_result = projection.items[0]
    if item_result.fulfilled_qty is None or item_result.unmet_qty is None:
        raise AssertionError("simulation demand projection unexpectedly unavailable")
    remaining_by_identity = {
        row.lot.identity: row.ending_physical_qty for row in projection.lots
    }
    for lot in state.lots:
        remaining = remaining_by_identity.get(lot.identity)
        if remaining is not None:
            lot.quantity = remaining
    state.lots = [lot for lot in state.lots if lot.quantity > ZERO]
    if any(lot.quantity < ZERO for lot in state.lots):
        state.violations += 1
        raise AssertionError("inventory became negative")
    fulfilled = item_result.fulfilled_qty
    remaining = item_result.unmet_qty
    state.fulfilled_kg += fulfilled
    return fulfilled, remaining


def simulate_policy(
    scenario: Scenario,
    policy: Literal["baseline", "nirwaste"],
    *,
    daily_budget_idr: int = 500_000,
    through: date | None = None,
    experimental: ExperimentalPolicy | None = None,
    confirmed_inbound: tuple[PendingOrder, ...] = (),
    opening_lots_at_evaluation: tuple[StockLot, ...] = (),
) -> tuple[tuple[DailyOutcome, ...], PolicySummary]:
    if policy not in POLICIES or daily_budget_idr < 0:
        raise ValueError("invalid policy or daily budget")
    if experimental is not None and policy != "nirwaste":
        raise ValueError("experimental variants may only modify the NIRWASTE candidate")
    _validate_item_mapping(scenario)
    demand = {
        item_id: [
            point.quantity
            for point in (*scenario.historical_demand, *scenario.evaluation_demand)
            if point.item_id == item_id
        ]
        for item_id in ITEM_PRIORITY
    }
    demand_dates = [
        point.period
        for point in scenario.historical_demand
        if point.item_id == ITEM_PRIORITY[0]
    ]
    demand_dates += [
        point.period
        for point in scenario.evaluation_demand
        if point.item_id == ITEM_PRIORITY[0]
    ]
    if len(demand_dates) != PERIOD_DAYS or any(
        b - a != DAY for a, b in pairwise(demand_dates)
    ):
        raise ValueError("scenario demand dates must cover the approved daily period")
    terms = {row.item_id: row for row in scenario.supplier_terms}
    lots = [
        StockLot(
            batch.item_id,
            _identity(f"{scenario.seed}:{batch.batch_id}"),
            batch.received_on,
            batch.expiry_on,
            batch.opening_qty,
            terms[batch.item_id].unit_cost_idr,
            batch.eligibility,
        )
        for batch in scenario.initial_batches
    ]
    opening_by_item = {
        item_id: sum((lot.quantity for lot in lots if lot.item_id == item_id), ZERO)
        for item_id in ITEM_PRIORITY
    }
    states = {
        item_id: _State(
            [lot for lot in lots if lot.item_id == item_id],
            [row for row in confirmed_inbound if row.item_id == item_id],
        )
        for item_id in ITEM_PRIORITY
    }
    histories: dict[str, list[Decimal]] = {item_id: [] for item_id in ITEM_PRIORITY}
    outcomes: list[DailyOutcome] = []
    warmup_close: dict[str, Decimal] = {}
    daily_expired: dict[tuple[date, str], Decimal] = defaultdict(lambda: ZERO)
    daily_fulfilled: dict[tuple[date, str], Decimal] = defaultdict(lambda: ZERO)
    daily_received: dict[tuple[date, str], Decimal] = defaultdict(lambda: ZERO)
    daily_waste_cost: dict[tuple[date, str], Decimal] = defaultdict(lambda: ZERO)
    daily_opening_physical: dict[str, Decimal] = {}

    for day_index, period in enumerate(demand_dates):
        if through is not None and period > through:
            break
        if day_index == HISTORICAL_DAYS:
            for lot in opening_lots_at_evaluation:
                if lot.item_id not in states or lot.quantity < ZERO:
                    raise ValueError("evaluation-opening stock is invalid")
                states[lot.item_id].lots.append(lot)
                opening_by_item[lot.item_id] += lot.quantity
        means = {
            item_id: _trailing_mean(histories[item_id]) for item_id in ITEM_PRIORITY
        }
        caps = _caps(scenario, means)
        budget_left = daily_budget_idr
        daily_orders: dict[str, Decimal] = {item_id: ZERO for item_id in ITEM_PRIORITY}
        daily_commitments: dict[str, int] = {item_id: 0 for item_id in ITEM_PRIORITY}
        daily_received_cost: dict[str, int] = {item_id: 0 for item_id in ITEM_PRIORITY}
        experimental_inputs: dict[str, tuple[ItemSearchInput, int]] = {}

        # Expire at start of day, then receive already-committed inbound.
        for item_id in ITEM_PRIORITY:
            state = states[item_id]
            daily_opening_physical[item_id] = sum(
                (lot.quantity for lot in state.lots), ZERO
            )
            expired_qty, received_qty, received_cost, waste_cost = _receive_and_expire(
                state, item_id, period
            )
            daily_expired[(period, item_id)] += expired_qty
            daily_received[(period, item_id)] += received_qty
            daily_received_cost[item_id] += received_cost
            daily_waste_cost[(period, item_id)] += waste_cost

        # Daily decision; first seven warm-up days have no complete history.
        if day_index >= 7:
            if experimental is not None:
                for item_id in ITEM_PRIORITY:
                    mean = means[item_id]
                    if mean is None:
                        continue
                    term = terms[item_id]
                    horizon = (
                        min(30, term.lead_days + 1)
                        if experimental.lead_time_horizon
                        else 7
                    )
                    forecast_input = _forecast_input(
                        item_id,
                        histories[item_id],
                        period,
                        horizon,
                        experimental.forecast_method,
                    )
                    if forecast_input is not None:
                        experimental_inputs[item_id] = (
                            _search_input(
                                item_id,
                                states[item_id],
                                scenario,
                                term,
                                forecast_input,
                                caps[item_id],
                                mean,
                            ),
                            horizon,
                        )
            shared_allocations = (
                _shared_budget_allocation(
                    inputs=experimental_inputs,
                    budget_idr=budget_left,
                    config=experimental,
                )
                if experimental is not None and experimental.shared_budget_allocator
                else {}
            )
            for item_id in ITEM_PRIORITY:
                mean = means[item_id]
                if mean is None:
                    continue
                cap = caps[item_id]
                if cap <= ZERO:
                    continue
                state = states[item_id]
                term = terms[item_id]
                if policy == "baseline":
                    quantity = _baseline_order(
                        item_id=item_id,
                        period=period,
                        mean=mean,
                        state=state,
                        scenario=scenario,
                        cap=cap,
                        budget_left=budget_left,
                    )
                else:
                    if experimental is None:
                        forecast_input = _forecast_input(
                            item_id,
                            histories[item_id],
                            period,
                            7,
                        )
                        if forecast_input is None:
                            continue
                        candidate = select_candidate(
                            item=_search_input(
                                item_id,
                                state,
                                scenario,
                                term,
                                forecast_input,
                                cap,
                                mean,
                            ),
                            cutoff=period,
                            horizon_days=7,
                            budget_idr=budget_left,
                        )
                        quantity = candidate.quantity if candidate is not None else ZERO
                    elif experimental.shared_budget_allocator:
                        quantity = shared_allocations.get(item_id, ZERO)
                    else:
                        entry = experimental_inputs.get(item_id)
                        if entry is None:
                            continue
                        search, horizon = entry
                        candidates = _experimental_candidates(
                            item=search,
                            period=period,
                            horizon=horizon,
                            budget_left=budget_left,
                            config=experimental,
                        )
                        candidate = _select_experimental_candidate(
                            candidates, experimental
                        )
                        quantity = candidate.quantity if candidate is not None else ZERO
                cost = int(quantity * term.unit_cost_idr)
                if quantity > ZERO:
                    if (
                        quantity > cap
                        or quantity % term.pack_qty != ZERO
                        or quantity < term.min_order_qty
                        or cost > budget_left
                    ):
                        state.violations += 1
                        raise AssertionError(
                            f"procurement constraint violation for {policy}/{item_id}/{period}"
                        )
                    order_id = _identity(
                        f"{scenario.seed}:{policy}:{item_id}:{period.isoformat()}"
                    )
                    arrival = period + timedelta(days=term.lead_days)
                    state.pending.append(
                        PendingOrder(
                            item_id,
                            order_id,
                            period,
                            arrival,
                            arrival + timedelta(days=term.shelf_life_days),
                            quantity,
                            term.unit_cost_idr,
                        )
                    )
                    state.commitments += cost
                    daily_orders[item_id] = quantity
                    daily_commitments[item_id] = cost
                    budget_left -= cost

        # Fulfill the actual latent demand only after the daily decision.
        for item_id in ITEM_PRIORITY:
            state = states[item_id]
            actual = demand[item_id][day_index]
            fulfilled, unmet = _fulfill(state, item_id, period, actual)
            if fulfilled + unmet != actual:
                state.violations += 1
                raise AssertionError(
                    f"demand accounting failed for {policy}/{item_id}/{period}"
                )
            daily_fulfilled[(period, item_id)] = fulfilled
            histories[item_id].append(actual)
            closing = sum((lot.quantity for lot in state.lots), ZERO)
            outstanding = sum((order.quantity for order in state.pending), ZERO)
            accounted = (
                opening_by_item[item_id]
                + state.received_kg
                - state.fulfilled_kg
                - state.expired_kg
                - closing
            )
            if accounted != ZERO:
                state.violations += 1
                raise AssertionError(
                    f"mass balance failed for {policy}/{item_id}/{period}"
                )
            outcomes.append(
                DailyOutcome(
                    scenario.seed,
                    policy,
                    period,
                    item_id,
                    means[item_id],
                    means[item_id],
                    caps[item_id],
                    daily_opening_physical[item_id],
                    actual,
                    fulfilled,
                    unmet,
                    daily_received[(period, item_id)],
                    daily_expired[(period, item_id)],
                    daily_waste_cost[(period, item_id)],
                    daily_orders[item_id],
                    daily_commitments[item_id],
                    daily_received_cost[item_id],
                    closing,
                    outstanding,
                    day_index >= HISTORICAL_DAYS,
                )
            )
        if day_index == HISTORICAL_DAYS - 1:
            warmup_close = {
                item_id: sum((lot.quantity for lot in states[item_id].lots), ZERO)
                for item_id in ITEM_PRIORITY
            }

    evaluation_rows = [row for row in outcomes if row.is_evaluation_day]
    demand_total = sum((row.actual_demand_kg for row in evaluation_rows), ZERO)
    fulfilled_total = sum((row.fulfilled_kg for row in evaluation_rows), ZERO)
    unmet_total = sum((row.unmet_kg for row in evaluation_rows), ZERO)
    expired_total = sum((row.expired_kg for row in evaluation_rows), ZERO)
    stockout_days = sum(row.unmet_kg > ZERO for row in evaluation_rows)
    waste_cost = sum((row.waste_cost_idr for row in evaluation_rows), ZERO)
    summary = PolicySummary(
        scenario.seed,
        policy,
        demand_total,
        fulfilled_total,
        unmet_total,
        fulfilled_total * Decimal(100) / demand_total if demand_total else None,
        stockout_days,
        expired_total,
        sum(row.commitment_idr for row in evaluation_rows),
        sum(row.received_cost_idr for row in evaluation_rows),
        waste_cost,
        sum((lot.quantity for state in states.values() for lot in state.lots), ZERO),
        sum(
            (order.quantity for state in states.values() for order in state.pending),
            ZERO,
        ),
        sum(warmup_close.values(), ZERO),
        sum(state.violations for state in states.values()),
        tuple(
            sorted(
                (lot.item_id, lot.expiry_on.isoformat(), str(lot.quantity))
                for state in states.values()
                for lot in state.lots
                if lot.quantity > ZERO
            )
        ),
    )
    return tuple(outcomes), summary


def run_pair(
    scenario: Scenario,
) -> tuple[tuple[DailyOutcome, ...], tuple[PolicySummary, ...]]:
    baseline_rows, baseline_summary = simulate_policy(scenario, "baseline")
    candidate_rows, candidate_summary = simulate_policy(scenario, "nirwaste")
    return (*baseline_rows, *candidate_rows), (baseline_summary, candidate_summary)


def _frozen_config() -> FrozenConfig:
    config = FrozenConfig(
        "1.0",
        tuple(range(42, 52)),
        date(2026, 1, 1),
        HISTORICAL_DAYS,
        EVALUATION_DAYS,
        1,
        7,
        ForecastMethod.LAST_OBSERVATION,
        FORECASTER_VERSION,
        500_000,
        False,
        ITEM_PRIORITY,
        "Asia/Jakarta",
        Decimal(1),
        "2*mean*(lead_days+1), rounded down to packs",
        "pooled across all seeds and scored days",
    )
    config.validate()
    return config


def _working_tree_metadata() -> dict[str, str]:
    root = Path(__file__).resolve().parents[4]
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    paths = subprocess.run(
        ["git", "ls-files", "--modified", "--others", "--exclude-standard", "-z"],
        cwd=root,
        check=True,
        capture_output=True,
    ).stdout.split(b"\0")
    digest = hashlib.sha256()
    for raw_path in sorted(path for path in paths if path):
        path = root / raw_path.decode("utf-8")
        if path.is_file():
            content = path.read_bytes()
            digest.update(raw_path + b"\0" + hashlib.sha256(content).digest())
    lock_hash = hashlib.sha256((root / "apps/api/uv.lock").read_bytes()).hexdigest()
    return {
        "git_head": head,
        "working_tree_sha256": digest.hexdigest(),
        "uv_lock_sha256": lock_hash,
    }


def config_dict() -> dict[str, object]:
    frozen = _frozen_config()
    return {
        "protocol_version": frozen.protocol_version,
        "generator_version": GENERATOR_VERSION,
        "seeds": list(frozen.seeds),
        "start_date": frozen.start_date.isoformat(),
        "historical_days": frozen.warmup_days,
        "evaluation_days": frozen.evaluation_days,
        "review_interval_days": frozen.review_interval_days,
        "forecast_horizon_days": frozen.forecast_horizon_days,
        "forecast_method": frozen.forecast_method.value,
        "forecast_version": frozen.forecast_version,
        "procurement_algorithm_version": PROCUREMENT_ALGORITHM_VERSION,
        "simulator_version": POLICY_SIMULATOR_VERSION,
        "daily_budget_idr": frozen.daily_budget_idr,
        "budget_carryover": frozen.budget_carryover,
        "item_priority": list(frozen.item_priority),
        "operational_timezone": frozen.operational_timezone,
        "safety_stock_formula": "trailing_7_day_mean * 1 day",
        "max_order_formula": frozen.max_order_formula,
        "baseline_rounding": "ceil shortage and MOQ to whole packs; cap at explicit pack-rounded maximum; reduce to highest affordable whole pack count; order zero below MOQ",
        "primary_aggregation": frozen.primary_aggregation,
        "fulfillment_tolerance_percentage_points": Decimal(1),
        "opening_inventory_source": "original seed-specific scenario batches",
        "opening_confirmed_inbound": [],
        "event_order": [
            "expire",
            "receive_due_inbound",
            "procurement_decision",
            "fulfill_fefo",
            "record_latent_demand",
        ],
        "reproduction_command": "cd apps/api && /home/fahri/.local/bin/uv run --locked python -m api.policy_evaluation",
        "runtime": {
            "python": platform.python_version(),
            "uv": subprocess.run(
                ["/home/fahri/.local/bin/uv", "--version"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip(),
            "sqlalchemy": version("sqlalchemy"),
            "psycopg": version("psycopg"),
            "fastapi": version("fastapi"),
        },
        **_working_tree_metadata(),
    }


def _write_csv(path: Path, rows: list[dict[str, object]]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise ValueError("cannot write empty evaluation artifact")
    fields = list(rows[0])
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _policy_acceptance(
    *,
    baseline_waste_kg: Decimal,
    candidate_waste_kg: Decimal,
    fulfillment_difference_percentage_points: Decimal | None,
    critical_invariant_violations: int,
) -> str:
    if fulfillment_difference_percentage_points is None:
        return "NOT EVALUABLE"
    if (
        candidate_waste_kg < baseline_waste_kg
        and fulfillment_difference_percentage_points >= Decimal(-1)
        and critical_invariant_violations == 0
    ):
        return "PASS"
    return "FAIL"


def run_experiment(bundle_root: Path, output: Path) -> dict[str, object]:
    bundle_root = bundle_root.resolve()
    output = output.resolve()
    if (
        not output.is_relative_to(bundle_root)
        or output == bundle_root / "synthetic/seed-42-v1"
    ):
        raise ValueError(
            "evaluation artifacts must remain under ignored processed data"
        )
    config = config_dict()
    config_hash = hashlib.sha256(
        json.dumps(config, sort_keys=True, default=str, separators=(",", ":")).encode()
    ).hexdigest()
    config["configuration_sha256"] = config_hash
    output.mkdir(parents=True, exist_ok=True)
    (output / "config.json").write_text(
        json.dumps(config, indent=2, sort_keys=True, default=str) + "\n", "utf-8"
    )
    all_daily: list[DailyOutcome] = []
    summaries: list[PolicySummary] = []
    manifests: list[dict[str, object]] = []
    scenarios: list[Scenario] = []
    for seed in range(42, 52):
        scenario = generate_scenario(seed)
        bundle = bundle_root / (
            "synthetic/seed-42-v1"
            if seed == 42
            else f"policy-evaluation/scenarios/seed-{seed:02d}-v1"
        )
        manifests.append(_manifest(bundle, scenario))
        _validate_item_mapping(scenario)
        scenarios.append(scenario)
    for scenario in scenarios:
        daily, pair = run_pair(scenario)
        summaries.extend(pair)
        all_daily.extend(daily)
    summary_rows = [asdict(row) for row in summaries]
    comparison_rows: list[dict[str, object]] = []
    by_seed = {
        seed: {row.policy: row for row in summaries if row.seed == seed}
        for seed in range(42, 52)
    }
    for seed, policies in by_seed.items():
        baseline = policies["baseline"]
        candidate = policies["nirwaste"]
        comparison_rows.append(
            {
                "seed": seed,
                "baseline_waste_kg": baseline.expired_kg,
                "nirwaste_waste_kg": candidate.expired_kg,
                "waste_difference_kg": candidate.expired_kg - baseline.expired_kg,
                "baseline_fulfillment_percent": baseline.fulfillment_rate_percent,
                "nirwaste_fulfillment_percent": candidate.fulfillment_rate_percent,
                "fulfillment_difference_percentage_points": (
                    candidate.fulfillment_rate_percent
                    - baseline.fulfillment_rate_percent
                    if candidate.fulfillment_rate_percent is not None
                    and baseline.fulfillment_rate_percent is not None
                    else None
                ),
                "baseline_unmet_kg": baseline.unmet_kg,
                "nirwaste_unmet_kg": candidate.unmet_kg,
            }
        )
    daily_hash = _write_csv(
        output / "daily_outcomes.csv", [asdict(row) for row in all_daily]
    )
    summary_hash = _write_csv(output / "per_seed_policy_results.csv", summary_rows)
    comparison_hash = _write_csv(output / "paired_comparisons.csv", comparison_rows)
    item_rows: list[dict[str, object]] = []
    for scenario in scenarios:
        for policy in POLICIES:
            seed_rows = [
                row
                for row in all_daily
                if row.seed == scenario.seed and row.policy == policy
            ]
            for item_id in ITEM_PRIORITY:
                item_eval = [
                    row
                    for row in seed_rows
                    if row.item_id == item_id and row.is_evaluation_day
                ]
                warmup_end = next(
                    row
                    for row in seed_rows
                    if row.item_id == item_id and row.period == date(2026, 4, 30)
                )
                item_summary = next(
                    row
                    for row in summaries
                    if row.seed == scenario.seed and row.policy == policy
                )
                order_cost = sum((row.commitment_idr for row in item_eval), 0)
                received_cost = sum((row.received_cost_idr for row in item_eval), 0)
                item_rows.append(
                    {
                        "seed": scenario.seed,
                        "policy": policy,
                        "item_id": item_id,
                        "unit": "kg",
                        "opening_physical_kg": sum(
                            (
                                batch.opening_qty
                                for batch in scenario.initial_batches
                                if batch.item_id == item_id
                            ),
                            ZERO,
                        ),
                        "warmup_closing_kg": warmup_end.closing_physical_kg,
                        "demand_kg": sum(
                            (row.actual_demand_kg for row in item_eval), ZERO
                        ),
                        "fulfilled_kg": sum(
                            (row.fulfilled_kg for row in item_eval), ZERO
                        ),
                        "unmet_kg": sum((row.unmet_kg for row in item_eval), ZERO),
                        "stockout_item_days": sum(
                            row.unmet_kg > ZERO for row in item_eval
                        ),
                        "expired_kg": sum((row.expired_kg for row in item_eval), ZERO),
                        "commitment_cost_idr": order_cost,
                        "received_cost_idr": received_cost,
                        "waste_cost_idr": sum(
                            (row.waste_cost_idr for row in item_eval), ZERO
                        ),
                        "terminal_inventory_kg": item_eval[-1].closing_physical_kg,
                        "outstanding_inbound_kg": item_eval[-1].outstanding_inbound_kg,
                        "critical_invariant_violations": item_summary.critical_invariant_violations,
                    }
                )
    item_hash = _write_csv(output / "per_seed_item_results.csv", item_rows)
    (output / "dataset_manifests.json").write_text(
        json.dumps(manifests, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    manifest_artifact_hash = hashlib.sha256(
        (output / "dataset_manifests.json").read_bytes()
    ).hexdigest()
    baseline = [row for row in summaries if row.policy == "baseline"]
    candidate = [row for row in summaries if row.policy == "nirwaste"]
    baseline_waste = sum((row.expired_kg for row in baseline), ZERO)
    candidate_waste = sum((row.expired_kg for row in candidate), ZERO)
    baseline_demand = sum((row.demand_kg for row in baseline), ZERO)
    candidate_demand = sum((row.demand_kg for row in candidate), ZERO)
    baseline_fulfilled = sum((row.fulfilled_kg for row in baseline), ZERO)
    candidate_fulfilled = sum((row.fulfilled_kg for row in candidate), ZERO)
    baseline_rate = (
        baseline_fulfilled * Decimal(100) / baseline_demand if baseline_demand else None
    )
    candidate_rate = (
        candidate_fulfilled * Decimal(100) / candidate_demand
        if candidate_demand
        else None
    )
    waste_reduction = (
        (baseline_waste - candidate_waste) * Decimal(100) / baseline_waste
        if baseline_waste
        else None
    )
    fulfillment_difference = (
        candidate_rate - baseline_rate
        if candidate_rate is not None and baseline_rate is not None
        else None
    )
    waste_differences = [
        candidate.expired_kg - baseline.expired_kg
        for seed in range(42, 52)
        for baseline in summaries
        if baseline.seed == seed and baseline.policy == "baseline"
        for candidate in summaries
        if candidate.seed == seed and candidate.policy == "nirwaste"
    ]
    fulfillment_differences = [
        candidate.fulfillment_rate_percent - baseline.fulfillment_rate_percent
        for seed in range(42, 52)
        for baseline in summaries
        if baseline.seed == seed
        and baseline.policy == "baseline"
        and baseline.fulfillment_rate_percent is not None
        for candidate in summaries
        if candidate.seed == seed
        and candidate.policy == "nirwaste"
        and candidate.fulfillment_rate_percent is not None
    ]

    def median(values: list[Decimal]) -> Decimal | None:
        ordered = sorted(values)
        if not ordered:
            return None
        middle = len(ordered) // 2
        return (
            ordered[middle]
            if len(ordered) % 2
            else (ordered[middle - 1] + ordered[middle]) / Decimal(2)
        )

    passing_seeds = 0
    for seed in range(42, 52):
        seed_baseline = by_seed[seed]["baseline"]
        seed_candidate = by_seed[seed]["nirwaste"]
        baseline_seed_rate = seed_baseline.fulfillment_rate_percent
        candidate_seed_rate = seed_candidate.fulfillment_rate_percent
        if (
            seed_candidate.expired_kg < seed_baseline.expired_kg
            and baseline_seed_rate is not None
            and candidate_seed_rate is not None
            and candidate_seed_rate - baseline_seed_rate >= Decimal(-1)
        ):
            passing_seeds += 1
    critical = sum(row.critical_invariant_violations for row in summaries)
    acceptance = _policy_acceptance(
        baseline_waste_kg=baseline_waste,
        candidate_waste_kg=candidate_waste,
        fulfillment_difference_percentage_points=fulfillment_difference,
        critical_invariant_violations=critical,
    )
    result = {
        "protocol_version": "1.0",
        "configuration_sha256": config_hash,
        "dataset_manifest_hashes": [row["dataset_sha256"] for row in manifests],
        "simulations": len(summaries),
        "simulated_location_days": len(summaries) * PERIOD_DAYS,
        "scored_location_days": len(summaries) * EVALUATION_DAYS,
        "pooled": {
            "baseline_waste_kg": baseline_waste,
            "nirwaste_waste_kg": candidate_waste,
            "waste_difference_kg": candidate_waste - baseline_waste,
            "relative_waste_reduction_percent": waste_reduction,
            "baseline_fulfillment_percent": baseline_rate,
            "nirwaste_fulfillment_percent": candidate_rate,
            "fulfillment_difference_percentage_points": fulfillment_difference,
            "critical_invariant_violations": critical,
            "policy_acceptance": acceptance,
            "strictly_lower_waste_gate_passed": candidate_waste < baseline_waste,
            "fulfillment_tolerance_gate_passed": (
                fulfillment_difference >= Decimal(-1)
                if fulfillment_difference is not None
                else None
            ),
            "zero_critical_invariant_gate_passed": critical == 0,
            "median_paired_waste_difference_kg": median(waste_differences),
            "paired_waste_difference_range_kg": [
                min(waste_differences),
                max(waste_differences),
            ],
            "median_paired_fulfillment_difference_percentage_points": median(
                fulfillment_differences
            ),
            "paired_fulfillment_difference_range_percentage_points": [
                min(fulfillment_differences),
                max(fulfillment_differences),
            ],
            "seeds_meeting_quantitative_criteria": passing_seeds,
            "baseline_commitment_cost_idr": sum(
                row.commitment_cost_idr for row in baseline
            ),
            "nirwaste_commitment_cost_idr": sum(
                row.commitment_cost_idr for row in candidate
            ),
            "baseline_received_cost_idr": sum(
                row.received_cost_idr for row in baseline
            ),
            "nirwaste_received_cost_idr": sum(
                row.received_cost_idr for row in candidate
            ),
            "baseline_waste_cost_idr": sum(
                (row.waste_cost_idr for row in baseline), ZERO
            ),
            "nirwaste_waste_cost_idr": sum(
                (row.waste_cost_idr for row in candidate), ZERO
            ),
            "baseline_terminal_inventory_kg": sum(
                (row.terminal_inventory_kg for row in baseline), ZERO
            ),
            "nirwaste_terminal_inventory_kg": sum(
                (row.terminal_inventory_kg for row in candidate), ZERO
            ),
            "baseline_outstanding_inbound_kg": sum(
                (row.outstanding_inbound_kg for row in baseline), ZERO
            ),
            "nirwaste_outstanding_inbound_kg": sum(
                (row.outstanding_inbound_kg for row in candidate), ZERO
            ),
        },
        "artifact_sha256": {
            "daily_outcomes.csv": daily_hash,
            "per_seed_policy_results.csv": summary_hash,
            "paired_comparisons.csv": comparison_hash,
            "per_seed_item_results.csv": item_hash,
            "dataset_manifests.json": manifest_artifact_hash,
            "config.json": hashlib.sha256(
                (output / "config.json").read_bytes()
            ).hexdigest(),
        },
    }
    (output / "primary_results.json").write_text(
        json.dumps(result, indent=2, sort_keys=True, default=str) + "\n", "utf-8"
    )
    artifact_manifest = {
        name: hashlib.sha256(path.read_bytes()).hexdigest()
        for name, path in sorted(
            (path.name, path)
            for path in output.iterdir()
            if path.is_file() and path.name != "artifact_manifest.json"
        )
    }
    (output / "artifact_manifest.json").write_text(
        json.dumps(artifact_manifest, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bundle-root", type=Path, default=Path("../../data/processed")
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("../../data/processed/policy-evaluation/results"),
    )
    args = parser.parse_args()
    result = run_experiment(args.bundle_root.resolve(), args.output.resolve())
    print(json.dumps(result, indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
