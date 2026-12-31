"""Persisted waste-risk reports over immutable snapshot and forecast records."""

from decimal import Decimal
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.auth import DatabaseSession, require_csrf, require_membership, require_operator
from api.idempotency import finish_request, start_request
from api.models import (
    AnalysisSnapshot,
    ForecastPointRecord,
    ForecastRun,
    ForecastRunSource,
    Location,
    Membership,
    RiskBatchResult,
    RiskDayResult,
    RiskItemResult,
    RiskReport,
    RiskReportForecast,
    SnapshotBatch,
    SnapshotDemand,
    SnapshotInbound,
    SnapshotItem,
)
from api.risk_engine import (
    RISK_ALGORITHM_VERSION,
    ForecastItemInput,
    ForecastPointInput,
    LotInput,
    project_risk,
)

router = APIRouter(prefix="/api/v1/locations/{location_id}")


class RiskReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: UUID
    forecast_ids: list[UUID] = Field(min_length=1, max_length=100)


def _decimal(value: Decimal | None) -> str | None:
    if value is None:
        return None
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in {"-0", ""} else text


def _report_response(db: Session, report: RiskReport) -> dict[str, Any]:
    location = db.get(Location, report.location_id)
    if location is None:
        raise RuntimeError("Risk report location disappeared")
    forecasts = list(
        db.scalars(
            select(RiskReportForecast)
            .where(
                RiskReportForecast.risk_report_id == report.id,
                RiskReportForecast.location_id == report.location_id,
            )
            .order_by(RiskReportForecast.forecast_id)
        )
    )
    items = list(
        db.scalars(
            select(RiskItemResult)
            .where(
                RiskItemResult.risk_report_id == report.id,
                RiskItemResult.location_id == report.location_id,
            )
            .order_by(RiskItemResult.item_id)
        )
    )
    item_payloads: list[dict[str, Any]] = []
    for item in items:
        days = list(
            db.scalars(
                select(RiskDayResult)
                .where(
                    RiskDayResult.risk_report_id == report.id,
                    RiskDayResult.location_id == report.location_id,
                    RiskDayResult.item_id == item.item_id,
                )
                .order_by(RiskDayResult.period)
            )
        )
        batches = list(
            db.scalars(
                select(RiskBatchResult)
                .where(
                    RiskBatchResult.risk_report_id == report.id,
                    RiskBatchResult.location_id == report.location_id,
                    RiskBatchResult.item_id == item.item_id,
                )
                .order_by(
                    RiskBatchResult.expiry_on,
                    RiskBatchResult.received_on,
                    RiskBatchResult.batch_id,
                    RiskBatchResult.inbound_id,
                )
            )
        )
        item_payloads.append(
            {
                "item_id": str(item.item_id),
                "status": item.status,
                "unit": item.unit,
                "target_kind": item.target_kind,
                "granularity": item.granularity,
                "demand_qty": _decimal(item.demand_qty),
                "fulfilled_qty": _decimal(item.fulfilled_qty),
                "unmet_qty": _decimal(item.unmet_qty),
                "starting_physical_qty": _decimal(item.starting_physical_qty),
                "starting_usable_qty": _decimal(item.starting_usable_qty),
                "projected_inbound_qty": _decimal(item.projected_inbound_qty),
                "projected_expired_qty": _decimal(item.projected_expired_qty),
                "ending_physical_qty": _decimal(item.ending_physical_qty),
                "ending_usable_qty": _decimal(item.ending_usable_qty),
                "limitations": item.limitations,
                "daily": [
                    {
                        "period": row.period.isoformat(),
                        "demand_qty": _decimal(row.demand_qty),
                        "fulfilled_qty": _decimal(row.fulfilled_qty),
                        "unmet_qty": _decimal(row.unmet_qty),
                    }
                    for row in days
                ],
                "batches": [
                    {
                        "entity_kind": row.entity_kind,
                        "batch_id": str(row.batch_id) if row.batch_id else None,
                        "inbound_id": str(row.inbound_id) if row.inbound_id else None,
                        "item_id": str(row.item_id),
                        "source_id": str(row.source_id),
                        "received_on": row.received_on.isoformat()
                        if row.received_on
                        else None,
                        "arrival_on": row.arrival_on.isoformat()
                        if row.arrival_on
                        else None,
                        "expiry_on": row.expiry_on.isoformat()
                        if row.expiry_on
                        else None,
                        "eligibility": row.eligibility,
                        "unit": row.unit,
                        "starting_physical_qty": _decimal(row.starting_physical_qty),
                        "starting_usable_qty": _decimal(row.starting_usable_qty),
                        "projected_received_qty": _decimal(row.projected_received_qty),
                        "fulfilled_qty": _decimal(row.fulfilled_qty),
                        "projected_expired_qty": _decimal(row.projected_expired_qty),
                        "ending_physical_qty": _decimal(row.ending_physical_qty),
                        "ending_usable_qty": _decimal(row.ending_usable_qty),
                        "status": row.status,
                        "limitations": row.limitations,
                    }
                    for row in batches
                ],
            }
        )
    return {
        "risk_report_id": str(report.id),
        "location_id": str(location.public_id),
        "snapshot_id": str(report.snapshot_id),
        "location_revision": report.snapshot_revision,
        "cutoff": report.cutoff.isoformat(),
        "horizon_days": report.horizon_days,
        "algorithm_version": report.algorithm_version,
        "status": report.status,
        "created_at": report.created_at.isoformat() if report.created_at else None,
        "forecasts": [
            {
                "forecast_id": str(row.forecast_id),
                "model": row.model,
                "model_version": row.model_version,
                "provisional": row.provisional,
                "status": row.forecast_status,
                "source_ids": row.source_ids,
            }
            for row in forecasts
        ],
        "limitations": report.limitations,
        "items": item_payloads,
    }


