import base64
import binascii
import re
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.auth import DatabaseSession, require_csrf, require_membership, require_operator
from api.idempotency import finish_request, start_request
from api.location_revision import increment_location_revision
from api.models import (
    DataSource,
    IdempotencyRecord,
    Item,
    ItemExternalIdentity,
    Membership,
    SourceParent,
    Supplier,
    SupplierExternalIdentity,
    SupplierTerm,
)

router = APIRouter(prefix="/api/v1/locations/{location_id}")
ItemName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
SourceOrigin = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]
SourceVersion = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
LicenseStatus = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
SyntheticSupplierID = re.compile(r"^SYN-SUPPLIER-(\d{3})$")


class SourceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["observed", "synthetic", "derived"]
    origin: SourceOrigin
    version: SourceVersion
    license_status: LicenseStatus
    acquired_at: datetime | None = None
    content_hash: (
        Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None
    ) = None
    generator_run_id: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
        ]
        | None
    ) = None
    parent_source_ids: list[UUID] = Field(default_factory=list, max_length=100)
    transformation_version: SourceVersion | None = None

    @field_validator("acquired_at")
    @classmethod
    def require_utc(cls, value: datetime | None) -> datetime | None:
        if value is not None and (
            value.utcoffset() is None or value.utcoffset() != timedelta(0)
        ):
            raise ValueError("acquired_at must include a UTC offset")
        return value

    @model_validator(mode="after")
    def validate_identity(self) -> SourceCreate:
        if self.kind == "synthetic":
            if self.generator_run_id is None or self.content_hash is not None:
                raise ValueError("Synthetic sources require generator_run_id only")
        elif (
            self.generator_run_id is not None
            or self.content_hash is None
            or self.acquired_at is None
        ):
            raise ValueError(
                "Observed and derived sources require hash and acquired_at"
            )
        if self.kind == "derived":
            if not self.parent_source_ids or self.transformation_version is None:
                raise ValueError(
                    "Derived sources require parents and transformation_version"
                )
            if len(set(self.parent_source_ids)) != len(self.parent_source_ids):
                raise ValueError("Duplicate parent source IDs")
        elif self.parent_source_ids or self.transformation_version is not None:
            raise ValueError(
                "Only derived sources may declare parents or transformation"
            )
        return self


class ItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ItemName
    unit: Literal["kg", "L", "count"]
    source_id: UUID
    kg_per_unit: (
        Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=6)] | None
    ) = None
    external_id: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
        ]
        | None
    ) = None


class SupplierCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
        ]
        | None
    ) = None
    name: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
        ]
        | None
    ) = None
    active: bool = True
    source_id: UUID | None = None
    external_id: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
        ]
        | None
    ) = None

    @model_validator(mode="after")
    def validate_identity(self) -> SupplierCreate:
        if (self.source_id is None) != (self.external_id is None):
            raise ValueError("source_id and external_id must be supplied together")
        if self.external_id is None and (self.code is None or self.name is None):
            raise ValueError("code and name are required for a direct supplier")
        if self.external_id is not None and (
            self.code is not None or self.name is not None
        ):
            raise ValueError(
                "Imported supplier code and name are derived from its source ID"
            )
        return self


class SupplierPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
        ]
        | None
    ) = None
    active: bool | None = None

    @model_validator(mode="after")
    def require_change(self) -> SupplierPatch:
        if self.name is None and self.active is None:
            raise ValueError("At least one supplier field is required")
        return self


class SupplierTermCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: UUID
    supplier_id: UUID
    lead_days: Annotated[int, Field(ge=0, le=2_147_483_647)]
    pack_qty: Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=3)]
    min_order_qty: Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=3)]
    shelf_life_days: Annotated[int, Field(gt=0, le=2_147_483_647)]
    unit_cost: Annotated[int, Field(ge=0, le=9_223_372_036_854_775_807)]
    source_id: UUID


class SupplierTermUpdate(SupplierTermCreate):
    active: bool
    version: Annotated[int, Field(ge=1)]


def _page_cursor(value: UUID) -> str:
    return base64.urlsafe_b64encode(value.bytes).decode("ascii").rstrip("=")


