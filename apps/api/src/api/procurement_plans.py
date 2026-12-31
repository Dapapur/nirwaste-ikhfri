"""Persisted procurement plans over immutable snapshot and forecast evidence."""

import re
from datetime import timedelta
from decimal import Decimal
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.auth import DatabaseSession, require_csrf, require_membership, require_operator
from api.idempotency import finish_request, start_request
from api.models import (
    AnalysisSnapshot,
    ForecastPointRecord,
    ForecastRun,
    ForecastRunSource,
    Item,
    Location,
    Membership,
    ProcurementPlan,
    ProcurementPlanForecast,
    ProcurementPlanLine,
    RiskReport,
    RiskReportForecast,
    SnapshotBatch,
    SnapshotInbound,
    SnapshotItem,
    SnapshotSupplierTerm,
)
from api.procurement import (
    MAX_CANDIDATES_PER_ITEM,
    PROCUREMENT_ALGORITHM_VERSION,
    ItemSearchInput,
    select_candidate,
)
from api.risk_engine import (
    ForecastItemInput,
    ForecastPointInput,
    LotInput,
    project_risk,
)

router = APIRouter(prefix="/api/v1/locations/{location_id}")
ZERO = Decimal(0)
MAX_PLAN_CANDIDATES = 500
MAX_PLAN_LOTS = 5_000
MAX_LOTS_PER_ITEM = 200
DECIMAL_INPUT = re.compile(r"(?:0|[1-9][0-9]{0,14})(?:\.[0-9]{1,3})?")


class ProcurementPlanCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: UUID
    risk_report_id: UUID
    forecast_ids: list[UUID] = Field(min_length=1, max_length=100)
    budget_idr: int = Field(ge=0, strict=True)
    item_priority: list[UUID] = Field(min_length=1, max_length=100)
    safety_stock_targets: dict[UUID, Decimal] = Field(
        default_factory=dict, max_length=100
    )
    order_bounds: dict[UUID, Decimal] = Field(min_length=1, max_length=100)

    @field_validator("safety_stock_targets", "order_bounds", mode="before")
    @classmethod
    def require_decimal_strings(cls, value: dict[UUID, str]) -> dict[UUID, Decimal]:
        if not isinstance(value, dict) or any(
            not isinstance(quantity, str) or DECIMAL_INPUT.fullmatch(quantity) is None
            for quantity in value.values()
        ):
            raise ValueError("quantities must be decimal strings")
        return {item_id: Decimal(quantity) for item_id, quantity in value.items()}

    @field_validator("safety_stock_targets", "order_bounds")
    @classmethod
    def validate_decimal_map(cls, value: dict[UUID, Decimal]) -> dict[UUID, Decimal]:
        for quantity in value.values():
            if (
                not quantity.is_finite()
                or quantity < ZERO
                or quantity != quantity.quantize(Decimal("0.001"))
            ):
                raise ValueError("quantities must be finite and non-negative")
        return value


def _decimal(value: Decimal | None) -> str | None:
    if value is None:
        return None
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in {"-0", ""} else text


