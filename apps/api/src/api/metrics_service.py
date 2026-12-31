"""Deterministic dashboard aggregations over persisted location records."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import case, exists, false, func, select
from sqlalchemy.orm import Session

from api.models import (
    AnalysisSnapshot,
    DataSource,
    DemandObservation,
    ForecastPointRecord,
    ForecastRun,
    InventoryBatch,
    InventoryMovement,
    Item,
    Location,
    Membership,
    ProcurementPlan,
    ProcurementPlanLine,
    ProcurementProposal,
    ProposalDecision,
    RiskItemResult,
    RiskReport,
    RiskReportForecast,
    WasteRecord,
)
from api.proposals import _effective_status_expression

OPERATIONAL_ZONE = ZoneInfo("Asia/Jakarta")
ZERO = Decimal(0)
Provenance = Literal["observed", "synthetic", "derived"] | None


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class MetricContext:
    membership: Membership
    location: Location
    from_date: date
    to_date: date
    period: dict[str, str]
    item_ids: list[UUID]
    units: dict[UUID, str]
    provenance: Provenance
    cutoff_utc: datetime


def decimal_text(value: Decimal | None) -> str | None:
    if value is None:
        return None
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _metric(
    name: str,
    *,
    value: str | int | None,
    unit: str,
    period: dict[str, str],
    provenance: dict[str, Any],
    coverage: dict[str, int],
    limitations: list[str] | None = None,
    item_id: UUID | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "name": name,
        "value": value,
        "status": "available" if value is not None else "unavailable",
        "unit": unit,
        "period": period,
        "provenance": provenance,
        "coverage": coverage,
        "limitations": limitations or [],
    }
    if item_id is not None:
        result["item_id"] = str(item_id)
    return result


def _inventory_metrics(db: Session, ctx: MetricContext) -> list[dict[str, Any]]:
    batch_balance = func.coalesce(
        func.sum(
            case(
                (
                    InventoryMovement.kind.in_(["receipt", "adjustment_in"]),
                    InventoryMovement.quantity,
                ),
                else_=-InventoryMovement.quantity,
            )
        ),
        0,
    )
    rows = db.execute(
        select(
            InventoryBatch.item_id,
            InventoryBatch.expiry_on,
            InventoryBatch.eligibility,
            batch_balance.label("physical"),
        )
        .join(Item, Item.id == InventoryBatch.item_id)
        .outerjoin(
            InventoryMovement,
            (InventoryMovement.batch_id == InventoryBatch.id)
            & (InventoryMovement.location_id == ctx.membership.location_id)
            & (InventoryMovement.occurred_at < ctx.cutoff_utc),
        )
        .where(
            InventoryBatch.location_id == ctx.membership.location_id,
            InventoryBatch.item_id.in_(ctx.item_ids) if ctx.item_ids else false(),
        )
        .group_by(
            InventoryBatch.id,
            InventoryBatch.item_id,
            InventoryBatch.expiry_on,
            InventoryBatch.eligibility,
        )
    ).all()
    totals = {
        item_id: {
            "physical": ZERO,
            "usable": ZERO,
            "expired": ZERO,
            "expiring": ZERO,
            "batches": 0,
        }
        for item_id in ctx.item_ids
    }
    for row in rows:
        physical = Decimal(row.physical)
        if physical < ZERO:
            raise RuntimeError("Inventory ledger contains a negative batch balance")
        value = totals[row.item_id]
        value["physical"] += physical
        value["batches"] += 1
        if row.expiry_on is not None and row.expiry_on <= ctx.to_date:
            value["expired"] += physical
        if row.expiry_on == ctx.to_date + timedelta(days=1):
            value["expiring"] += physical
        if (
            row.eligibility == "eligible"
            and row.expiry_on is not None
            and row.expiry_on > ctx.to_date
        ):
            value["usable"] += physical
    metrics: list[dict[str, Any]] = []
    definitions = (
        ("physical", "inventory.physical"),
        ("usable", "inventory.usable"),
        ("expired", "inventory.expired"),
        ("expiring", "inventory.expiring"),
    )
    for item_id, values in totals.items():
        for field, name in definitions:
            metrics.append(
                _metric(
                    name,
                    item_id=item_id,
                    value=decimal_text(values[field]),
                    unit=ctx.units[item_id],
                    period={"as_of": ctx.to_date.isoformat()},
                    provenance={"kind": "derived", "source": "inventory_movements"},
                    coverage={"batches": int(values["batches"])},
                    limitations=["Expiry is the first unusable date."],
                )
            )
    return metrics


def _demand_metrics(db: Session, ctx: MetricContext) -> list[dict[str, Any]]:
    if not ctx.item_ids:
        return []
    rows = db.execute(
        select(
            DemandObservation.item_id,
            DemandObservation.unit,
            DemandObservation.target_kind,
            DemandObservation.granularity,
            DataSource.kind,
            func.sum(DemandObservation.quantity).label("total"),
            func.count(DemandObservation.id).label("records"),
        )
        .join(DataSource, DataSource.id == DemandObservation.source_id)
        .where(
            DemandObservation.location_id == ctx.membership.location_id,
            DemandObservation.item_id.in_(ctx.item_ids),
            DemandObservation.period >= ctx.from_date,
            DemandObservation.period <= ctx.to_date,
            *([DataSource.kind == ctx.provenance] if ctx.provenance else []),
        )
        .group_by(
            DemandObservation.item_id,
            DemandObservation.unit,
            DemandObservation.target_kind,
            DemandObservation.granularity,
            DataSource.kind,
        )
    ).all()
    metrics = [
        _metric(
            "demand.total",
            item_id=row.item_id,
            value=decimal_text(Decimal(row.total)),
            unit=row.unit,
            period=ctx.period,
            provenance={
                "kind": row.kind,
                "target_kind": row.target_kind,
                "granularity": row.granularity,
            },
            coverage={
                "records": int(row.records),
                **(
                    {"expected_periods": (ctx.to_date - ctx.from_date).days + 1}
                    if row.granularity == "day"
                    else {}
                ),
            },
            limitations=["Missing observation dates are not imputed."],
        )
        for row in rows
    ]
    seen = {row.item_id for row in rows}
    metrics.extend(
        _metric(
            "demand.total",
            item_id=item_id,
            value=None,
            unit=ctx.units[item_id],
            period=ctx.period,
            provenance={"kind": ctx.provenance or "all", "target_kind": None},
            coverage={"records": 0},
            limitations=["No matching demand observations; unavailable is not zero."],
        )
        for item_id in ctx.item_ids
        if item_id not in seen
    )
    return metrics


def _waste_metrics(db: Session, ctx: MetricContext) -> list[dict[str, Any]]:
    start = datetime.combine(ctx.from_date, time.min, OPERATIONAL_ZONE).astimezone(UTC)
    rows = db.execute(
        select(
            InventoryBatch.item_id,
            WasteRecord.unit,
            WasteRecord.measurement_kind,
            DataSource.kind,
            func.sum(WasteRecord.quantity).label("total"),
            func.count(WasteRecord.event_id).label("events"),
        )
        .join(DataSource, DataSource.id == WasteRecord.source_id)
        .join(InventoryBatch, InventoryBatch.id == WasteRecord.batch_id)
        .where(
            WasteRecord.location_id == ctx.membership.location_id,
            WasteRecord.occurred_at >= start,
            WasteRecord.occurred_at < ctx.cutoff_utc,
            InventoryBatch.item_id.in_(ctx.item_ids) if ctx.item_ids else false(),
            *([DataSource.kind == ctx.provenance] if ctx.provenance else []),
        )
        .group_by(
            InventoryBatch.item_id,
            WasteRecord.unit,
            WasteRecord.measurement_kind,
            DataSource.kind,
        )
    ).all()
    metrics = [
        _metric(
            "waste.recorded",
            item_id=row.item_id,
            value=decimal_text(Decimal(row.total)),
            unit=row.unit,
            period=ctx.period,
            provenance={
                "kind": row.kind,
                "measurement_kind": row.measurement_kind,
                "source": "waste_records",
            },
            coverage={"events": int(row.events)},
            limitations=[
                "Waste records are counted once; linked discard movements are excluded."
            ],
        )
        for row in rows
    ]
    present = {row.item_id for row in rows}
    metrics.extend(
        _metric(
            "waste.recorded",
            item_id=item_id,
            value="0",
            unit=ctx.units[item_id],
            period=ctx.period,
            provenance={"kind": ctx.provenance or "all", "source": "waste_records"},
            coverage={"events": 0},
        )
        for item_id in ctx.item_ids
        if item_id not in present
    )
    return metrics


def _current_risk_metrics(db: Session, ctx: MetricContext) -> list[dict[str, Any]]:
    report = db.scalar(
        select(RiskReport)
        .where(
            RiskReport.location_id == ctx.membership.location_id,
            RiskReport.snapshot_revision == ctx.location.revision,
            RiskReport.cutoff.between(ctx.from_date, ctx.to_date),
        )
        .order_by(RiskReport.created_at.desc(), RiskReport.id.desc())
        .limit(1)
    )
    stale = (
        report is None
        and db.scalar(
            select(RiskReport.id)
            .where(
                RiskReport.location_id == ctx.membership.location_id,
                RiskReport.snapshot_revision != ctx.location.revision,
                RiskReport.cutoff.between(ctx.from_date, ctx.to_date),
            )
            .limit(1)
        )
        is not None
    )
    rows = (
        list(
            db.scalars(
                select(RiskItemResult).where(
                    RiskItemResult.risk_report_id == report.id,
                    RiskItemResult.item_id.in_(ctx.item_ids),
                )
            )
        )
        if report and ctx.item_ids
        else []
    )
    models = (
        list(
            db.scalars(
                select(RiskReportForecast).where(
                    RiskReportForecast.risk_report_id == report.id,
                    RiskReportForecast.location_id == ctx.membership.location_id,
                )
            )
        )
        if report
        else []
    )
    by_item = {row.item_id: row for row in rows}
    return [
        _metric(
            "risk.projected_expiry",
            item_id=item_id,
            value=decimal_text(row.projected_expired_qty)
            if row and row.status != "unknown"
            else None,
            unit=row.unit if row else ctx.units[item_id],
            period={
                "cutoff": report.cutoff.isoformat(),
                "horizon_days": str(report.horizon_days),
            }
            if report
            else ctx.period,
            provenance={
                "kind": "derived",
                "risk_report_id": str(report.id) if report else None,
                "algorithm_version": report.algorithm_version if report else None,
                "forecast_models": [
                    {
                        "model": model.model,
                        "model_version": model.model_version,
                        "provisional": model.provisional,
                        "status": model.forecast_status,
                    }
                    for model in models
                ],
            },
            coverage={"items": 1 if row else 0},
            limitations=row.limitations
            if row
            else [
                "Latest risk report is stale."
                if stale
                else "No current-revision risk report in the requested period."
            ],
        )
        for item_id in ctx.item_ids
        for row in [by_item.get(item_id)]
    ]


def _current_forecast_metrics(db: Session, ctx: MetricContext) -> list[dict[str, Any]]:
    run = db.scalar(
        select(ForecastRun)
        .join(AnalysisSnapshot, AnalysisSnapshot.id == ForecastRun.snapshot_id)
        .where(
            ForecastRun.location_id == ctx.membership.location_id,
            AnalysisSnapshot.revision == ctx.location.revision,
            AnalysisSnapshot.as_of.between(ctx.from_date, ctx.to_date),
        )
        .order_by(ForecastRun.created_at.desc(), ForecastRun.id.desc())
        .limit(1)
    )
    stale = (
        run is None
        and db.scalar(
            select(ForecastRun.id)
            .join(AnalysisSnapshot, AnalysisSnapshot.id == ForecastRun.snapshot_id)
            .where(
                ForecastRun.location_id == ctx.membership.location_id,
                ForecastRun.cutoff.between(ctx.from_date, ctx.to_date),
                AnalysisSnapshot.revision != ctx.location.revision,
            )
            .limit(1)
        )
        is not None
    )
    points = (
        list(
            db.execute(
                select(
                    ForecastPointRecord.item_id,
                    ForecastPointRecord.quantity,
                    ForecastPointRecord.unit,
                ).where(
                    ForecastPointRecord.forecast_id == run.id,
                    ForecastPointRecord.item_id.in_(ctx.item_ids),
                    ForecastPointRecord.period > run.cutoff,
                    ForecastPointRecord.period
                    <= run.cutoff + timedelta(days=run.horizon_days),
                )
            ).all()
        )
        if run and ctx.item_ids
        else []
    )
    totals: dict[UUID, Decimal] = {}
    counts: dict[UUID, int] = {}
    units: dict[UUID, str] = {}
    for item_id, quantity, unit in points:
        totals[item_id] = totals.get(item_id, ZERO) + Decimal(quantity)
        counts[item_id] = counts.get(item_id, 0) + 1
        units[item_id] = unit
    return [
        _metric(
            "forecast.demand",
            item_id=item_id,
            value=decimal_text(totals[item_id]) if item_id in totals else None,
            unit=units.get(item_id, ctx.units[item_id]),
            period={
                "cutoff": run.cutoff.isoformat(),
                "horizon_days": str(run.horizon_days),
            }
            if run
            else ctx.period,
            provenance={
                "kind": "derived",
                "forecast_id": str(run.id) if run else None,
                "model": run.model if run else None,
                "model_version": run.model_version if run else None,
                "provisional": run.provisional if run else None,
            },
            coverage={"points": counts.get(item_id, 0)},
            limitations=run.limitations
            if run
            else [
                "Latest forecast is stale."
                if stale
                else "No current-revision forecast run in the requested period."
            ],
        )
        for item_id in ctx.item_ids
    ]


def _current_procurement_metrics(
    db: Session, ctx: MetricContext
) -> list[dict[str, Any]]:
    plan = db.scalar(
        select(ProcurementPlan)
        .where(
            ProcurementPlan.location_id == ctx.membership.location_id,
            ProcurementPlan.snapshot_revision == ctx.location.revision,
            ProcurementPlan.cutoff.between(ctx.from_date, ctx.to_date),
        )
        .order_by(ProcurementPlan.created_at.desc(), ProcurementPlan.id.desc())
        .limit(1)
    )
    stale = (
        plan is None
        and db.scalar(
            select(ProcurementPlan.id)
            .where(
                ProcurementPlan.location_id == ctx.membership.location_id,
                ProcurementPlan.snapshot_revision != ctx.location.revision,
                ProcurementPlan.cutoff.between(ctx.from_date, ctx.to_date),
            )
            .limit(1)
        )
        is not None
    )
    lines = (
        list(
            db.scalars(
                select(ProcurementPlanLine).where(
                    ProcurementPlanLine.plan_id == plan.id,
                    ProcurementPlanLine.item_id.in_(ctx.item_ids),
                )
            )
        )
        if plan and ctx.item_ids
        else []
    )
    by_item = {line.item_id: line for line in lines}
    metrics: list[dict[str, Any]] = []
    for item_id in ctx.item_ids:
        line = by_item.get(item_id)
        common = {
            "period": {"plan_id": str(plan.id)} if plan else ctx.period,
            "provenance": {
                "kind": "derived",
                "plan_id": str(plan.id) if plan else None,
                "actual_expenditure": False,
            },
            "coverage": {"plan_lines": 1 if line else 0},
            "limitations": plan.limitations
            if plan
            else [
                "Latest procurement plan is stale."
                if stale
                else "No current-revision procurement plan in the requested period."
            ],
        }
        metrics.append(
            _metric(
                "procurement.estimated_quantity",
                item_id=item_id,
                value=decimal_text(line.quantity) if line else None,
                unit=line.unit if line else ctx.units[item_id],
                **common,
            )
        )
        metrics.append(
            _metric(
                "procurement.estimated_cost_idr",
                item_id=item_id,
                value=line.cost_idr if line else None,
                unit="IDR",
                **common,
            )
        )
    return metrics


def _proposal_metrics(db: Session, ctx: MetricContext) -> list[dict[str, Any]]:
    now = utc_now()
    effective = _effective_status_expression(ctx.location.revision, now)
    created_start = datetime.combine(
        ctx.from_date, time.min, OPERATIONAL_ZONE
    ).astimezone(UTC)
    proposals = select(effective, func.count(ProcurementProposal.id)).where(
        ProcurementProposal.location_id == ctx.membership.location_id,
        ProcurementProposal.created_at >= created_start,
        ProcurementProposal.created_at < ctx.cutoff_utc,
    )
    if ctx.item_ids:
        proposals = proposals.where(
            exists(
                select(1).where(
                    ProcurementPlanLine.plan_id == ProcurementProposal.plan_id,
                    ProcurementPlanLine.item_id.in_(ctx.item_ids),
                )
            )
        )
    counts = dict(db.execute(proposals.group_by(effective)).all())
    statuses = ("pending", "approved", "rejected", "expired", "stale")
    counts = {status: int(counts.get(status, 0)) for status in statuses}
    decisions = (
        select(ProposalDecision.action, func.count(ProposalDecision.id))
        .join(
            ProcurementProposal,
            (ProcurementProposal.id == ProposalDecision.proposal_id)
            & (ProcurementProposal.location_id == ProposalDecision.location_id),
        )
        .where(
            ProposalDecision.location_id == ctx.membership.location_id,
            ProposalDecision.decided_at >= created_start,
            ProposalDecision.decided_at < ctx.cutoff_utc,
        )
    )
    if ctx.item_ids:
        decisions = decisions.where(
            exists(
                select(1).where(
                    ProcurementPlanLine.plan_id == ProcurementProposal.plan_id,
                    ProcurementPlanLine.item_id.in_(ctx.item_ids),
                )
            )
        )
    decision_counts = dict(
        db.execute(decisions.group_by(ProposalDecision.action)).all()
    )
    total = sum(counts.values())
    return [
        *(
            _metric(
                f"proposals.{status}",
                value=count,
                unit="proposals",
                period=ctx.period,
                provenance={
                    "kind": "derived",
                    "source": "procurement_proposals",
                    "as_of": now.isoformat(),
                },
                coverage={"proposals": total},
                limitations=["Proposal states are not supplier orders or payments."],
            )
            for status, count in counts.items()
        ),
        *(
            _metric(
                f"proposals.decisions.{action}",
                value=int(decision_counts.get(action, 0)),
                unit="decisions",
                period=ctx.period,
                provenance={"kind": "observed", "source": "proposal_decisions"},
                coverage={
                    "decisions": sum(int(count) for count in decision_counts.values())
                },
                limitations=[
                    "Human decisions record intent only; no purchasing or payment is implied."
                ],
            )
            for action in ("approve", "reject")
        ),
    ]


def compute_metrics(
    db: Session,
    membership: Membership,
    *,
    from_date: date,
    to_date: date,
    provenance: Provenance = None,
    item_ids: list[UUID] | None = None,
) -> dict[str, Any]:
    if from_date > to_date or to_date == date.max or (to_date - from_date).days > 365:
        raise HTTPException(422, "date range must be ordered and not exceed 366 days")
    if item_ids is not None and (
        not item_ids or len(item_ids) > 100 or len(set(item_ids)) != len(item_ids)
    ):
        raise HTTPException(422, "item_ids must contain 1 to 100 unique item IDs")
    location = db.get(Location, membership.location_id)
    if location is None:
        raise HTTPException(404, "Location not found")
    item_query = select(Item).where(Item.location_id == membership.location_id)
    if item_ids is not None:
        item_query = item_query.where(Item.id.in_(item_ids))
    else:
        item_query = item_query.limit(101)
    items = list(db.scalars(item_query.order_by(Item.id)))
    if item_ids is None and len(items) > 100:
        raise HTTPException(
            422, "item_ids is required for locations with over 100 items"
        )
    if item_ids is not None and {item.id for item in items} != set(item_ids):
        raise HTTPException(404, "Item not found")
    cutoff = datetime.combine(to_date + timedelta(days=1), time.min, OPERATIONAL_ZONE)
    ctx = MetricContext(
        membership=membership,
        location=location,
        from_date=from_date,
        to_date=to_date,
        period={"from": from_date.isoformat(), "to": to_date.isoformat()},
        item_ids=[item.id for item in items],
        units={item.id: item.unit for item in items},
        provenance=provenance,
        cutoff_utc=cutoff.astimezone(UTC),
    )
    metrics = [
        *_inventory_metrics(db, ctx),
        *_demand_metrics(db, ctx),
        *_waste_metrics(db, ctx),
        *_current_risk_metrics(db, ctx),
        *_current_forecast_metrics(db, ctx),
        *_current_procurement_metrics(db, ctx),
        *_proposal_metrics(db, ctx),
    ]
    if provenance is not None:
        metrics = [
            row for row in metrics if row["provenance"].get("kind") == provenance
        ]
    metrics.sort(
        key=lambda row: (
            row["name"],
            row.get("item_id", ""),
            row["provenance"].get("kind", ""),
        )
    )
    return {
        "location_id": str(location.public_id),
        "period": ctx.period,
        "operational_cutoff": {
            "date": to_date.isoformat(),
            "timezone": "Asia/Jakarta",
            "inventory_as_of": cutoff.isoformat(),
        },
        "filters": {
            "item_ids": [str(item_id) for item_id in item_ids]
            if item_ids is not None
            else None,
            "provenance": provenance,
        },
        "metrics": metrics,
        "limitations": [
            "Metrics summarize persisted records; projections are not observed outcomes.",
            "Procurement plans are estimates, not supplier orders or expenditure.",
        ],
    }