def _cursor_id(value: str | None) -> UUID | None:
    if value is None:
        return None
    try:
        token = value.encode("ascii")
        raw = base64.b64decode(
            token + b"=" * (-len(token) % 4), altchars=b"-_", validate=True
        )
        if len(raw) != 16:
            raise ValueError("cursor must encode a UUID")
        return UUID(bytes=raw)
    except (UnicodeEncodeError, ValueError, binascii.Error) as exc:
        raise HTTPException(422, "Invalid cursor") from exc


def _source_dict(
    source: DataSource, parent_ids: list[UUID] | None = None
) -> dict[str, object]:
    return {
        "source_id": str(source.id),
        "kind": source.kind,
        "origin": source.origin,
        "version": source.version,
        "license_status": source.license_status,
        "acquired_at": source.acquired_at.isoformat() if source.acquired_at else None,
        "content_hash": source.content_hash,
        "generator_run_id": source.generator_run_id,
        "parent_source_ids": sorted(str(value) for value in parent_ids or []),
        "transformation_version": source.transformation_version,
    }


def _item_dict(item: Item) -> dict[str, object]:
    return {
        "item_id": str(item.id),
        "name": item.name,
        "unit": item.unit,
        "source_id": str(item.source_id),
        "kg_per_unit": str(item.kg_per_unit) if item.kg_per_unit is not None else None,
    }


def _supplier_dict(supplier: Supplier) -> dict[str, object]:
    return {
        "supplier_id": str(supplier.id),
        "code": supplier.code,
        "name": supplier.name,
        "active": supplier.active,
        "created_at": supplier.created_at.isoformat(),
    }


def _term_dict(term: SupplierTerm) -> dict[str, object]:
    return {
        "term_id": str(term.id),
        "item_id": str(term.item_id),
        "supplier_id": str(term.supplier_id),
        "lead_days": term.lead_days,
        "pack_qty": str(term.pack_qty),
        "min_order_qty": str(term.min_order_qty),
        "shelf_life_days": term.shelf_life_days,
        "unit_cost": term.unit_cost,
        "currency": "IDR",
        "source_id": str(term.source_id),
        "active": term.active,
        "version": term.version,
    }


def _finish(
    db: Session, record: IdempotencyRecord, body: dict[str, object], status: int
) -> JSONResponse:
    try:
        return finish_request(db, record, body, status)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            409, "Master data conflicts with an existing record"
        ) from None


def _flush(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            409, "Master data conflicts with an existing record"
        ) from None


def _new_request(
    db: Session,
    membership: Membership,
    path: str,
    key: str,
    payload: BaseModel,
) -> tuple[IdempotencyRecord | None, JSONResponse | None]:
    return start_request(
        db,
        membership,
        path,
        key,
        payload.model_dump(mode="json", exclude_unset=False),
    )


def _same_source(source: DataSource, body: SourceCreate) -> bool:
    return all(
        (
            source.origin == body.origin,
            source.version == body.version,
            source.license_status == body.license_status,
            source.acquired_at == body.acquired_at,
            source.content_hash == body.content_hash,
            source.generator_run_id == body.generator_run_id,
            source.transformation_version == body.transformation_version,
        )
    )


@router.get("/sources")
def list_sources(
    location_id: UUID,
    membership: Annotated[Membership, Depends(require_membership)],
    db: DatabaseSession,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, object]:
    after = _cursor_id(cursor)
    statement = select(DataSource).where(
        DataSource.location_id == membership.location_id
    )
    if after is not None:
        statement = statement.where(DataSource.id > after)
    rows = list(db.scalars(statement.order_by(DataSource.id).limit(limit + 1)))
    page = rows[:limit]
    parent_rows = (
        db.execute(
            select(SourceParent.source_id, SourceParent.parent_source_id).where(
                SourceParent.source_id.in_([row.id for row in page])
            )
        )
        if page
        else []
    )
    parents: defaultdict[UUID, list[UUID]] = defaultdict(list)
    for source_id, parent_id in parent_rows:
        parents[source_id].append(parent_id)
    return {
        "items": [_source_dict(row, parents[row.id]) for row in page],
        "next_cursor": _page_cursor(page[-1].id) if len(rows) > limit else None,
    }


