import base64
import binascii
import csv
import hashlib
import io
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    UploadFile,
)
from fastapi.responses import JSONResponse
from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from api.auth import DatabaseSession, require_csrf, require_membership, require_operator
from api.idempotency import finish_request, start_request
from api.location_revision import increment_location_revision
from api.models import (
    DataSource,
    DemandImport,
    DemandObservation,
    Item,
    ItemExternalIdentity,
    Membership,
)

router = APIRouter(prefix="/api/v1/locations/{location_id}")
MAX_UPLOAD_BYTES = 1_000_000
MAX_ROWS = 1_000
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REQUIRED_COLUMNS = {
    "record_id",
    "item_id",
    "period",
    "quantity",
    "unit",
    "target_kind",
    "availability_flag",
    "source_id",
}
ALLOWED_COLUMNS = REQUIRED_COLUMNS | {
    "location_id",
    "day_index",
    "split",
    "granularity",
}


def _invalid(message: str, status: int = 422) -> HTTPException:
    return HTTPException(status, message)


def _encode_demand_cursor(period: date, observation_id: UUID) -> str:
    value = f"{period.isoformat()}:{observation_id}"
    return base64.urlsafe_b64encode(value.encode("ascii")).decode("ascii").rstrip("=")


def _decode_demand_cursor(cursor: str | None) -> tuple[date, UUID] | None:
    if cursor is None:
        return None
    try:
        token = cursor.encode("ascii")
        raw = base64.b64decode(
            token + b"=" * (-len(token) % 4), altchars=b"-_", validate=True
        ).decode("ascii")
        period_text, observation_text = raw.split(":", maxsplit=1)
        if not ISO_DATE.fullmatch(period_text):
            raise ValueError("Invalid demand cursor date")
        period = date.fromisoformat(period_text)
        observation_id = UUID(observation_text)
    except (UnicodeEncodeError, UnicodeDecodeError, ValueError, binascii.Error) as exc:
        raise _invalid("Invalid cursor") from exc
    return period, observation_id


