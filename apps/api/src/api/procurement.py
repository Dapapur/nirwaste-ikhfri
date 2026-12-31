"""Deterministic bounded procurement search over immutable evidence."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
from uuid import UUID

from api.risk_engine import ForecastItemInput, LotInput, RiskProjection, project_risk

ZERO = Decimal(0)
MAX_CANDIDATES_PER_ITEM = 1000
PROCUREMENT_ALGORITHM_VERSION = "bounded-fefo-v1"


@dataclass(frozen=True, slots=True)
class ItemSearchInput:
    item_id: UUID
    forecast: ForecastItemInput
    lots: tuple[LotInput, ...]
    term_id: UUID | None
    supplier_id: UUID | None
    source_id: UUID | None
    pack_qty: Decimal | None
    min_order_qty: Decimal | None
    lead_days: int | None
    shelf_life_days: int | None
    unit_cost_idr: int | None
    max_order_qty: Decimal
    safety_target: Decimal


@dataclass(frozen=True, slots=True)
class CandidateResult:
    quantity: Decimal
    cost_idr: int
    arrival_on: date | None
    expiry_on: date | None
    projection: RiskProjection
    unmet: Decimal
    expiry_waste: Decimal
    safety_deficit: Decimal
    ending_stock: Decimal
    positive_candidate_exists: bool


def _candidate_projection(
    *,
    item: ItemSearchInput,
    cutoff: date,
    horizon_days: int,
    quantity: Decimal,
) -> CandidateResult:
    term_values = (
        item.pack_qty,
        item.min_order_qty,
        item.lead_days,
        item.shelf_life_days,
        item.unit_cost_idr,
        item.source_id,
    )
    if any(value is None for value in term_values):
        raise ValueError("supplier term is incomplete")
    if (
        item.lead_days is None
        or item.shelf_life_days is None
        or item.unit_cost_idr is None
        or item.source_id is None
    ):
        raise ValueError("supplier term is incomplete")
    arrival = cutoff + timedelta(days=item.lead_days)
    expiry = arrival + timedelta(days=item.shelf_life_days)
    lots = item.lots
    if quantity > ZERO:
        identity = UUID(
            bytes=sha256(f"{item.item_id}:{item.term_id}:{quantity}".encode()).digest()[
                :16
            ]
        )
        lots = (
            *lots,
            LotInput(
                item_id=item.item_id,
                unit=item.forecast.unit,
                source_id=item.source_id,
                quantity=quantity,
                expiry_on=expiry,
                eligibility="eligible",
                identity=identity,
                arrival_on=arrival,
                entity_kind="inbound",
            ),
        )
    result = project_risk(
        cutoff=cutoff,
        horizon_days=horizon_days,
        forecasts=(item.forecast,),
        lots=lots,
    )
    projection = result.items[0]
    if projection.status == "unknown" or projection.unmet_qty is None:
        raise ValueError("forecast or inventory evidence is unavailable")
    ending = projection.ending_usable_qty or ZERO
    cost = quantity * item.unit_cost_idr
    return CandidateResult(
        quantity,
        int(cost),
        arrival,
        expiry,
        result,
        projection.unmet_qty,
        projection.projected_expired_qty or ZERO,
        max(ZERO, item.safety_target - ending),
        ending,
        False,
    )


def select_candidate(
    *,
    item: ItemSearchInput,
    cutoff: date,
    horizon_days: int,
    budget_idr: int,
) -> CandidateResult | None:
    """Select one bounded pack-multiple candidate by the approved lexicographic rule."""
    if item.forecast.status != "available":
        return None
    if item.max_order_qty <= ZERO:
        raise ValueError("max_order_qty must be positive")
    if any(
        value is None
        for value in (
            item.pack_qty,
            item.min_order_qty,
            item.lead_days,
            item.shelf_life_days,
            item.unit_cost_idr,
            item.source_id,
            item.term_id,
            item.supplier_id,
        )
    ):
        return None
    if item.pack_qty is None or item.min_order_qty is None:
        return None
    if item.pack_qty <= ZERO or item.min_order_qty <= ZERO:
        return None
    if item.lead_days is None or item.lead_days >= horizon_days:
        return None
    if item.shelf_life_days is None or item.shelf_life_days <= 0:
        return None
    if item.unit_cost_idr is None or item.unit_cost_idr < 0:
        return None

    steps = int(item.max_order_qty // item.pack_qty)
    if steps > MAX_CANDIDATES_PER_ITEM:
        raise ValueError("configured order bound exceeds candidate search limit")
    candidates = [ZERO]
    candidates.extend(
        item.pack_qty * step
        for step in range(1, steps + 1)
        if item.pack_qty * step >= item.min_order_qty
    )
    valid: list[CandidateResult] = []
    for quantity in candidates:
        cost = quantity * item.unit_cost_idr
        if cost != cost.to_integral_value():
            continue
        candidate = _candidate_projection(
            item=item,
            cutoff=cutoff,
            horizon_days=horizon_days,
            quantity=quantity,
        )
        if candidate.cost_idr <= budget_idr:
            valid.append(candidate)
    if not valid:
        return None
    positive_candidate_exists = any(row.quantity > ZERO for row in valid)
    ranked = min(
        valid,
        key=lambda row: (
            row.unmet,
            row.expiry_waste,
            row.safety_deficit,
            row.cost_idr,
            row.quantity,
        ),
    )
    return CandidateResult(
        quantity=ranked.quantity,
        cost_idr=ranked.cost_idr,
        arrival_on=ranked.arrival_on,
        expiry_on=ranked.expiry_on,
        projection=ranked.projection,
        unmet=ranked.unmet,
        expiry_waste=ranked.expiry_waste,
        safety_deficit=ranked.safety_deficit,
        ending_stock=ranked.ending_stock,
        positive_candidate_exists=positive_candidate_exists,
    )