@router.post("/sources", dependencies=[Depends(require_csrf)])
def create_source(
    location_id: UUID,
    body: SourceCreate,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    record, replay = _new_request(
        db, membership, "POST /sources", idempotency_key, body
    )
    if replay:
        return replay
    assert record is not None
    if body.kind == "synthetic":
        identity = (
            DataSource.kind == body.kind,
            DataSource.generator_run_id == body.generator_run_id,
        )
    else:
        identity = (
            DataSource.kind == body.kind,
            DataSource.origin == body.origin,
            DataSource.version == body.version,
            DataSource.content_hash == body.content_hash,
        )
    existing = db.scalar(
        select(DataSource).where(
            DataSource.location_id == membership.location_id, *identity
        )
    )
    if existing is not None:
        parents = set(
            db.scalars(
                select(SourceParent.parent_source_id).where(
                    SourceParent.source_id == existing.id
                )
            )
        )
        if not _same_source(existing, body) or parents != set(body.parent_source_ids):
            raise HTTPException(
                409, "Source identity already exists with different metadata"
            )
        return _finish(
            db, record, _source_dict(existing, sorted(parents, key=str)), 200
        )
    parent_ids = set(body.parent_source_ids)
    if parent_ids:
        found = set(
            db.scalars(
                select(DataSource.id).where(
                    DataSource.location_id == membership.location_id,
                    DataSource.id.in_(parent_ids),
                )
            )
        )
        if found != parent_ids:
            raise HTTPException(422, "Parent sources must exist in this location")
    source = DataSource(
        location_id=membership.location_id,
        kind=body.kind,
        origin=body.origin,
        version=body.version,
        license_status=body.license_status,
        acquired_at=body.acquired_at,
        content_hash=body.content_hash,
        generator_run_id=body.generator_run_id,
        transformation_version=body.transformation_version,
    )
    try:
        with db.begin_nested():
            db.add(source)
            db.flush()
            db.add_all(
                SourceParent(
                    source_id=source.id,
                    parent_source_id=parent_id,
                    location_id=membership.location_id,
                )
                for parent_id in body.parent_source_ids
            )
            db.flush()
    except IntegrityError:
        existing = db.scalar(
            select(DataSource).where(
                DataSource.location_id == membership.location_id, *identity
            )
        )
        if existing is None:
            raise HTTPException(
                409, "Source identity conflicts with existing data"
            ) from None
        parents = set(
            db.scalars(
                select(SourceParent.parent_source_id).where(
                    SourceParent.source_id == existing.id
                )
            )
        )
        if not _same_source(existing, body) or parents != set(body.parent_source_ids):
            raise HTTPException(
                409, "Source identity already exists with different metadata"
            ) from None
        return _finish(
            db, record, _source_dict(existing, sorted(parents, key=str)), 200
        )
    return _finish(db, record, _source_dict(source, body.parent_source_ids), 201)


@router.get("/items")
def list_items(
    location_id: UUID,
    membership: Annotated[Membership, Depends(require_membership)],
    db: DatabaseSession,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, object]:
    after = _cursor_id(cursor)
    statement = select(Item).where(Item.location_id == membership.location_id)
    if after is not None:
        statement = statement.where(Item.id > after)
    rows = list(db.scalars(statement.order_by(Item.id).limit(limit + 1)))
    page = rows[:limit]
    return {
        "items": [_item_dict(row) for row in page],
        "next_cursor": _page_cursor(page[-1].id) if len(rows) > limit else None,
    }


@router.post("/items", dependencies=[Depends(require_csrf)])
def create_item(
    location_id: UUID,
    body: ItemCreate,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    record, replay = _new_request(db, membership, "POST /items", idempotency_key, body)
    if replay:
        return replay
    increment_location_revision(db, membership.location_id)
    assert record is not None
    source = db.scalar(
        select(DataSource).where(
            DataSource.id == body.source_id,
            DataSource.location_id == membership.location_id,
        )
    )
    if source is None:
        raise HTTPException(422, "Source must belong to this location")
    if body.external_id is not None:
        mapping = db.get(
            ItemExternalIdentity,
            (membership.location_id, body.source_id, body.external_id),
        )
        if mapping is not None:
            item = db.get(Item, mapping.item_id)
            if item is None or (
                item.name,
                item.unit,
                item.kg_per_unit,
                item.source_id,
            ) != (
                body.name,
                body.unit,
                body.kg_per_unit,
                body.source_id,
            ):
                raise HTTPException(
                    409, "External item identity has conflicting metadata"
                )
            return _finish(db, record, _item_dict(item), 200)
    item = Item(
        location_id=membership.location_id,
        name=body.name,
        unit=body.unit,
        source_id=body.source_id,
        kg_per_unit=body.kg_per_unit,
    )
    try:
        with db.begin_nested():
            db.add(item)
            db.flush()
            if body.external_id is not None:
                db.add(
                    ItemExternalIdentity(
                        location_id=membership.location_id,
                        source_id=body.source_id,
                        external_id=body.external_id,
                        item_id=item.id,
                    )
                )
                db.flush()
    except IntegrityError:
        if body.external_id is None:
            raise HTTPException(
                409, "Master data conflicts with an existing record"
            ) from None
        mapping = db.get(
            ItemExternalIdentity,
            (membership.location_id, body.source_id, body.external_id),
        )
        existing = db.get(Item, mapping.item_id) if mapping is not None else None
        if existing is None or (
            existing.name,
            existing.unit,
            existing.kg_per_unit,
            existing.source_id,
        ) != (
            body.name,
            body.unit,
            body.kg_per_unit,
            body.source_id,
        ):
            raise HTTPException(
                409, "External item identity has conflicting metadata"
            ) from None
        return _finish(db, record, _item_dict(existing), 200)
    return _finish(db, record, _item_dict(item), 201)


@router.get("/suppliers")
def list_suppliers(
    location_id: UUID,
    membership: Annotated[Membership, Depends(require_membership)],
    db: DatabaseSession,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, object]:
    after = _cursor_id(cursor)
    statement = select(Supplier).where(Supplier.location_id == membership.location_id)
    if after is not None:
        statement = statement.where(Supplier.id > after)
    rows = list(db.scalars(statement.order_by(Supplier.id).limit(limit + 1)))
    page = rows[:limit]
    return {
        "items": [_supplier_dict(row) for row in page],
        "next_cursor": _page_cursor(page[-1].id) if len(rows) > limit else None,
    }


@router.post("/suppliers", dependencies=[Depends(require_csrf)])
def create_supplier(
    location_id: UUID,
    body: SupplierCreate,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    record, replay = _new_request(
        db, membership, "POST /suppliers", idempotency_key, body
    )
    if replay:
        return replay
    increment_location_revision(db, membership.location_id)
    assert record is not None
    if body.external_id is not None:
        source = db.scalar(
            select(DataSource).where(
                DataSource.id == body.source_id,
                DataSource.location_id == membership.location_id,
            )
        )
        match = SyntheticSupplierID.fullmatch(body.external_id)
        if source is None or source.kind != "synthetic" or match is None:
            raise HTTPException(422, "Unsupported synthetic supplier identifier")
        code = body.external_id
        name = f"Pemasok Simulasi {match.group(1)}"
        mapping = db.get(
            SupplierExternalIdentity,
            (membership.location_id, body.source_id, body.external_id),
        )
        if mapping is not None:
            supplier = db.get(Supplier, mapping.supplier_id)
            if supplier is None or (supplier.code, supplier.name) != (code, name):
                raise HTTPException(
                    409, "External supplier identity has conflicting metadata"
                )
            return _finish(db, record, _supplier_dict(supplier), 200)
    else:
        assert body.code is not None and body.name is not None
        code, name = body.code, body.name
    supplier = Supplier(
        location_id=membership.location_id,
        code=code,
        name=name,
        active=body.active,
    )
    try:
        with db.begin_nested():
            db.add(supplier)
            db.flush()
            if body.external_id is not None:
                db.add(
                    SupplierExternalIdentity(
                        location_id=membership.location_id,
                        source_id=body.source_id,
                        external_id=body.external_id,
                        supplier_id=supplier.id,
                    )
                )
                db.flush()
    except IntegrityError:
        if body.external_id is not None:
            mapping = db.get(
                SupplierExternalIdentity,
                (membership.location_id, body.source_id, body.external_id),
            )
            existing = (
                db.get(Supplier, mapping.supplier_id) if mapping is not None else None
            )
            if existing is not None and (existing.code, existing.name) == (code, name):
                return _finish(db, record, _supplier_dict(existing), 200)
        raise HTTPException(
            409, "Supplier identity conflicts with existing data"
        ) from None
    return _finish(db, record, _supplier_dict(supplier), 201)


@router.patch("/suppliers/{supplier_id}", dependencies=[Depends(require_csrf)])
def patch_supplier(
    location_id: UUID,
    supplier_id: UUID,
    body: SupplierPatch,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    record, replay = _new_request(
        db, membership, f"PATCH /suppliers/{supplier_id}", idempotency_key, body
    )
    if replay:
        return replay
    increment_location_revision(db, membership.location_id)
    assert record is not None
    supplier = db.scalar(
        select(Supplier)
        .where(
            Supplier.id == supplier_id,
            Supplier.location_id == membership.location_id,
        )
        .with_for_update()
    )
    if supplier is None:
        raise HTTPException(404, "Supplier not found")
    if body.name is not None:
        supplier.name = body.name
    if body.active is False and supplier.active:
        supplier.active = False
        db.execute(
            update(SupplierTerm)
            .where(
                SupplierTerm.supplier_id == supplier.id,
                SupplierTerm.location_id == membership.location_id,
                SupplierTerm.active.is_(True),
            )
            .values(active=False, version=SupplierTerm.version + 1)
        )
    elif body.active is True:
        supplier.active = True
    return _finish(db, record, _supplier_dict(supplier), 200)


@router.get("/supplier-terms")
def list_supplier_terms(
    location_id: UUID,
    membership: Annotated[Membership, Depends(require_membership)],
    db: DatabaseSession,
    item_id: UUID,
) -> dict[str, object]:
    statement = select(SupplierTerm).where(
        SupplierTerm.location_id == membership.location_id
    )
    statement = statement.where(SupplierTerm.item_id == item_id)
    return {
        "items": [
            _term_dict(term) for term in db.scalars(statement.order_by(SupplierTerm.id))
        ]
    }


@router.post("/supplier-terms", dependencies=[Depends(require_csrf)])
def create_supplier_term(
    location_id: UUID,
    body: SupplierTermCreate,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    record, replay = _new_request(
        db, membership, "POST /supplier-terms", idempotency_key, body
    )
    if replay:
        return replay
    increment_location_revision(db, membership.location_id)
    assert record is not None
    supplier = db.scalar(
        select(Supplier)
        .where(
            Supplier.id == body.supplier_id,
            Supplier.location_id == membership.location_id,
        )
        .with_for_update()
    )
    item = db.scalar(
        select(Item)
        .where(
            Item.id == body.item_id,
            Item.location_id == membership.location_id,
        )
        .with_for_update()
    )
    source = db.get(DataSource, body.source_id)
    if (
        supplier is None
        or item is None
        or source is None
        or source.location_id != membership.location_id
    ):
        raise HTTPException(
            422, "Item, supplier and source must belong to this location"
        )
    if not supplier.active:
        raise HTTPException(422, "Inactive suppliers cannot receive new terms")
    term = SupplierTerm(
        location_id=membership.location_id,
        **body.model_dump(),
    )
    db.add(term)
    _flush(db)
    return _finish(db, record, _term_dict(term), 201)


@router.put("/supplier-terms/{term_id}", dependencies=[Depends(require_csrf)])
def update_supplier_term(
    location_id: UUID,
    term_id: UUID,
    body: SupplierTermUpdate,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    record, replay = _new_request(
        db, membership, f"PUT /supplier-terms/{term_id}", idempotency_key, body
    )
    if replay:
        return replay
    increment_location_revision(db, membership.location_id)
    assert record is not None
    term = db.scalar(
        select(SupplierTerm)
        .where(
            SupplierTerm.id == term_id,
            SupplierTerm.location_id == membership.location_id,
        )
        .with_for_update()
    )
    if term is None:
        raise HTTPException(404, "Supplier term not found")
    if term.version != body.version:
        raise HTTPException(409, "Supplier term version is stale")
    supplier = db.scalar(
        select(Supplier)
        .where(
            Supplier.id == body.supplier_id,
            Supplier.location_id == membership.location_id,
        )
        .with_for_update()
    )
    item = db.get(Item, body.item_id)
    source = db.get(DataSource, body.source_id)
    if (
        supplier is None
        or item is None
        or item.location_id != membership.location_id
        or source is None
        or source.location_id != membership.location_id
    ):
        raise HTTPException(
            422, "Item, supplier and source must belong to this location"
        )
    if body.active and not supplier.active:
        raise HTTPException(422, "Inactive suppliers cannot have active terms")
    for name, value in body.model_dump(exclude={"version"}).items():
        setattr(term, name, value)
    term.version += 1
    _flush(db)
    return _finish(db, record, _term_dict(term), 200)
