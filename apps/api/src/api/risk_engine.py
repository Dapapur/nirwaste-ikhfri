"""Deterministic daily FEFO projections over immutable snapshot inputs."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, localcontext
from uuid import UUID

RISK_ALGORITHM_VERSION = "daily-fefo-v1"
ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class ForecastPointInput:
    period: date
    quantity: Decimal
    unit: str
    target_kind: str
    granularity: str


@dataclass(frozen=True, slots=True)
class ForecastItemInput:
    item_id: UUID
    status: str
    unit: str
    target_kind: str | None
    granularity: str | None
    points: tuple[ForecastPointInput, ...]


@dataclass(frozen=True, slots=True)
class LotInput:
    item_id: UUID
    unit: str
    source_id: UUID
    quantity: Decimal
    expiry_on: date | None
    eligibility: str
    identity: UUID
    received_on: date | None = None
    arrival_on: date | None = None
    entity_kind: str = "batch"


@dataclass(frozen=True, slots=True)
class DayProjection:
    item_id: UUID
    period: date
    demand_qty: Decimal
    fulfilled_qty: Decimal
    unmet_qty: Decimal


@dataclass(frozen=True, slots=True)
class LotProjection:
    lot: LotInput
    starting_physical_qty: Decimal
    starting_usable_qty: Decimal
    projected_received_qty: Decimal | None
    fulfilled_qty: Decimal | None
    projected_expired_qty: Decimal | None
    ending_physical_qty: Decimal | None
    ending_usable_qty: Decimal | None
    status: str
    limitations: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ItemProjection:
    item_id: UUID
    status: str
    unit: str
    target_kind: str | None
    granularity: str | None
    demand_qty: Decimal | None
    fulfilled_qty: Decimal | None
    unmet_qty: Decimal | None
    starting_physical_qty: Decimal
    starting_usable_qty: Decimal
    projected_inbound_qty: Decimal | None
    projected_expired_qty: Decimal | None
    ending_physical_qty: Decimal | None
    ending_usable_qty: Decimal | None
    limitations: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RiskProjection:
    status: str
    items: tuple[ItemProjection, ...]
    days: tuple[DayProjection, ...]
    lots: tuple[LotProjection, ...]
    limitations: tuple[str, ...]


@dataclass(slots=True)
class _MutableLot:
    lot: LotInput
    physical: Decimal
    usable: Decimal
    starting_physical: Decimal
    starting_usable: Decimal
    received: Decimal = ZERO
    fulfilled: Decimal = ZERO
    expired: Decimal = ZERO
    limitations: set[str] = field(default_factory=set)
    status: str = "not_projected_at_risk"


def _project_risk(
    *,
    cutoff: date,
    horizon_days: int,
    forecasts: tuple[ForecastItemInput, ...],
    lots: tuple[LotInput, ...],
) -> RiskProjection:
    """Project demand against snapshot batches and confirmed inbound only.

    Expiry is evaluated at the start of its date, before that day's arrivals and
    demand. Receipt dates before the cutoff are available at the cutoff.
    """
    if isinstance(horizon_days, bool) or not 1 <= horizon_days <= 30:
        raise ValueError("horizon_days must be between 1 and 30")
    forecast_by_item = {row.item_id: row for row in forecasts}
    if len(forecast_by_item) != len(forecasts):
        raise ValueError("forecast items must be unique")
    lot_keys = [(row.entity_kind, row.identity) for row in lots]
    if len(set(lot_keys)) != len(lot_keys):
        raise ValueError("snapshot lots must be unique")
    for lot in lots:
        if lot.entity_kind not in {"batch", "inbound"} or lot.quantity < ZERO:
            raise ValueError("invalid snapshot lot")
        if not lot.quantity.is_finite():
            raise ValueError("snapshot quantities must be finite")
    if any(row.status not in {"available", "unavailable"} for row in forecasts):
        raise ValueError("forecast item status must be available or unavailable")

    all_items = sorted(
        set(forecast_by_item) | {row.item_id for row in lots},
        key=lambda value: value.int,
    )
    end_exclusive = cutoff + timedelta(days=horizon_days)
    dates = tuple(cutoff + timedelta(days=offset) for offset in range(horizon_days))
    output_items: list[ItemProjection] = []
    output_days: list[DayProjection] = []
    output_lots: list[LotProjection] = []
    all_limitations: set[str] = {
        "projected_not_recorded_waste",
        "not_food_safety_certification",
        "future_actual_demand_not_used",
    }

    for item_id in all_items:
        forecast = forecast_by_item.get(item_id)
        item_lots = [row for row in lots if row.item_id == item_id]
        unit = forecast.unit if forecast else (item_lots[0].unit if item_lots else "")
        if any(row.unit != unit for row in item_lots):
            raise ValueError("snapshot lot unit does not match forecast item unit")
        if forecast is None or forecast.status != "available":
            reason = "forecast_unavailable"
            for row in item_lots:
                starting_physical = row.quantity if row.entity_kind == "batch" else ZERO
                starting_usable = (
                    row.quantity
                    if row.entity_kind == "batch"
                    and row.eligibility == "eligible"
                    and row.expiry_on is not None
                    and row.expiry_on > cutoff
                    else ZERO
                )
                output_lots.append(
                    LotProjection(
                        row,
                        starting_physical,
                        starting_usable,
                        None,
                        None,
                        None,
                        None,
                        None,
                        "unavailable",
                        (reason,),
                    )
                )
            output_items.append(
                ItemProjection(
                    item_id,
                    "unknown",
                    unit,
                    forecast.target_kind if forecast else None,
                    forecast.granularity if forecast else None,
                    None,
                    None,
                    None,
                    sum(
                        (r.quantity for r in item_lots if r.entity_kind == "batch"),
                        ZERO,
                    ),
                    sum(
                        (
                            r.quantity
                            for r in item_lots
                            if r.entity_kind == "batch"
                            and r.eligibility == "eligible"
                            and r.expiry_on is not None
                            and r.expiry_on > cutoff
                        ),
                        ZERO,
                    ),
                    None,
                    None,
                    None,
                    None,
                    (reason,),
                )
            )
            all_limitations.add(reason)
            continue

        if forecast.target_kind is None or forecast.granularity != "day":
            raise ValueError(
                "available forecast must define target semantics and daily granularity"
            )
        if len(forecast.points) != horizon_days:
            raise ValueError(
                "available forecast must have exactly one point per horizon day"
            )
        if tuple(row.period for row in forecast.points) != dates:
            raise ValueError(
                "forecast points must exactly match the cutoff and horizon"
            )
        for point in forecast.points:
            if (
                point.unit != unit
                or point.target_kind != forecast.target_kind
                or point.granularity != "day"
                or not point.quantity.is_finite()
                or point.quantity < ZERO
            ):
                raise ValueError("forecast point semantics or quantity are invalid")

        states: dict[tuple[str, UUID], _MutableLot] = {}
        for row in item_lots:
            is_batch = row.entity_kind == "batch"
            start_physical = row.quantity if is_batch else ZERO
            is_current_eligible = (
                is_batch
                and row.eligibility == "eligible"
                and row.expiry_on is not None
                and row.expiry_on > cutoff
            )
            start_usable = row.quantity if is_current_eligible else ZERO
            state = _MutableLot(
                row, start_physical, start_usable, start_physical, start_usable
            )
            if row.eligibility not in {"eligible", "blocked"} or row.expiry_on is None:
                state.status = "unknown"
                state.limitations.add("eligibility_or_expiry_unknown")
            elif row.entity_kind == "inbound" and row.expiry_on <= cutoff:
                state.status = "already_expired"
                state.limitations.add("inbound_expired_before_cutoff")
            elif is_batch and row.expiry_on <= cutoff:
                state.status = "already_expired"
                state.limitations.add("already_expired_at_cutoff")
            states[(row.entity_kind, row.identity)] = state

        item_day_rows: list[DayProjection] = []
        for period, point in zip(dates, forecast.points, strict=True):
            # Expire at start of date before arrival or consumption.
            for state in states.values():
                row = state.lot
                if (
                    row.expiry_on is not None
                    and row.expiry_on == period
                    and row.expiry_on > cutoff
                    and row.eligibility in {"eligible", "blocked"}
                    and state.physical > ZERO
                ):
                    expired = state.physical
                    state.expired += expired
                    state.physical = ZERO
                    state.usable = ZERO
                    state.status = "at_risk" if expired > ZERO else state.status

            # Snapshot inbound is confirmed. Past due inbound is available at cutoff.
            for state in states.values():
                row = state.lot
                if row.entity_kind != "inbound":
                    continue
                arrival = row.arrival_on or cutoff
                effective_arrival = max(arrival, cutoff)
                if effective_arrival == period and state.received == ZERO:
                    if row.expiry_on is not None and row.expiry_on <= cutoff:
                        state.status = "already_expired"
                        state.limitations.add("inbound_expired_before_cutoff")
                        continue
                    state.received = row.quantity
                    state.physical += row.quantity
                    if row.expiry_on is None or row.eligibility != "eligible":
                        state.status = "unknown"
                        state.limitations.add("inbound_eligibility_or_expiry_unknown")
                    elif row.expiry_on > period:
                        state.usable += row.quantity
                    else:
                        state.expired += row.quantity
                        state.physical -= row.quantity
                        state.status = "already_expired"

            remaining_demand = point.quantity
            candidates = sorted(
                (
                    state
                    for state in states.values()
                    if state.usable > ZERO
                    and state.lot.expiry_on is not None
                    and state.lot.expiry_on > period
                ),
                key=lambda state: (
                    state.lot.expiry_on,
                    state.lot.received_on or state.lot.arrival_on or cutoff,
                    state.lot.identity.int,
                ),
            )
            fulfilled = ZERO
            for state in candidates:
                taken = min(state.usable, remaining_demand)
                state.usable -= taken
                state.physical -= taken
                state.fulfilled += taken
                fulfilled += taken
                remaining_demand -= taken
                if remaining_demand == ZERO:
                    break
            item_day_rows.append(
                DayProjection(
                    item_id, period, point.quantity, fulfilled, remaining_demand
                )
            )
        output_days.extend(item_day_rows)

        # Expirations exactly at horizon end are outside the evaluated dates.
        for state in states.values():
            row = state.lot
            if (
                row.entity_kind == "inbound"
                and state.received == ZERO
                and row.arrival_on is not None
                and row.arrival_on >= end_exclusive
                and row.expiry_on is not None
                and row.eligibility == "eligible"
            ):
                state.status = "outside_horizon"
            if state.physical > ZERO:
                if row.expiry_on is None or row.eligibility not in {
                    "eligible",
                    "blocked",
                }:
                    state.status = "unknown"
                elif row.expiry_on <= cutoff:
                    state.status = "already_expired"
                elif row.expiry_on >= end_exclusive:
                    state.status = "outside_horizon"
                elif row.eligibility == "eligible" and state.expired == ZERO:
                    state.status = "not_projected_at_risk"
            output_lots.append(
                LotProjection(
                    row,
                    state.starting_physical,
                    state.starting_usable,
                    state.received,
                    state.fulfilled,
                    state.expired,
                    state.physical,
                    state.usable,
                    state.status,
                    tuple(sorted(state.limitations)),
                )
            )

        demand_total = sum((row.demand_qty for row in item_day_rows), ZERO)
        fulfilled_total = sum((row.fulfilled_qty for row in item_day_rows), ZERO)
        unmet_total = sum((row.unmet_qty for row in item_day_rows), ZERO)
        item_expired = sum((row.expired for row in states.values()), ZERO)
        ending_physical = sum((row.physical for row in states.values()), ZERO)
        ending_usable = sum((row.usable for row in states.values()), ZERO)
        starting_physical = sum(
            (row.starting_physical for row in states.values()), ZERO
        )
        starting_usable = sum((row.starting_usable for row in states.values()), ZERO)
        received = sum((row.received for row in states.values()), ZERO)
        if (
            starting_physical + received
            != fulfilled_total + item_expired + ending_physical
        ):
            raise AssertionError("physical inventory mass balance failed")
        limitations = sorted(
            {note for row in states.values() for note in row.limitations}
        )
        item_status = (
            "at_risk"
            if item_expired > ZERO
            else "unknown"
            if any(row.status == "unknown" for row in states.values())
            else "outside_horizon"
            if any(row.status == "outside_horizon" for row in states.values())
            else "not_projected_at_risk"
        )
        output_items.append(
            ItemProjection(
                item_id,
                item_status,
                unit,
                forecast.target_kind,
                forecast.granularity,
                demand_total,
                fulfilled_total,
                unmet_total,
                starting_physical,
                starting_usable,
                received,
                item_expired,
                ending_physical,
                ending_usable,
                tuple(limitations),
            )
        )
        all_limitations.update(limitations)

    overall_status = (
        "unavailable"
        if output_items and all(row.status == "unknown" for row in output_items)
        else "partial"
        if any(row.status == "unknown" for row in output_items)
        else "available"
    )
    return RiskProjection(
        overall_status,
        tuple(output_items),
        tuple(output_days),
        tuple(output_lots),
        tuple(sorted(all_limitations)),
    )


def project_risk(
    *,
    cutoff: date,
    horizon_days: int,
    forecasts: tuple[ForecastItemInput, ...],
    lots: tuple[LotInput, ...],
) -> RiskProjection:
    """Run projections with enough Decimal precision for persisted quantities."""
    with localcontext() as context:
        context.prec = 64
        return _project_risk(
            cutoff=cutoff,
            horizon_days=horizon_days,
            forecasts=forecasts,
            lots=lots,
        )
