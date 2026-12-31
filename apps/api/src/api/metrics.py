"""Authenticated location metrics endpoint."""

from datetime import date
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, text

from api.auth import DatabaseSession, require_membership
from api.metrics_service import compute_metrics
from api.models import Membership

router = APIRouter(prefix="/api/v1/locations/{location_id}")


@router.get("/metrics")
def get_metrics(
    location_id: UUID,
    membership: Annotated[Membership, Depends(require_membership)],
    db: DatabaseSession,
    from_date: Annotated[date, Query(alias="from")],
    to_date: Annotated[date, Query(alias="to")],
    provenance: Literal["observed", "synthetic", "derived"] | None = None,
    item_ids: Annotated[list[UUID] | None, Query(max_length=100)] = None,
) -> dict[str, Any]:
    db.rollback()
    with db.begin():
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        active_membership = db.scalar(
            select(Membership).where(
                Membership.id == membership.id,
                Membership.user_id == membership.user_id,
                Membership.location_id == membership.location_id,
            )
        )
        if active_membership is None:
            raise HTTPException(404, "Location not found")
        return compute_metrics(
            db,
            active_membership,
            from_date=from_date,
            to_date=to_date,
            provenance=provenance,
            item_ids=item_ids,
        )
