from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.models import Location


def increment_location_revision(db: Session, location_id: int) -> int:
    location = db.scalar(
        select(Location)
        .where(Location.id == location_id)
        .with_for_update(key_share=True)
    )
    if location is None:
        raise HTTPException(404, "Location not found")
    location.revision += 1
    db.flush()
    return location.revision
