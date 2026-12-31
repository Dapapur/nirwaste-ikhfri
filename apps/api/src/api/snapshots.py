from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from api.auth import DatabaseSession, require_csrf, require_membership, require_operator
from api.forecasting import (
    DEFAULT_HORIZON_DAYS,
    FORECASTER_VERSION,
    ForecastMethod,
    ForecastUnavailable,
    Observation,
    forecast,
)
from api.idempotency import finish_request, start_request
from api.models import (
    AnalysisSnapshot,
    DataSource,
    DemandObservation,
    ForecastPointRecord,
    ForecastRun,
    ForecastRunSource,
    Inbound,
    InventoryBatch,
    InventoryMovement,
    Item,
    Location,
    Membership,
    SnapshotBatch,
    SnapshotDemand,
    SnapshotInbound,
    SnapshotItem,
    SnapshotSupplierTerm,
    Supplier,
    SupplierTerm,
)

router = APIRouter(prefix="/api/v1/locations/{location_id}")
PROVISIONAL_METHOD = ForecastMethod.LAST_OBSERVATION


class SnapshotCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    as_of: date


class ForecastCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: UUID
    item_ids: list[UUID] = Field(min_length=1, max_length=100)
    horizon_days: int = Field(default=DEFAULT_HORIZON_DAYS, strict=True)


def _snapshot_counts(db: Session, snapshot: AnalysisSnapshot) -> dict[str, int]:
    return {
        "item_count": db.query(SnapshotItem).filter_by(snapshot_id=snapshot.id).count(),
        "batch_count": db.query(SnapshotBatch)
        .filter_by(snapshot_id=snapshot.id)
        .count(),
        "demand_observation_count": db.query(SnapshotDemand)
        .filter_by(snapshot_id=snapshot.id)
        .count(),
        "confirmed_inbound_count": db.query(SnapshotInbound)
        .filter_by(snapshot_id=snapshot.id)
        .count(),
    }


def _capture_snapshot(db: Session, location_id: int, as_of: date) -> AnalysisSnapshot:
    location = db.scalar(
        select(Location)
        .where(Location.id == location_id)
        .with_for_update(key_share=True)
    )
    if location is None:
        raise HTTPException(404, "Location not found")
    snapshot = AnalysisSnapshot(
        location_id=location.id,
        as_of=as_of,
        demand_cutoff=as_of,
        revision=location.revision,
    )
    db.add(snapshot)
    db.flush()

    items = list(db.scalars(select(Item).where(Item.location_id == location_id)))
    db.add_all(
        SnapshotItem(
            snapshot_id=snapshot.id,
            location_id=location_id,
            item_id=item.id,
            unit=item.unit,
            source_id=item.source_id,
        )
        for item in items
    )
    ledger_qty = func.coalesce(
        func.sum(
            case(
                (
                    InventoryMovement.kind.in_(("receipt", "adjustment_in")),
                    InventoryMovement.quantity,
                ),
                else_=-InventoryMovement.quantity,
            )
        ),
        Decimal(0),
    )
    batch_rows = db.execute(
        select(InventoryBatch, Item.unit, ledger_qty)
        .join(
            Item,
            (Item.id == InventoryBatch.item_id) & (Item.location_id == location_id),
        )
        .outerjoin(
            InventoryMovement,
            (InventoryMovement.batch_id == InventoryBatch.id)
            & (InventoryMovement.location_id == location_id),
        )
        .where(InventoryBatch.location_id == location_id)
        .group_by(InventoryBatch.id, Item.unit)
    ).all()
    for batch, unit, balance in batch_rows:
        if balance < 0:
            raise RuntimeError("Inventory ledger contains a negative batch balance")
        usable = (
            balance
            if batch.eligibility == "eligible"
            and batch.expiry_on is not None
            and batch.expiry_on > as_of
            else Decimal(0)
        )
        db.add(
            SnapshotBatch(
                snapshot_id=snapshot.id,
                location_id=location_id,
                batch_id=batch.id,
                item_id=batch.item_id,
                received_on=batch.received_on,
                expiry_on=batch.expiry_on,
                eligibility=batch.eligibility,
                physical_qty=balance,
                usable_qty=usable,
                unit=unit,
                source_id=batch.source_id,
            )
        )
    demand_rows = list(
        db.scalars(
            select(DemandObservation).where(
                DemandObservation.location_id == location_id,
                DemandObservation.period < as_of,
            )
        )
    )
    db.add_all(
        SnapshotDemand(
            snapshot_id=snapshot.id,
            location_id=location_id,
            observation_id=row.id,
            item_id=row.item_id,
            period=row.period,
            granularity=row.granularity,
            quantity=row.quantity,
            unit=row.unit,
            target_kind=row.target_kind,
            availability_flag=row.availability_flag,
            source_id=row.source_id,
            source_record_id=row.source_record_id,
        )
        for row in demand_rows
    )
    inbound_rows = list(
        db.scalars(
            select(Inbound).where(
                Inbound.location_id == location_id, Inbound.status == "confirmed"
            )
        )
    )
    db.add_all(
        SnapshotInbound(
            snapshot_id=snapshot.id,
            location_id=location_id,
            inbound_id=row.id,
            item_id=row.item_id,
            supplier_id=row.supplier_id,
            arrival_on=row.arrival_on,
            quantity=row.quantity,
            unit=row.unit,
            expiry_on=row.expiry_on,
            source_id=row.source_id,
        )
        for row in inbound_rows
    )
    terms = db.scalars(
        select(SupplierTerm)
        .join(
            Supplier,
            (Supplier.id == SupplierTerm.supplier_id)
            & (Supplier.location_id == SupplierTerm.location_id),
        )
        .where(
            SupplierTerm.location_id == location_id,
            SupplierTerm.active.is_(True),
            Supplier.active.is_(True),
        )
    )
    db.add_all(
        SnapshotSupplierTerm(
            snapshot_id=snapshot.id,
            location_id=location_id,
            term_id=row.id,
            item_id=row.item_id,
            supplier_id=row.supplier_id,
            lead_days=row.lead_days,
            pack_qty=row.pack_qty,
            min_order_qty=row.min_order_qty,
            shelf_life_days=row.shelf_life_days,
            unit_cost=row.unit_cost,
            source_id=row.source_id,
            version=row.version,
        )
        for row in terms
    )
    db.flush()
    return snapshot