@router.post("/imports/demand", status_code=201, dependencies=[Depends(require_csrf)])
def import_demand(
    location_id: UUID,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    source_id: Annotated[UUID, Form()],
    file: Annotated[UploadFile, File()],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    raw = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise _invalid("CSV upload exceeds 1 MB", 413)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise _invalid("CSV must use UTF-8") from exc
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames is None or not REQUIRED_COLUMNS.issubset(reader.fieldnames):
        raise _invalid("CSV is missing required demand columns")
    if len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise _invalid("CSV column names must be unique")
    if not set(reader.fieldnames).issubset(ALLOWED_COLUMNS):
        raise _invalid("CSV contains unsupported columns")
    source = db.scalar(
        select(DataSource).where(
            DataSource.id == source_id, DataSource.location_id == membership.location_id
        )
    )
    if source is None:
        raise _invalid("Source not found", 404)
    source_identifiers = {
        str(value)
        for value in (source.generator_run_id, source.origin, source.id)
        if value is not None
    }

    resolved_items: dict[str, Item] = {}
    parsed: list[dict[str, object]] = []
    seen_series: dict[tuple[UUID, date, str], tuple[object, ...]] = {}
    seen_records: dict[str, tuple[object, ...]] = {}
    same_file_duplicates = 0
    for row_number, row in enumerate(reader, start=2):
        if row_number > MAX_ROWS + 1:
            raise _invalid("CSV exceeds 1000 records", 413)
        if None in row or any(value is None for value in row.values()):
            raise _invalid(f"Row {row_number}: malformed CSV record")
        assert all(isinstance(value, str) for value in row.values())
        external_item_id = row["item_id"]
        if not external_item_id or external_item_id != external_item_id.strip():
            raise _invalid(f"Row {row_number}: invalid item_id")
        item = resolved_items.get(external_item_id)
        if item is None:
            item = db.scalar(
                select(Item)
                .join(
                    ItemExternalIdentity,
                    (ItemExternalIdentity.item_id == Item.id)
                    & (ItemExternalIdentity.location_id == Item.location_id),
                )
                .where(
                    ItemExternalIdentity.location_id == membership.location_id,
                    ItemExternalIdentity.source_id == source.id,
                    ItemExternalIdentity.external_id == external_item_id,
                )
            )
            if item is None:
                raise _invalid(
                    f"Row {row_number}: item source reference not found", 422
                )
            resolved_items[external_item_id] = item
        period_text = row["period"]
        if not ISO_DATE.fullmatch(period_text):
            raise _invalid(f"Row {row_number}: period must be YYYY-MM-DD")
        try:
            period = date.fromisoformat(period_text)
        except ValueError as exc:
            raise _invalid(f"Row {row_number}: period must be YYYY-MM-DD") from exc
        quantity_text = row["quantity"]
        if not quantity_text:
            raise _invalid(f"Row {row_number}: missing quantity is not a zero value")
        if quantity_text != quantity_text.strip():
            raise _invalid(
                f"Row {row_number}: quantity cannot contain surrounding whitespace"
            )
        try:
            quantity = Decimal(quantity_text)
        except InvalidOperation as exc:
            raise _invalid(f"Row {row_number}: invalid quantity") from exc
        exponent = quantity.as_tuple().exponent
        if (
            not quantity.is_finite()
            or quantity < 0
            or quantity.is_signed()
            or not isinstance(exponent, int)
            or exponent < -3
        ):
            raise _invalid(
                f"Row {row_number}: quantity must be non-negative with at most 3 decimals"
            )
        if len(quantity.as_tuple().digits) > 18:
            raise _invalid(f"Row {row_number}: quantity exceeds supported precision")
        if row["unit"] != item.unit:
            raise _invalid(f"Row {row_number}: unit does not match the item")
        target_kind = row["target_kind"]
        if target_kind not in {"sales", "orders", "consumption", "simulated_demand"}:
            raise _invalid(f"Row {row_number}: unsupported target_kind")
        if source.kind == "synthetic" and target_kind != "simulated_demand":
            raise _invalid(
                f"Row {row_number}: synthetic demand must remain simulated_demand"
            )
        if row["source_id"] not in source_identifiers:
            raise _invalid(
                f"Row {row_number}: source identifier does not match registered source"
            )
        if source.generator_run_id == "synthetic-scenario-v1.0.0-seed-42":
            try:
                day_index_text = row["day_index"]
                if not day_index_text.isdecimal():
                    raise ValueError("day_index must contain decimal digits")
                day_index = int(day_index_text)
            except (KeyError, ValueError) as exc:
                raise _invalid(
                    f"Row {row_number}: seed-42 day_index is required"
                ) from exc
            if not 0 <= day_index < 120 or period != date(2026, 1, 1) + timedelta(
                days=day_index
            ):
                raise _invalid(
                    f"Row {row_number}: evaluation partition is not importable"
                )
            if row.get("location_id") != "SIM-LOCATION-001":
                raise _invalid(
                    f"Row {row_number}: seed-42 source location alias is invalid"
                )
        availability_text = row["availability_flag"]
        if availability_text == "":
            availability = None
        elif availability_text == "true":
            availability = True
        elif availability_text == "false":
            availability = False
        else:
            raise _invalid(f"Row {row_number}: invalid availability_flag")
        record_id = row["record_id"]
        if not record_id or len(record_id) > 200 or record_id != record_id.strip():
            raise _invalid(f"Row {row_number}: invalid record_id")
        value = (
            item.id,
            period,
            row.get("granularity", "day"),
            quantity,
            item.unit,
            target_kind,
            availability,
            source.id,
        )
        granularity = row.get("granularity", "day")
        if granularity not in {"day", "week", "month"}:
            raise _invalid(f"Row {row_number}: unsupported granularity")
        if row.get("split") not in {None, "", "history", "historical"}:
            raise _invalid(f"Row {row_number}: evaluation partition is not importable")
        if (
            source.generator_run_id == "synthetic-scenario-v1.0.0-seed-42"
            and granularity != "day"
        ):
            raise _invalid(
                f"Row {row_number}: seed-42 demand granularity must be daily"
            )
        series_key = (item.id, period, granularity)
        previous = seen_series.get(series_key)
        previous_record = seen_records.get(record_id)
        if previous is not None or previous_record is not None:
            if (previous is not None and previous != value) or (
                previous_record is not None and previous_record != value
            ):
                raise _invalid(
                    f"Row {row_number}: conflicting duplicate demand record", 409
                )
            if previous_record is None:
                raise _invalid(f"Row {row_number}: duplicate series period", 409)
            same_file_duplicates += 1
            continue
        seen_series[series_key] = value
        seen_records[record_id] = value
        parsed.append(
            {
                "item_id": item.id,
                "period": period,
                "granularity": granularity,
                "quantity": quantity,
                "unit": item.unit,
                "target_kind": target_kind,
                "availability_flag": availability,
                "source_record_id": record_id,
            }
        )
    if not parsed:
        raise _invalid("CSV contains no demand records")

    content_hash = hashlib.sha256(raw).hexdigest()
    idempotency_record, replay = start_request(
        db,
        membership,
        f"/api/v1/locations/{location_id}/imports/demand",
        idempotency_key,
        {"source_id": str(source_id), "content_hash": content_hash},
    )
    if replay is not None:
        return replay
    increment_location_revision(db, membership.location_id)

    import_id = uuid4()
    import_insert = (
        insert(DemandImport)
        .values(
            id=import_id,
            location_id=membership.location_id,
            source_id=source.id,
            actor_id=membership.user_id,
            content_hash=content_hash,
            row_count=len(parsed) + same_file_duplicates,
        )
        .on_conflict_do_nothing(
            constraint="uq_demand_imports_location_id_source_id_content_hash"
        )
        .returning(DemandImport.id)
    )
    persisted_import_id = db.scalar(import_insert)
    if persisted_import_id is None:
        persisted_import_id = db.scalar(
            select(DemandImport.id).where(
                DemandImport.location_id == membership.location_id,
                DemandImport.source_id == source.id,
                DemandImport.content_hash == content_hash,
            )
        )
    if persisted_import_id is None:
        raise RuntimeError("Demand import identity could not be resolved")

    inserted_count = 0
    duplicate_count = same_file_duplicates
    try:
        for observation in parsed:
            result = db.execute(
                insert(DemandObservation)
                .values(
                    id=uuid4(),
                    location_id=membership.location_id,
                    source_id=source.id,
                    import_id=persisted_import_id,
                    **observation,
                )
                .on_conflict_do_nothing(constraint="uq_demand_series_period")
                .returning(DemandObservation.id)
            )
            if result.scalar_one_or_none() is not None:
                inserted_count += 1
                continue
            existing = db.scalar(
                select(DemandObservation).where(
                    DemandObservation.location_id == membership.location_id,
                    DemandObservation.item_id == observation["item_id"],
                    DemandObservation.period == observation["period"],
                    DemandObservation.granularity == observation["granularity"],
                )
            )
            if existing is None or any(
                (
                    existing.quantity != observation["quantity"],
                    existing.unit != observation["unit"],
                    existing.target_kind != observation["target_kind"],
                    existing.availability_flag != observation["availability_flag"],
                    existing.source_id != source.id,
                    existing.source_record_id != observation["source_record_id"],
                )
            ):
                raise _invalid("Demand conflicts with an existing series record", 409)
            duplicate_count += 1
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise _invalid("Demand conflicts with an existing source record", 409) from exc

    response_body: dict[str, object] = {
        "import_id": str(persisted_import_id),
        "source_id": str(source.id),
        "record_count": len(parsed) + same_file_duplicates,
        "inserted_count": inserted_count,
        "duplicate_count": duplicate_count,
        "content_sha256": content_hash,
    }
    if idempotency_record is None:
        raise RuntimeError("New demand import did not create idempotency state")
    return finish_request(db, idempotency_record, response_body, 201)


@router.get("/demand")
def get_demand(
    location_id: UUID,
    membership: Annotated[Membership, Depends(require_membership)],
    db: DatabaseSession,
    item_id: UUID,
    from_date: Annotated[date, Query(alias="from")],
    to_date: Annotated[date, Query(alias="to")],
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, object]:
    if from_date > to_date:
        raise _invalid("from must not be after to")
    item_exists = db.scalar(
        select(Item.id).where(
            Item.id == item_id, Item.location_id == membership.location_id
        )
    )
    if item_exists is None:
        raise _invalid("Item not found", 404)
    after = _decode_demand_cursor(cursor)
    statement = (
        select(DemandObservation, DataSource)
        .join(DataSource, DataSource.id == DemandObservation.source_id)
        .where(
            DemandObservation.location_id == membership.location_id,
            DemandObservation.item_id == item_id,
            DemandObservation.period >= from_date,
            DemandObservation.period <= to_date,
        )
    )
    if after is not None:
        statement = statement.where(
            or_(
                DemandObservation.period > after[0],
                and_(
                    DemandObservation.period == after[0],
                    DemandObservation.id > after[1],
                ),
            )
        )
    rows = db.execute(
        statement.order_by(DemandObservation.period, DemandObservation.id).limit(
            limit + 1
        )
    ).all()
    page = rows[:limit]
    return {
        "items": [
            {
                "record_id": row.source_record_id,
                "item_id": str(row.item_id),
                "period": row.period.isoformat(),
                "granularity": row.granularity,
                "quantity": str(row.quantity),
                "unit": row.unit,
                "target_kind": row.target_kind,
                "availability_flag": row.availability_flag,
                "source_id": str(source.id),
                "source_record_id": row.source_record_id,
                "provenance": {
                    "kind": source.kind,
                    "origin": source.origin,
                    "version": source.version,
                    "generator_run_id": source.generator_run_id,
                    "content_hash": source.content_hash,
                },
            }
            for row, source in page
        ],
        "next_cursor": (
            _encode_demand_cursor(page[-1][0].period, page[-1][0].id)
            if len(rows) > limit
            else None
        ),
    }
