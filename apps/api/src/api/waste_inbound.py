from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from api.auth import DatabaseSession, require_csrf, require_membership, require_operator
from api.idempotency import finish_request, start_request
from api.inventory import _balance, _batch_response
from api.location_revision import increment_location_revision
from api.models import (
    DataSource,
    Inbound,
    InventoryBatch,
    InventoryMovement,
    Item,
    Membership,
    Supplier,
    WasteRecord,
)

router = APIRouter(prefix="/api/v1/locations/{location_id}")
BusinessZone = ZoneInfo("Asia/Jakarta")
PositiveQuantity = Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=3)]


class WasteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: UUID
    batch_id: UUID
    quantity: PositiveQuantity
    unit: Literal["kg", "L", "count"]
    reason: Annotated[str, Field(min_length=1, max_length=200)]
    occurred_at: datetime
    source_id: UUID
    measurement_kind: Literal["measured", "estimated", "simulated"]


class InboundCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: UUID
    supplier_id: UUID | None = None
    arrival_on: date
    quantity: PositiveQuantity
    unit: Literal["kg", "L", "count"]
    expiry_on: date | None
    status: Literal["pending", "confirmed"]
    source_id: UUID


class InboundReceive(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: UUID
    expected_version: Annotated[int, Field(ge=1)]


def _waste_response(record: WasteRecord) -> dict[str, object]:
    return {
        "event_id": str(record.event_id),
        "batch_id": str(record.batch_id),
        "movement_id": str(record.movement_id),
        "quantity": format(record.quantity, ".3f"),
        "unit": record.unit,
        "reason": record.reason,
        "occurred_at": record.occurred_at.isoformat(),
        "measurement_kind": record.measurement_kind,
        "source_id": str(record.source_id),
    }


@router.post("/waste", status_code=201, dependencies=[Depends(require_csrf)])
def create_waste(
    location_id: UUID,
    body: WasteCreate,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    if body.occurred_at.utcoffset() is None:
        raise HTTPException(422, "occurred_at must include a timezone")
    body = body.model_copy(
        update={
            "occurred_at": body.occurred_at.astimezone(UTC),
            "reason": body.reason.strip(),
        }
    )
    if not body.reason:
        raise HTTPException(422, "reason cannot be empty")
    record, replay = start_request(
        db,
        membership,
        f"/api/v1/locations/{location_id}/waste",
        idempotency_key,
        body.model_dump(mode="json"),
    )
    if replay is not None:
        return replay
    increment_location_revision(db, membership.location_id)
    batch = db.scalar(
        select(InventoryBatch)
        .where(
            InventoryBatch.id == body.batch_id,
            InventoryBatch.location_id == membership.location_id,
        )
        .with_for_update()
    )
    source = db.scalar(
        select(DataSource).where(
            DataSource.id == body.source_id,
            DataSource.location_id == membership.location_id,
        )
    )
    if batch is None or source is None:
        raise HTTPException(404, "Batch or source not found")
    item = db.scalar(
        select(Item).where(
            Item.id == batch.item_id, Item.location_id == membership.location_id
        )
    )
    if item is None or item.unit != body.unit:
        raise HTTPException(422, "Waste unit does not match batch item")
    if body.quantity > _balance(db, membership.location_id, batch.id):
        raise HTTPException(409, "Waste quantity exceeds remaining physical stock")
    movement = InventoryMovement(
        location_id=membership.location_id,
        event_id=body.event_id,
        batch_id=batch.id,
        kind="discard",
        quantity=body.quantity,
        occurred_at=body.occurred_at,
        source_id=source.id,
    )
    db.add(movement)
    try:
        db.flush()
        waste = WasteRecord(
            event_id=body.event_id,
            location_id=membership.location_id,
            batch_id=batch.id,
            movement_id=movement.id,
            quantity=body.quantity,
            unit=item.unit,
            reason=body.reason,
            occurred_at=body.occurred_at,
            measurement_kind=body.measurement_kind,
            source_id=source.id,
        )
        db.add(waste)
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Waste event already exists") from exc
    response = _waste_response(waste)
    response["physical_qty"] = format(
        _balance(db, membership.location_id, batch.id), ".3f"
    )
    assert record is not None
    return finish_request(db, record, response, 201)


def _inbound_response(inbound: Inbound) -> dict[str, object]:
    return {
        "inbound_id": str(inbound.id),
        "item_id": str(inbound.item_id),
        "supplier_id": str(inbound.supplier_id) if inbound.supplier_id else None,
        "arrival_on": inbound.arrival_on.isoformat(),
        "quantity": format(inbound.quantity, ".3f"),
        "unit": inbound.unit,
        "expiry_on": inbound.expiry_on.isoformat() if inbound.expiry_on else None,
        "status": inbound.status,
        "source_id": str(inbound.source_id),
        "version": inbound.version,
        "received_batch_id": str(inbound.received_batch_id)
        if inbound.received_batch_id
        else None,
    }


@router.get("/inbound")
def list_inbound(
    location_id: UUID,
    membership: Annotated[Membership, Depends(require_membership)],
    db: DatabaseSession,
    item_id: UUID,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, object]:
    item_exists = db.scalar(
        select(Item.id).where(
            Item.id == item_id, Item.location_id == membership.location_id
        )
    )
    if item_exists is None:
        raise HTTPException(404, "Item not found")
    items = list(
        db.scalars(
            select(Inbound)
            .where(
                Inbound.location_id == membership.location_id,
                Inbound.item_id == item_id,
            )
            .order_by(Inbound.arrival_on, Inbound.id)
            .limit(limit)
        )
    )
    return {"items": [_inbound_response(item) for item in items], "next_cursor": None}


@router.post("/inbound", status_code=201, dependencies=[Depends(require_csrf)])
def create_inbound(
    location_id: UUID,
    body: InboundCreate,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    if body.expiry_on is not None and body.arrival_on >= body.expiry_on:
        raise HTTPException(422, "arrival_on must be before expiry_on")
    item = db.scalar(
        select(Item).where(
            Item.id == body.item_id, Item.location_id == membership.location_id
        )
    )
    source = db.scalar(
        select(DataSource).where(
            DataSource.id == body.source_id,
            DataSource.location_id == membership.location_id,
        )
    )
    supplier = None
    if body.supplier_id is not None:
        supplier = db.scalar(
            select(Supplier).where(
                Supplier.id == body.supplier_id,
                Supplier.location_id == membership.location_id,
            )
        )
    if (
        item is None
        or source is None
        or (body.supplier_id is not None and supplier is None)
    ):
        raise HTTPException(404, "Item, supplier, or source not found")
    if item.unit != body.unit:
        raise HTTPException(422, "Inbound unit does not match item unit")
    record, replay = start_request(
        db,
        membership,
        f"/api/v1/locations/{location_id}/inbound",
        idempotency_key,
        body.model_dump(mode="json"),
    )
    if replay is not None:
        return replay
    increment_location_revision(db, membership.location_id)
    inbound = Inbound(
        location_id=membership.location_id,
        item_id=item.id,
        supplier_id=supplier.id if supplier else None,
        arrival_on=body.arrival_on,
        quantity=body.quantity,
        unit=item.unit,
        expiry_on=body.expiry_on,
        status=body.status,
        source_id=source.id,
    )
    db.add(inbound)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Inbound record conflicts with existing data") from exc
    assert record is not None
    return finish_request(db, record, _inbound_response(inbound), 201)


@router.post(
    "/inbound/{inbound_id}/receive",
    status_code=200,
    dependencies=[Depends(require_csrf)],
)
def receive_inbound(
    location_id: UUID,
    inbound_id: UUID,
    body: InboundReceive,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    record, replay = start_request(
        db,
        membership,
        f"/api/v1/locations/{location_id}/inbound/{inbound_id}/receive",
        idempotency_key,
        body.model_dump(mode="json"),
    )
    if replay is not None:
        return replay
    increment_location_revision(db, membership.location_id)
    inbound = db.scalar(
        select(Inbound)
        .where(Inbound.id == inbound_id, Inbound.location_id == membership.location_id)
        .with_for_update()
    )
    if inbound is None:
        raise HTTPException(404, "Inbound record not found")
    if inbound.version != body.expected_version:
        raise HTTPException(409, "Inbound version is stale")
    if inbound.status != "confirmed":
        raise HTTPException(409, "Only confirmed inbound can be received")
    today = datetime.now(UTC).astimezone(BusinessZone).date()
    if inbound.arrival_on > today or (
        inbound.expiry_on is not None and inbound.expiry_on <= today
    ):
        raise HTTPException(409, "Inbound is not currently eligible for receipt")
    item = db.scalar(
        select(Item).where(
            Item.id == inbound.item_id, Item.location_id == membership.location_id
        )
    )
    if item is None:
        raise HTTPException(404, "Inbound item not found")
    batch = InventoryBatch(
        location_id=membership.location_id,
        item_id=item.id,
        received_on=today,
        expiry_on=inbound.expiry_on,
        eligibility="eligible" if inbound.expiry_on is not None else "unknown",
        source_id=inbound.source_id,
    )
    db.add(batch)
    try:
        db.flush()
        movement = InventoryMovement(
            location_id=membership.location_id,
            event_id=body.event_id,
            batch_id=batch.id,
            kind="receipt",
            quantity=inbound.quantity,
            occurred_at=datetime.now(UTC),
            source_id=inbound.source_id,
        )
        db.add(movement)
        inbound.status = "received"
        inbound.version += 1
        inbound.received_batch_id = batch.id
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Inbound receipt event already exists") from exc
    batch_result = _batch_response(db, membership, batch)
    response: dict[str, object] = {
        "inbound": _inbound_response(inbound),
        "batch": batch_result,
        "event_id": str(body.event_id),
    }
    assert record is not None
    return finish_request(db, record, response, 200)