@router.post("/risk-reports", status_code=201, dependencies=[Depends(require_csrf)])
def create_risk_report(
    location_id: UUID,
    body: RiskReportCreate,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    if len(set(body.forecast_ids)) != len(body.forecast_ids):
        raise HTTPException(422, "forecast_ids must not contain duplicates")
    route = f"/api/v1/locations/{location_id}/risk-reports"
    record, replay = start_request(
        db, membership, route, idempotency_key, body.model_dump(mode="json")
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
    runs = list(
        db.scalars(
            select(ForecastRun).where(
                ForecastRun.id.in_(body.forecast_ids),
                ForecastRun.location_id == membership.location_id,
            )
        )
    )
    if len(runs) != len(body.forecast_ids):
        raise HTTPException(404, "Forecast not found")
    if any(run.status not in {"available", "partial", "unavailable"} for run in runs):
        raise HTTPException(422, "Forecast run status is invalid")
    if any(
        run.snapshot_id != snapshot.id
        or run.cutoff != snapshot.demand_cutoff
        or run.horizon_days != runs[0].horizon_days
        for run in runs
    ):
        raise HTTPException(422, "Forecasts must match snapshot, cutoff, and horizon")
    horizon = runs[0].horizon_days
    snapshot_items = {
        row.item_id: row
        for row in db.scalars(
            select(SnapshotItem).where(
                SnapshotItem.snapshot_id == snapshot.id,
                SnapshotItem.location_id == snapshot.location_id,
            )
        )
    }
    forecasts: list[ForecastItemInput] = []
    forecast_item_ids: set[UUID] = set()
    for run in runs:
        item_statuses: list[str] = []
        if not run.model.strip() or not run.model_version.strip():
            raise HTTPException(422, "Forecast model identity is missing")
        for result in run.item_results:
            try:
                item_id = UUID(result["item_id"] or "")
            except ValueError as exc:
                raise HTTPException(422, "Forecast item identifier is invalid") from exc
            if item_id in forecast_item_ids:
                raise HTTPException(422, "Forecast item inputs must not overlap")
            forecast_item_ids.add(item_id)
            item_status = result.get("status") or ""
            item_statuses.append(item_status)
            snapshot_item = snapshot_items.get(item_id)
            if snapshot_item is None or result.get("unit") != snapshot_item.unit:
                raise HTTPException(422, "Forecast item is inconsistent with snapshot")
            demand_rows = list(
                db.scalars(
                    select(SnapshotDemand).where(
                        SnapshotDemand.snapshot_id == snapshot.id,
                        SnapshotDemand.location_id == snapshot.location_id,
                        SnapshotDemand.item_id == item_id,
                    )
                )
            )
            target_kinds = {row.target_kind for row in demand_rows}
            granularities = {row.granularity for row in demand_rows}
            if result.get("status") == "available" and (
                len(target_kinds) != 1
                or target_kinds != {result.get("target_kind")}
                or granularities != {"day"}
                or result.get("granularity") != "day"
            ):
                raise HTTPException(
                    422, "Forecast target semantics do not match snapshot"
                )
            points = list(
                db.scalars(
                    select(ForecastPointRecord)
                    .where(
                        ForecastPointRecord.forecast_id == run.id,
                        ForecastPointRecord.location_id == run.location_id,
                        ForecastPointRecord.item_id == item_id,
                    )
                    .order_by(ForecastPointRecord.period)
                )
            )
            if item_status != "available" and points:
                raise HTTPException(
                    422, "Unavailable forecast items cannot contain points"
                )
            forecasts.append(
                ForecastItemInput(
                    item_id,
                    item_status or "unavailable",
                    result.get("unit") or snapshot_item.unit,
                    result.get("target_kind"),
                    result.get("granularity"),
                    tuple(
                        ForecastPointInput(
                            row.period,
                            row.quantity,
                            row.unit,
                            row.target_kind,
                            row.granularity,
                        )
                        for row in points
                    ),
                )
            )
        if any(status not in {"available", "unavailable"} for status in item_statuses):
            raise HTTPException(422, "Forecast item status is invalid")
        expected_run_status = (
            "available"
            if item_statuses and all(status == "available" for status in item_statuses)
            else "partial"
            if any(status == "available" for status in item_statuses)
            else "unavailable"
        )
        if run.status != expected_run_status:
            raise HTTPException(422, "Forecast run and item statuses are inconsistent")
    if not forecasts:
        raise HTTPException(422, "Forecasts contain no item results")
    batches = list(
        db.scalars(
            select(SnapshotBatch).where(
                SnapshotBatch.snapshot_id == snapshot.id,
                SnapshotBatch.location_id == snapshot.location_id,
                SnapshotBatch.item_id.in_(forecast_item_ids),
            )
        )
    )
    inbound_rows = list(
        db.scalars(
            select(SnapshotInbound).where(
                SnapshotInbound.snapshot_id == snapshot.id,
                SnapshotInbound.location_id == snapshot.location_id,
                SnapshotInbound.item_id.in_(forecast_item_ids),
            )
        )
    )
    lot_inputs = [
        LotInput(
            row.item_id,
            row.unit,
            row.source_id,
            row.physical_qty,
            row.expiry_on,
            row.eligibility,
            row.batch_id,
            received_on=row.received_on,
        )
        for row in batches
    ]
    if any(
        row.usable_qty
        != (
            row.physical_qty
            if row.eligibility == "eligible"
            and row.expiry_on is not None
            and row.expiry_on > snapshot.demand_cutoff
            else Decimal(0)
        )
        for row in batches
    ):
        raise HTTPException(
            422, "Snapshot batch physical and usable quantities are inconsistent"
        )
    lot_inputs.extend(
        LotInput(
            row.item_id,
            row.unit,
            row.source_id,
            row.quantity,
            row.expiry_on,
            "eligible" if row.expiry_on is not None else "unknown",
            row.inbound_id,
            arrival_on=row.arrival_on,
            entity_kind="inbound",
        )
        for row in inbound_rows
    )
    try:
        projection = project_risk(
            cutoff=snapshot.demand_cutoff,
            horizon_days=horizon,
            forecasts=tuple(forecasts),
            lots=tuple(lot_inputs),
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    report = RiskReport(
        location_id=membership.location_id,
        snapshot_id=snapshot.id,
        actor_id=membership.user_id,
        snapshot_revision=snapshot.revision,
        cutoff=snapshot.demand_cutoff,
        horizon_days=horizon,
        algorithm_version=RISK_ALGORITHM_VERSION,
        status=projection.status,
        limitations=list(projection.limitations),
    )
    db.add(report)
    db.flush()
    db.add_all(
        RiskReportForecast(
            risk_report_id=report.id,
            location_id=membership.location_id,
            forecast_id=run.id,
            model=run.model,
            model_version=run.model_version,
            provisional=run.provisional,
            forecast_status=run.status,
            source_ids=[
                str(source_id)
                for source_id in db.scalars(
                    select(ForecastRunSource.source_id)
                    .where(
                        ForecastRunSource.forecast_id == run.id,
                        ForecastRunSource.location_id == run.location_id,
                    )
                    .order_by(ForecastRunSource.source_id)
                )
            ],
        )
        for run in runs
    )
    db.add_all(
        RiskItemResult(
            risk_report_id=report.id,
            location_id=membership.location_id,
            item_id=row.item_id,
            status=row.status,
            unit=row.unit,
            target_kind=row.target_kind,
            granularity=row.granularity,
            demand_qty=row.demand_qty,
            fulfilled_qty=row.fulfilled_qty,
            unmet_qty=row.unmet_qty,
            starting_physical_qty=row.starting_physical_qty,
            starting_usable_qty=row.starting_usable_qty,
            projected_inbound_qty=row.projected_inbound_qty,
            projected_expired_qty=row.projected_expired_qty,
            ending_physical_qty=row.ending_physical_qty,
            ending_usable_qty=row.ending_usable_qty,
            limitations=list(row.limitations),
        )
        for row in projection.items
    )
    db.flush()
    db.add_all(
        RiskDayResult(
            risk_report_id=report.id,
            location_id=membership.location_id,
            item_id=row.item_id,
            period=row.period,
            demand_qty=row.demand_qty,
            fulfilled_qty=row.fulfilled_qty,
            unmet_qty=row.unmet_qty,
        )
        for row in projection.days
    )
    db.add_all(
        RiskBatchResult(
            risk_report_id=report.id,
            location_id=membership.location_id,
            snapshot_id=snapshot.id,
            item_id=row.lot.item_id,
            entity_kind=row.lot.entity_kind,
            batch_id=row.lot.identity if row.lot.entity_kind == "batch" else None,
            inbound_id=row.lot.identity if row.lot.entity_kind == "inbound" else None,
            source_id=row.lot.source_id,
            received_on=row.lot.received_on,
            arrival_on=row.lot.arrival_on,
            expiry_on=row.lot.expiry_on,
            eligibility=row.lot.eligibility,
            unit=row.lot.unit,
            starting_physical_qty=row.starting_physical_qty,
            starting_usable_qty=row.starting_usable_qty,
            projected_received_qty=row.projected_received_qty,
            fulfilled_qty=row.fulfilled_qty,
            projected_expired_qty=row.projected_expired_qty,
            ending_physical_qty=row.ending_physical_qty,
            ending_usable_qty=row.ending_usable_qty,
            status=row.status,
            limitations=list(row.limitations),
        )
        for row in projection.lots
    )
    db.flush()
    response = _report_response(db, report)
    assert record is not None
    return finish_request(db, record, response, 201)


@router.get("/risk-reports/{risk_report_id}")
def get_risk_report(
    location_id: UUID,
    risk_report_id: UUID,
    membership: Annotated[Membership, Depends(require_membership)],
    db: DatabaseSession,
) -> dict[str, Any]:
    report = db.scalar(
        select(RiskReport).where(
            RiskReport.id == risk_report_id,
            RiskReport.location_id == membership.location_id,
        )
    )
    if report is None:
        raise HTTPException(404, "Risk report not found")
    return _report_response(db, report)