def _forecast_items(
    db: Session,
    snapshot: AnalysisSnapshot,
    runs: list[ForecastRun],
) -> tuple[dict[UUID, ForecastItemInput], dict[UUID, UUID]]:
    results: dict[UUID, ForecastItemInput] = {}
    run_for_item: dict[UUID, UUID] = {}
    for run in runs:
        item_results = {UUID(str(row["item_id"])): row for row in run.item_results}
        for item_id, result in item_results.items():
            if item_id in results:
                raise HTTPException(422, "Forecast item series overlap")
            snapshot_item = db.get(
                SnapshotItem, (snapshot.id, snapshot.location_id, item_id)
            )
            if snapshot_item is None:
                raise HTTPException(
                    422, "Forecast item is not in the selected snapshot"
                )
            rows = list(
                db.scalars(
                    select(ForecastPointRecord)
                    .where(
                        ForecastPointRecord.forecast_id == run.id,
                        ForecastPointRecord.location_id == snapshot.location_id,
                        ForecastPointRecord.item_id == item_id,
                    )
                    .order_by(ForecastPointRecord.period)
                )
            )
            target_kind = result.get("target_kind")
            granularity = result.get("granularity")
            status = str(result.get("status", "unavailable"))
            if status == "available" and (
                any(row.unit != snapshot_item.unit for row in rows)
                or any(
                    row.target_kind != target_kind or row.granularity != "day"
                    for row in rows
                )
                or len(rows) != run.horizon_days
                or tuple(row.period for row in rows)
                != tuple(
                    run.cutoff + timedelta(days=i) for i in range(run.horizon_days)
                )
            ):
                raise HTTPException(
                    422, "Forecast evidence does not cover the declared horizon"
                )
            results[item_id] = ForecastItemInput(
                item_id=item_id,
                status=status,
                unit=snapshot_item.unit,
                target_kind=str(target_kind) if target_kind is not None else None,
                granularity=str(granularity) if granularity is not None else None,
                points=tuple(
                    ForecastPointInput(
                        period=row.period,
                        quantity=row.quantity,
                        unit=row.unit,
                        target_kind=row.target_kind,
                        granularity=row.granularity,
                    )
                    for row in rows
                ),
            )
            run_for_item[item_id] = run.id
    return results, run_for_item


def _snapshot_lots(
    db: Session, snapshot: AnalysisSnapshot
) -> dict[UUID, tuple[LotInput, ...]]:
    lots: dict[UUID, list[LotInput]] = {}
    batches = list(
        db.scalars(
            select(SnapshotBatch)
            .where(
                SnapshotBatch.snapshot_id == snapshot.id,
                SnapshotBatch.location_id == snapshot.location_id,
            )
            .order_by(SnapshotBatch.batch_id)
            .limit(MAX_PLAN_LOTS + 1)
        )
    )
    inbounds = list(
        db.scalars(
            select(SnapshotInbound)
            .where(
                SnapshotInbound.snapshot_id == snapshot.id,
                SnapshotInbound.location_id == snapshot.location_id,
            )
            .order_by(SnapshotInbound.inbound_id)
            .limit(MAX_PLAN_LOTS + 1)
        )
    )
    if len(batches) + len(inbounds) > MAX_PLAN_LOTS:
        raise HTTPException(
            422, "Snapshot exceeds the procurement simulation lot limit"
        )
    for row in batches:
        lots.setdefault(row.item_id, []).append(
            LotInput(
                item_id=row.item_id,
                unit=row.unit,
                source_id=row.source_id,
                quantity=row.physical_qty,
                expiry_on=row.expiry_on,
                eligibility=row.eligibility,
                identity=row.batch_id,
                received_on=row.received_on,
            )
        )
    for row in inbounds:
        lots.setdefault(row.item_id, []).append(
            LotInput(
                item_id=row.item_id,
                unit=row.unit,
                source_id=row.source_id,
                quantity=row.quantity,
                expiry_on=row.expiry_on,
                eligibility="eligible",
                identity=row.inbound_id,
                arrival_on=row.arrival_on,
                entity_kind="inbound",
            )
        )
    return {item_id: tuple(rows) for item_id, rows in lots.items()}


def _run_evidence(
    db: Session, runs: list[ForecastRun], location_id: int
) -> list[dict[str, Any]]:
    evidence = []
    for run in runs:
        sources = list(
            db.scalars(
                select(ForecastRunSource.source_id)
                .where(
                    ForecastRunSource.forecast_id == run.id,
                    ForecastRunSource.location_id == location_id,
                )
                .order_by(ForecastRunSource.source_id)
            )
        )
        evidence.append(
            {
                "forecast_id": str(run.id),
                "model": run.model,
                "model_version": run.model_version,
                "provisional": run.provisional,
                "status": run.status,
                "cutoff": run.cutoff.isoformat(),
                "horizon_days": run.horizon_days,
                "source_ids": [str(source_id) for source_id in sources],
            }
        )
    return evidence


