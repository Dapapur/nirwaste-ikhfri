import base64
import binascii
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.auth import DatabaseSession, require_csrf, require_membership, require_operator
from api.idempotency import finish_request, start_request
from api.location_revision import increment_location_revision
from api.models import (
    BatchExternalIdentity,
    DataSource,
    InventoryBatch,
    InventoryMovement,
    Item,
    Membership,
)

router = APIRouter(prefix="/api/v1/locations/{location_id}")
BusinessZone = ZoneInfo("Asia/Jakarta")
Quantity = Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=3)]


class BatchCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: UUID
    received_on: date
    expiry_on: date | None
    eligibility: Literal["eligible", "blocked", "unknown"]
    received_qty: Quantity
    unit: Literal["kg", "L", "count"]
    source_id: UUID
    external_id: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    opening_balance: bool = False


class MovementCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: UUID
    batch_id: UUID
    kind: Literal["consumption", "adjustment_in", "adjustment_out"]
    quantity: Quantity
    unit: Literal["kg", "L", "count"]
    occurred_at: datetime
    source_id: UUID


def _cursor_encode(batch: InventoryBatch) -> str:
    token = f"{batch.expiry_on or date.max}:{batch.received_on}:{batch.id}"
    return base64.urlsafe_b64encode(token.encode()).decode().rstrip("=")


def _cursor_decode(value: str | None) -> tuple[date, date, UUID] | None:
    if value is None:
        return None
    try:
        raw = base64.b64decode(
            value.encode("ascii") + b"=" * (-len(value) % 4),
            altchars=b"-_",
            validate=True,
        ).decode("ascii")
        expiry_text, received_text, batch_text = raw.split(":")
        return (
            date.fromisoformat(expiry_text),
            date.fromisoformat(received_text),
            UUID(batch_text),
        )
    except (UnicodeEncodeError, UnicodeDecodeError, ValueError, binascii.Error) as exc:
        raise HTTPException(422, "Invalid cursor") from exc


def _balance(db: Session, location_id: int, batch_id: UUID) -> Decimal:
    rows = db.execute(
        select(InventoryMovement.kind, InventoryMovement.quantity).where(
            InventoryMovement.location_id == location_id,
            InventoryMovement.batch_id == batch_id,
        )
    )
    balance = Decimal(0)
    for kind, quantity in rows:
        balance += quantity if kind in {"receipt", "adjustment_in"} else -quantity
    return balance


def _batch_response(
    db: Session, membership: Membership, batch: InventoryBatch
) -> dict[str, object]:
    physical = _balance(db, membership.location_id, batch.id)
    item = db.scalar(
        select(Item).where(
            Item.id == batch.item_id, Item.location_id == membership.location_id
        )
    )
    today = datetime.now(UTC).astimezone(BusinessZone).date()
    usable = (
        physical
        if batch.eligibility == "eligible"
        and batch.expiry_on is not None
        and batch.expiry_on > today
        else Decimal(0)
    )
    return {
        "batch_id": str(batch.id),
        "item_id": str(batch.item_id),
        "unit": item.unit if item is not None else None,
        "received_on": batch.received_on.isoformat(),
        "expiry_on": batch.expiry_on.isoformat() if batch.expiry_on else None,
        "eligibility": batch.eligibility,
        "physical_qty": format(physical, ".3f"),
        "usable_qty": format(usable, ".3f"),
        "source_id": str(batch.source_id),
    }


@router.get("/inventory/batches")
def list_batches(
    location_id: UUID,
    membership: Annotated[Membership, Depends(require_membership)],
    db: DatabaseSession,
    item_id: UUID,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, object]:
    item_exists = db.scalar(
        select(Item.id).where(
            Item.id == item_id, Item.location_id == membership.location_id
        )
    )
    if item_exists is None:
        raise HTTPException(404, "Item not found")
    after = _cursor_decode(cursor)
    statement = select(InventoryBatch).where(
        InventoryBatch.location_id == membership.location_id,
        InventoryBatch.item_id == item_id,
    )
    if after is not None:
        expiry_key = func.coalesce(InventoryBatch.expiry_on, date.max)
        statement = statement.where(
            or_(
                expiry_key > after[0],
                and_(expiry_key == after[0], InventoryBatch.received_on > after[1]),
                and_(
                    expiry_key == after[0],
                    InventoryBatch.received_on == after[1],
                    InventoryBatch.id > after[2],
                ),
            )
        )
    expiry_key = func.coalesce(InventoryBatch.expiry_on, date.max)
    rows = list(
        db.scalars(
            statement.order_by(
                expiry_key, InventoryBatch.received_on, InventoryBatch.id
            ).limit(limit + 1)
        )
    )
    page = rows[:limit]
    return {
        "items": [_batch_response(db, membership, batch) for batch in page],
        "next_cursor": _cursor_encode(page[-1]) if len(rows) > limit else None,
    }


