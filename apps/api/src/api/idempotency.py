import hashlib
import json
from typing import Any

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from api.models import IdempotencyRecord, Membership


def start_request(
    db: Session,
    membership: Membership,
    route: str,
    key: str,
    payload: dict[str, Any],
) -> tuple[IdempotencyRecord | None, JSONResponse | None]:
    if not key.strip() or len(key) > 128:
        raise HTTPException(422, "Invalid Idempotency-Key")
    body = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    request_digest = hashlib.sha256(body.encode()).hexdigest()
    scope = {
        "actor_id": membership.user_id,
        "location_id": membership.location_id,
        "route": route,
        "key": key,
    }
    result = db.execute(
        insert(IdempotencyRecord)
        .values(
            **scope, request_digest=request_digest, response_status=0, response_body={}
        )
        .on_conflict_do_nothing(
            index_elements=["actor_id", "location_id", "route", "key"]
        )
        .returning(IdempotencyRecord.id)
    )
    record_id = result.scalar_one_or_none()
    record = db.scalar(
        select(IdempotencyRecord)
        .where(
            IdempotencyRecord.actor_id == scope["actor_id"],
            IdempotencyRecord.location_id == scope["location_id"],
            IdempotencyRecord.route == route,
            IdempotencyRecord.key == key,
        )
        .with_for_update()
    )
    if record is None:
        raise RuntimeError("Idempotency record disappeared during request")
    if record_id is None:
        if record.request_digest != request_digest:
            raise HTTPException(
                409, "Idempotency-Key was already used with another request"
            )
        if record.response_status == 0:
            raise HTTPException(409, "Matching request is still in progress")
        return None, JSONResponse(
            status_code=record.response_status,
            content=record.response_body,
            headers={"Idempotency-Replayed": "true"},
        )
    return record, None


def finish_request(
    db: Session,
    record: IdempotencyRecord,
    body: dict[str, Any],
    status_code: int,
) -> JSONResponse:
    record.response_body = body
    record.response_status = status_code
    db.commit()
    return JSONResponse(status_code=status_code, content=body)