def _line_payload(row: ProcurementPlanLine) -> dict[str, Any]:
    return {
        "item_id": str(row.item_id),
        "status": row.status,
        "supplier_id": str(row.supplier_id) if row.supplier_id else None,
        "supplier_term_id": str(row.term_id) if row.term_id else None,
        "supplier_source_id": str(row.supplier_source_id)
        if row.supplier_source_id
        else None,
        "forecast_id": str(row.forecast_id) if row.forecast_id else None,
        "model": row.model,
        "model_version": row.model_version,
        "provisional": row.provisional,
        "target_kind": row.target_kind,
        "unit": row.unit,
        "quantity": _decimal(row.quantity),
        "pack_qty": _decimal(row.pack_qty),
        "min_order_qty": _decimal(row.min_order_qty),
        "max_order_qty": _decimal(row.max_order_qty),
        "lead_days": row.lead_days,
        "arrival_on": row.arrival_on.isoformat() if row.arrival_on else None,
        "expiry_on": row.expiry_on.isoformat() if row.expiry_on else None,
        "unit_cost_idr": row.unit_cost_idr,
        "cost_idr": row.cost_idr,
        "projected_unmet_demand": _decimal(row.projected_unmet_demand),
        "residual_shortage": _decimal(row.residual_shortage),
        "projected_expiry_waste": _decimal(row.projected_expiry_waste),
        "safety_stock_deficit": _decimal(row.safety_stock_deficit),
        "ending_stock": _decimal(row.ending_stock),
        "limitations": row.limitations,
    }


def _plan_response(db: Session, plan: ProcurementPlan) -> dict[str, Any]:
    location = db.get(Location, plan.location_id)
    if location is None:
        raise RuntimeError("Procurement plan location disappeared")
    return {
        "plan_id": str(plan.id),
        "location_id": str(location.public_id),
        "snapshot_id": str(plan.snapshot_id),
        "risk_report_id": str(plan.risk_report_id),
        "location_revision": plan.snapshot_revision,
        "cutoff": plan.cutoff.isoformat(),
        "horizon_days": plan.horizon_days,
        "algorithm_version": plan.algorithm_version,
        "budget_idr": plan.budget_idr,
        "remaining_budget_idr": plan.remaining_budget_idr,
        "currency": "IDR",
        "status": plan.status,
        "item_priority": plan.item_priority,
        "safety_stock_targets": plan.safety_stock_targets,
        "order_bounds": plan.order_bounds,
        "forecasts": plan.forecast_evidence,
        "lines": sorted(
            (
                _line_payload(row)
                for row in db.scalars(
                    select(ProcurementPlanLine).where(
                        ProcurementPlanLine.plan_id == plan.id
                    )
                )
            ),
            key=lambda row: plan.item_priority.index(row["item_id"]),
        ),
        "total_cost_idr": sum(
            row.cost_idr
            for row in db.scalars(
                select(ProcurementPlanLine).where(
                    ProcurementPlanLine.plan_id == plan.id
                )
            )
        ),
        "limitations": plan.limitations,
    }