def _snapshot_response(db: Session, snapshot: AnalysisSnapshot) -> dict[str, object]:
    return {
        "snapshot_id": str(snapshot.id),
        "as_of": snapshot.as_of.isoformat(),
        "demand_cutoff": snapshot.demand_cutoff.isoformat(),
        "revision": snapshot.revision,
        **_snapshot_counts(db, snapshot),
    }


@router.post("/snapshots", status_code=201, dependencies=[Depends(require_csrf)])
def create_snapshot(
    location_id: UUID,
    body: SnapshotCreate,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    record, replay = start_request(
        db,
        membership,
        f"/api/v1/locations/{location_id}/snapshots",
        idempotency_key,
        body.model_dump(mode="json"),
    )
    if replay is not None:
        return replay
    snapshot = _capture_snapshot(db, membership.location_id, body.as_of)
    assert record is not None
    return finish_request(db, record, _snapshot_response(db, snapshot), 201)


def _unavailable(item_id: UUID, reason: str) -> dict[str, str]:
    return {"item_id": str(item_id), "reason": reason}


def _forecast_item(
    db: Session,
    snapshot: AnalysisSnapshot,
    item_id: UUID,
    horizon_days: int,
) -> tuple[list[ForecastPointRecord], list[str], str | None, str | None, str | None]:
    item = db.get(SnapshotItem, (snapshot.id, snapshot.location_id, item_id))
    if item is None:
        raise HTTPException(422, "Every item_id must exist in the snapshot")
    rows = list(
        db.scalars(
            select(SnapshotDemand)
            .where(
                SnapshotDemand.snapshot_id == snapshot.id,
                SnapshotDemand.location_id == snapshot.location_id,
                SnapshotDemand.item_id == item_id,
                SnapshotDemand.period < snapshot.demand_cutoff,
            )
            .order_by(SnapshotDemand.period)
        )
    )
    try:
        if any(row.granularity != "day" for row in rows):
            raise ForecastUnavailable("only daily demand can use this baseline")
        if any(row.unit != item.unit for row in rows):
            raise ForecastUnavailable("demand unit differs from the item unit")
        if len({row.target_kind for row in rows}) > 1:
            raise ForecastUnavailable("demand target semantics are mixed")
        if not rows:
            raise ForecastUnavailable("history is unavailable")
        observations = [Observation(row.period, row.quantity) for row in rows]
        points = forecast(
            PROVISIONAL_METHOD,
            observations,
            snapshot.demand_cutoff,
            horizon_days,
        )
    except ForecastUnavailable as exc:
        return (
            [],
            sorted({str(item.source_id), *(str(row.source_id) for row in rows)}),
            str(exc),
            rows[-1].target_kind
            if rows and len({r.target_kind for r in rows}) == 1
            else None,
            rows[-1].granularity
            if rows and len({r.granularity for r in rows}) == 1
            else None,
        )
    target_kind = rows[-1].target_kind
    return (
        [
            ForecastPointRecord(
                location_id=snapshot.location_id,
                item_id=item_id,
                period=point.period,
                quantity=point.quantity,
                unit=item.unit,
                target_kind=target_kind,
                granularity="day",
            )
            for point in points
        ],
        sorted({str(item.source_id), *(str(row.source_id) for row in rows)}),
        None,
        target_kind,
        "day",
    )


@router.post("/forecasts", status_code=201, dependencies=[Depends(require_csrf)])
def create_forecast(
    location_id: UUID,
    body: ForecastCreate,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    if not 1 <= body.horizon_days <= 30:
        raise HTTPException(
            422,
            detail="HORIZON_UNSUPPORTED: Supported forecast horizons are 1 through 30 days",
        )
    if len(set(body.item_ids)) != len(body.item_ids):
        raise HTTPException(422, "item_ids must not contain duplicates")
    record, replay = start_request(
        db,
        membership,
        f"/api/v1/locations/{location_id}/forecasts",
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
    run = ForecastRun(
        location_id=membership.location_id,
        snapshot_id=snapshot.id,
        actor_id=membership.user_id,
        cutoff=snapshot.demand_cutoff,
        horizon_days=body.horizon_days,
        model=PROVISIONAL_METHOD.value,
        model_version=FORECASTER_VERSION,
        provisional=True,
        status="unavailable",
        limitations=[],
        item_results=[],
    )
    db.add(run)
    db.flush()
    unavailable: list[dict[str, str]] = []
    source_ids: set[str] = set()
    item_results: list[dict[str, str | None]] = []
    successful = 0
    for item_id in body.item_ids:
        points, provenance, reason, target_kind, granularity = _forecast_item(
            db, snapshot, item_id, body.horizon_days
        )
        source_ids.update(provenance)
        item = db.get(SnapshotItem, (snapshot.id, snapshot.location_id, item_id))
        if item is None:
            raise HTTPException(422, "Every item_id must exist in the snapshot")
        item_results.append(
            {
                "item_id": str(item_id),
                "status": "unavailable" if reason else "available",
                "unit": item.unit,
                "target_kind": target_kind,
                "granularity": granularity,
                "reason": reason,
            }
        )
        if reason is not None:
            unavailable.append(_unavailable(item_id, reason))
            continue
        successful += 1
        for point in points:
            point.forecast_id = run.id
            db.add(point)
    run.status = (
        "available"
        if successful == len(body.item_ids)
        else "partial"
        if successful
        else "unavailable"
    )
    run.limitations = [f"{row['item_id']}: {row['reason']}" for row in unavailable]
    run.item_results = item_results
    db.add_all(
        ForecastRunSource(
            forecast_id=run.id,
            location_id=membership.location_id,
            source_id=UUID(source_id),
        )
        for source_id in sorted(source_ids)
    )
    db.flush()
    response = _forecast_response(db, run)
    assert record is not None
    return finish_request(db, record, response, 201)


def _forecast_response(db: Session, run: ForecastRun) -> dict[str, object]:
    rows = list(
        db.scalars(
            select(ForecastPointRecord)
            .where(
                ForecastPointRecord.forecast_id == run.id,
                ForecastPointRecord.location_id == run.location_id,
            )
            .order_by(ForecastPointRecord.item_id, ForecastPointRecord.period)
        )
    )
    sources = list(
        db.scalars(
            select(DataSource)
            .join(
                ForecastRunSource,
                (ForecastRunSource.source_id == DataSource.id)
                & (ForecastRunSource.location_id == DataSource.location_id),
            )
            .where(
                ForecastRunSource.forecast_id == run.id,
                ForecastRunSource.location_id == run.location_id,
            )
            .order_by(DataSource.id)
        )
    )
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[str(row.item_id)].append(
            {
                "period": row.period.isoformat(),
                "quantity": format(row.quantity.normalize(), "f"),
                "unit": row.unit,
                "target_kind": row.target_kind,
                "granularity": row.granularity,
            }
        )
    return {
        "forecast_id": str(run.id),
        "snapshot_id": str(run.snapshot_id),
        "cutoff": run.cutoff.isoformat(),
        "horizon_days": run.horizon_days,
        "model": run.model,
        "model_version": run.model_version,
        "provisional": run.provisional,
        "status": run.status,
        "limitations": run.limitations,
        "source_ids": [str(source.id) for source in sources],
        "input_provenance": [
            {
                "source_id": str(source.id),
                "kind": source.kind,
                "origin": source.origin,
                "version": source.version,
                "license_status": source.license_status,
                "content_hash": source.content_hash,
                "generator_run_id": source.generator_run_id,
                "transformation_version": source.transformation_version,
            }
            for source in sources
        ],
        "items": [
            {
                **item_result,
                "points": grouped.get(str(item_result["item_id"]), []),
            }
            for item_result in run.item_results
        ],
    }


@router.get("/forecasts/{forecast_id}")
def get_forecast(
    location_id: UUID,
    forecast_id: UUID,
    membership: Annotated[Membership, Depends(require_membership)],
    db: DatabaseSession,
) -> dict[str, object]:
    run = db.scalar(
        select(ForecastRun).where(
            ForecastRun.id == forecast_id,
            ForecastRun.location_id == membership.location_id,
        )
    )
    if run is None:
        raise HTTPException(404, "Forecast not found")
    return _forecast_response(db, run)