@router.post(
    "/inventory/batches", status_code=201, dependencies=[Depends(require_csrf)]
)
def create_batch(
    location_id: UUID,
    body: BatchCreate,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    if body.expiry_on is not None and body.received_on >= body.expiry_on:
        raise HTTPException(422, "received_on must be before expiry_on")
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
    if item is None or source is None:
        raise HTTPException(404, "Item or source not found")
    if item.unit != body.unit:
        raise HTTPException(422, "Batch unit does not match item unit")
    if body.opening_balance and source.kind != "synthetic":
        raise HTTPException(422, "Opening snapshots require a synthetic source")
    record, replay = start_request(
        db,
        membership,
        f"/api/v1/locations/{location_id}/inventory/batches",
        idempotency_key,
        body.model_dump(mode="json"),
    )
    if replay is not None:
        return replay
    increment_location_revision(db, membership.location_id)
    if body.external_id is not None:
        mapped = db.scalar(
            select(BatchExternalIdentity).where(
                BatchExternalIdentity.location_id == membership.location_id,
                BatchExternalIdentity.source_id == source.id,
                BatchExternalIdentity.external_id == body.external_id,
            )
        )
        if mapped is not None:
            batch = db.scalar(
                select(InventoryBatch).where(
                    InventoryBatch.id == mapped.batch_id,
                    InventoryBatch.location_id == membership.location_id,
                )
            )
            receipt = db.scalar(
                select(InventoryMovement)
                .where(
                    InventoryMovement.batch_id == mapped.batch_id,
                    InventoryMovement.kind
                    == ("adjustment_in" if body.opening_balance else "receipt"),
                )
                .order_by(InventoryMovement.occurred_at)
                .limit(1)
            )
            if (
                batch is None
                or receipt is None
                or any(
                    (
                        batch.item_id != body.item_id,
                        batch.received_on != body.received_on,
                        batch.expiry_on != body.expiry_on,
                        batch.eligibility != body.eligibility,
                        batch.source_id != source.id,
                        receipt.quantity != body.received_qty,
                    )
                )
            ):
                raise HTTPException(
                    409, "External batch identity conflicts with existing data"
                )
            response = _batch_response(db, membership, batch)
            response["duplicate"] = True
            assert record is not None
            return finish_request(db, record, response, 201)
    batch = InventoryBatch(
        location_id=membership.location_id,
        item_id=item.id,
        received_on=body.received_on,
        expiry_on=body.expiry_on,
        eligibility=body.eligibility,
        source_id=source.id,
    )
    db.add(batch)
    try:
        db.flush()
        if body.external_id is not None:
            db.add(
                BatchExternalIdentity(
                    location_id=membership.location_id,
                    source_id=source.id,
                    external_id=body.external_id,
                    batch_id=batch.id,
                )
            )
        movement = InventoryMovement(
            location_id=membership.location_id,
            event_id=uuid4(),
            batch_id=batch.id,
            kind="adjustment_in" if body.opening_balance else "receipt",
            quantity=body.received_qty,
            occurred_at=datetime.now(UTC),
            source_id=source.id,
        )
        db.add(movement)
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Batch identity conflicts with existing data") from exc
    response = _batch_response(db, membership, batch)
    response["duplicate"] = False
    assert record is not None
    return finish_request(db, record, response, 201)


@router.post(
    "/inventory/movements", status_code=201, dependencies=[Depends(require_csrf)]
)
def create_movement(
    location_id: UUID,
    body: MovementCreate,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    if body.occurred_at.utcoffset() is None:
        raise HTTPException(422, "occurred_at must include a timezone")
    body = body.model_copy(update={"occurred_at": body.occurred_at.astimezone(UTC)})
    record, replay = start_request(
        db,
        membership,
        f"/api/v1/locations/{location_id}/inventory/movements",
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
        raise HTTPException(422, "Movement unit does not match batch item")
    current = _balance(db, membership.location_id, batch.id)
    if body.kind in {"consumption", "adjustment_out"} and body.quantity > current:
        raise HTTPException(409, "Insufficient batch stock")
    movement = InventoryMovement(
        location_id=membership.location_id,
        event_id=body.event_id,
        batch_id=batch.id,
        kind=body.kind,
        quantity=body.quantity,
        occurred_at=body.occurred_at,
        source_id=source.id,
    )
    db.add(movement)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Movement event already exists") from exc
    balance = (
        current + body.quantity
        if body.kind == "adjustment_in"
        else current - body.quantity
    )
    response = {
        "movement_id": str(movement.id),
        "event_id": str(movement.event_id),
        "batch_id": str(batch.id),
        "kind": movement.kind,
        "quantity": format(movement.quantity, ".3f"),
        "unit": item.unit,
        "occurred_at": movement.occurred_at.isoformat(),
        "source_id": str(source.id),
        "physical_qty": format(balance, ".3f"),
    }
    assert record is not None
    return finish_request(db, record, response, 201)