@router.post(
    "/procurement-plans", status_code=201, dependencies=[Depends(require_csrf)]
)
def create_procurement_plan(
    location_id: UUID,
    body: ProcurementPlanCreate,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    if len(set(body.forecast_ids)) != len(body.forecast_ids):
        raise HTTPException(422, "forecast_ids must not contain duplicates")
    if len(set(body.item_priority)) != len(body.item_priority):
        raise HTTPException(422, "item_priority must not contain duplicates")
    if any(quantity <= ZERO for quantity in body.order_bounds.values()):
        raise HTTPException(422, "order bounds must be positive")
    record, replay = start_request(
        db,
        membership,
        f"/api/v1/locations/{location_id}/procurement-plans",
        idempotency_key,
        body.model_dump(mode="json"),
    )
    if replay is not None:
        return replay
    snapshot = db.scalar(
        select(AnalysisSnapshot).where(
            AnalysisSnapshot.id == body.snapshot_id,
            AnalysisSnapshot.location_id == membership.location_id,
        )
    )
    if snapshot is None:
        raise HTTPException(404, "Snapshot not found")
    risk_report = db.scalar(
        select(RiskReport).where(
            RiskReport.id == body.risk_report_id,
            RiskReport.location_id == membership.location_id,
            RiskReport.snapshot_id == snapshot.id,
        )
    )
    if risk_report is None:
        raise HTTPException(404, "Risk report not found for this snapshot")
    runs = list(
        db.scalars(
            select(ForecastRun)
            .where(
                ForecastRun.id.in_(body.forecast_ids),
                ForecastRun.location_id == membership.location_id,
                ForecastRun.snapshot_id == snapshot.id,
            )
            .order_by(ForecastRun.id)
        )
    )
    if len(runs) != len(body.forecast_ids):
        raise HTTPException(404, "Forecast not found for this snapshot")
    if any(
        row.cutoff != snapshot.demand_cutoff
        or row.horizon_days != runs[0].horizon_days
        or row.cutoff != risk_report.cutoff
        or row.horizon_days != risk_report.horizon_days
        for row in runs
    ):
        raise HTTPException(422, "Forecasts must share snapshot cutoff and horizon")
    report_forecast_ids = set(
        db.scalars(
            select(RiskReportForecast.forecast_id).where(
                RiskReportForecast.risk_report_id == risk_report.id,
                RiskReportForecast.location_id == membership.location_id,
            )
        )
    )
    if report_forecast_ids != set(body.forecast_ids):
        raise HTTPException(
            422, "Risk report must reference exactly the supplied forecasts"
        )
    snapshot_items = list(
        db.scalars(
            select(SnapshotItem)
            .where(
                SnapshotItem.snapshot_id == snapshot.id,
                SnapshotItem.location_id == snapshot.location_id,
            )
            .order_by(SnapshotItem.item_id)
        )
    )
    item_ids = {row.item_id for row in snapshot_items}
    if set(body.item_priority) != item_ids:
        raise HTTPException(
            422, "item_priority must contain every snapshot item exactly once"
        )
    if set(body.order_bounds) != item_ids or not set(
        body.safety_stock_targets
    ).issubset(item_ids):
        raise HTTPException(
            422,
            "order bounds must cover every snapshot item; safety targets must be in scope",
        )
    if set(body.forecast_ids) != {row.id for row in runs}:
        raise HTTPException(
            422, "Every forecast must belong to this location and snapshot"
        )
    forecast_inputs, run_for_item = _forecast_items(db, snapshot, runs)
    if set(forecast_inputs) != item_ids:
        raise HTTPException(
            422, "Forecasts must cover every snapshot item exactly once"
        )
    max_candidates = 0
    for item_id in item_ids:
        term = db.scalar(
            select(SnapshotSupplierTerm).where(
                SnapshotSupplierTerm.snapshot_id == snapshot.id,
                SnapshotSupplierTerm.location_id == snapshot.location_id,
                SnapshotSupplierTerm.item_id == item_id,
            )
        )
        if term is not None and term.pack_qty > ZERO:
            max_candidates += int(body.order_bounds[item_id] // term.pack_qty)
            if (
                int(body.order_bounds[item_id] // term.pack_qty)
                > MAX_CANDIDATES_PER_ITEM
            ):
                raise HTTPException(
                    422, "Configured order bound exceeds candidate search limit"
                )
    if max_candidates > MAX_PLAN_CANDIDATES:
        raise HTTPException(422, "Configured order bounds exceed plan search limit")

    plan = ProcurementPlan(
        location_id=membership.location_id,
        snapshot_id=snapshot.id,
        risk_report_id=risk_report.id,
        algorithm_version=PROCUREMENT_ALGORITHM_VERSION,
        actor_id=membership.user_id,
        snapshot_revision=snapshot.revision,
        cutoff=snapshot.demand_cutoff,
        horizon_days=runs[0].horizon_days,
        budget_idr=body.budget_idr,
        remaining_budget_idr=body.budget_idr,
        item_priority=[str(item_id) for item_id in body.item_priority],
        safety_stock_targets={
            str(k): _decimal(v) or "0" for k, v in body.safety_stock_targets.items()
        },
        order_bounds={str(k): _decimal(v) or "0" for k, v in body.order_bounds.items()},
        forecast_evidence=_run_evidence(db, runs, membership.location_id),
        limitations=[
            "sequential_priority_heuristic_not_global_optimum",
            "no_supplier_order_or_payment_created",
            "terminal_stock_and_waste_beyond_forecast_horizon_unknown",
            "projected_quantities_are_not_recorded_waste",
            "supplier_price_is_snapshot_evidence_not_a_quote_or_purchase_commitment",
        ],
        status="feasible",
    )
    db.add(plan)
    db.flush()
    db.add_all(
        ProcurementPlanForecast(
            plan_id=plan.id,
            location_id=membership.location_id,
            forecast_id=run.id,
            model=run.model,
            model_version=run.model_version,
            provisional=run.provisional,
            forecast_status=run.status,
            source_ids=[
                str(source_id)
                for source_id in db.scalars(
                    select(ForecastRunSource.source_id).where(
                        ForecastRunSource.forecast_id == run.id,
                        ForecastRunSource.location_id == membership.location_id,
                    )
                )
            ],
        )
        for run in runs
    )
    lots_by_item = _snapshot_lots(db, snapshot)
    if any(len(rows) > MAX_LOTS_PER_ITEM for rows in lots_by_item.values()):
        raise HTTPException(
            422, "Snapshot item exceeds the procurement simulation lot limit"
        )
    remaining_budget = body.budget_idr
    line_rows: list[ProcurementPlanLine] = []
    for item_id in body.item_priority:
        snapshot_item = next(row for row in snapshot_items if row.item_id == item_id)
        forecast = forecast_inputs[item_id]
        run = next(row for row in runs if row.id == run_for_item[item_id])
        item = db.get(Item, item_id)
        if item is None or item.location_id != membership.location_id:
            raise HTTPException(404, "Item not found")
        term = db.scalar(
            select(SnapshotSupplierTerm).where(
                SnapshotSupplierTerm.snapshot_id == snapshot.id,
                SnapshotSupplierTerm.location_id == snapshot.location_id,
                SnapshotSupplierTerm.item_id == item_id,
            )
        )
        limitations: list[str] = []
        candidate = None
        base = None
        if forecast.status == "available":
            try:
                base_projection = project_risk(
                    cutoff=snapshot.demand_cutoff,
                    horizon_days=run.horizon_days,
                    forecasts=(forecast,),
                    lots=lots_by_item.get(item_id, ()),
                ).items[0]
                if base_projection.status == "unknown":
                    limitations.append("inventory_or_forecast_projection_unavailable")
                else:
                    base = base_projection
            except ValueError as exc:
                raise HTTPException(
                    422, "Snapshot inputs are invalid for procurement"
                ) from exc
            if term is not None and base is not None:
                search = ItemSearchInput(
                    item_id=item_id,
                    forecast=forecast,
                    lots=lots_by_item.get(item_id, ()),
                    term_id=term.term_id,
                    supplier_id=term.supplier_id,
                    source_id=term.source_id,
                    pack_qty=term.pack_qty,
                    min_order_qty=term.min_order_qty,
                    lead_days=term.lead_days,
                    shelf_life_days=term.shelf_life_days,
                    unit_cost_idr=term.unit_cost,
                    max_order_qty=body.order_bounds[item_id],
                    safety_target=body.safety_stock_targets.get(item_id, ZERO),
                )
                try:
                    candidate = select_candidate(
                        item=search,
                        cutoff=snapshot.demand_cutoff,
                        horizon_days=run.horizon_days,
                        budget_idr=remaining_budget,
                    )
                except ValueError as exc:
                    raise HTTPException(422, str(exc)) from exc
            elif term is None:
                limitations.append("active_supplier_term_unavailable")
        else:
            limitations.append("forecast_unavailable")

        if candidate is None:
            status = (
                "unavailable"
                if base is None or term is None
                else "no_feasible_positive_order"
            )
            quantity = ZERO
            cost = 0
            arrival_on = None
            expiry_on = None
            unmet = base.unmet_qty if base else None
            waste = base.projected_expired_qty if base else None
            ending = base.ending_usable_qty if base else None
            safety_deficit = (
                max(ZERO, body.safety_stock_targets.get(item_id, ZERO) - ending)
                if ending is not None
                else None
            )
            if term is not None and base is not None:
                limitations.append(
                    "no_feasible_positive_order_within_constraints_and_budget"
                )
        else:
            status = (
                "recommended"
                if candidate.quantity > ZERO
                else "no_order"
                if candidate.positive_candidate_exists
                else "no_feasible_positive_order"
            )
            quantity = candidate.quantity
            cost = candidate.cost_idr
            arrival_on = candidate.arrival_on if quantity > ZERO else None
            expiry_on = candidate.expiry_on if quantity > ZERO else None
            unmet = candidate.unmet
            waste = candidate.expiry_waste
            ending = candidate.ending_stock
            safety_deficit = candidate.safety_deficit
            if quantity > ZERO:
                remaining_budget -= cost
                limitations.append(
                    "shortage_before_supplier_arrival_cannot_be_resolved_by_order"
                )
        line_rows.append(
            ProcurementPlanLine(
                plan_id=plan.id,
                location_id=membership.location_id,
                item_id=item_id,
                term_id=term.term_id if term else None,
                supplier_id=term.supplier_id if term else None,
                supplier_source_id=term.source_id if term else None,
                unit=snapshot_item.unit,
                status=status,
                quantity=quantity,
                pack_qty=term.pack_qty if term else None,
                min_order_qty=term.min_order_qty if term else None,
                max_order_qty=body.order_bounds[item_id],
                lead_days=term.lead_days if term else None,
                arrival_on=arrival_on,
                expiry_on=expiry_on,
                unit_cost_idr=term.unit_cost if term else None,
                cost_idr=cost,
                projected_unmet_demand=unmet,
                projected_expiry_waste=waste,
                safety_stock_deficit=safety_deficit,
                ending_stock=ending,
                residual_shortage=unmet,
                forecast_id=run.id,
                target_kind=forecast.target_kind,
                model=run.model,
                model_version=run.model_version,
                provisional=run.provisional,
                limitations=limitations,
            )
        )
    db.add_all(line_rows)
    plan.remaining_budget_idr = remaining_budget
    if all(row.status == "unavailable" for row in line_rows):
        plan.status = "unavailable"
    elif all(row.status == "no_feasible_positive_order" for row in line_rows):
        plan.status = "no_feasible_positive_order"
    elif any(row.status == "unavailable" for row in line_rows) or any(
        row.projected_unmet_demand is not None and row.projected_unmet_demand > ZERO
        for row in line_rows
    ):
        plan.status = "partial"
    db.flush()
    response = _plan_response(db, plan)
    if record is None:
        raise RuntimeError("Idempotency record disappeared")
    return finish_request(db, record, response, 201)


@router.get("/procurement-plans/{plan_id}")
def get_procurement_plan(
    location_id: UUID,
    plan_id: UUID,
    _membership: Annotated[Membership, Depends(require_membership)],
    db: DatabaseSession,
) -> dict[str, Any]:
    plan = db.scalar(
        select(ProcurementPlan).where(
            ProcurementPlan.id == plan_id,
            ProcurementPlan.location_id == _membership.location_id,
        )
    )
    if plan is None:
        raise HTTPException(404, "Procurement plan not found")
    return _plan_response(db, plan)
