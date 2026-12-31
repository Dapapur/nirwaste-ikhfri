import base64
import binascii
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.auth import DatabaseSession, require_csrf, require_membership, require_operator
from api.idempotency import finish_request, start_request
from api.models import (
    Location,
    Membership,
    ProcurementPlan,
    ProcurementProposal,
    ProposalDecision,
    User,
)
from api.procurement_plans import _plan_response

router = APIRouter(prefix="/api/v1/locations/{location_id}")
OPERATIONAL_ZONE = ZoneInfo("Asia/Jakarta")
MAX_PROPOSAL_LIFETIME = timedelta(hours=24)


def utc_now() -> datetime:
    return datetime.now(UTC)


def proposal_expiration(created_at: datetime, operational_date: date) -> datetime:
    created_at = created_at.astimezone(UTC)
    midnight = datetime.combine(
        operational_date + timedelta(days=1), time.min, OPERATIONAL_ZONE
    ).astimezone(UTC)
    return min(created_at + MAX_PROPOSAL_LIFETIME, midnight)


class ProposalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_id: UUID


class DecisionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["approve", "reject"]
    expected_version: int = Field(ge=1, strict=True)
    reason: str | None = Field(default=None, max_length=500)


def _cursor(value: UUID) -> str:
    return base64.urlsafe_b64encode(value.bytes).decode("ascii").rstrip("=")


def _decode_cursor(value: str | None) -> UUID | None:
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


def _current_location(db: Session, location_id: int) -> Location:
    location = db.scalar(
        select(Location)
        .where(Location.id == location_id)
        .with_for_update(key_share=True)
    )
    if location is None:
        raise HTTPException(404, "Location not found")
    return location


def _effective_status(
    proposal: ProcurementProposal, current_revision: int, now: datetime
) -> str:
    if proposal.status in {"approved", "rejected"}:
        return proposal.status
    if now >= proposal.expires_at:
        return "expired"
    if proposal.status == "pending" and proposal.location_revision != current_revision:
        return "stale"
    return proposal.status


def _effective_status_expression(current_revision: int, now: datetime):
    return case(
        (
            ProcurementProposal.status.in_(["approved", "rejected"]),
            ProcurementProposal.status,
        ),
        (
            (ProcurementProposal.status == "pending")
            & (ProcurementProposal.expires_at <= now),
            "expired",
        ),
        (
            (ProcurementProposal.status == "pending")
            & (ProcurementProposal.location_revision != current_revision),
            "stale",
        ),
        else_=ProcurementProposal.status,
    )


def _response(
    proposal: ProcurementProposal, current_revision: int, now: datetime
) -> dict[str, object]:
    return {
        "proposal_id": str(proposal.id),
        "location_id": str(proposal.evidence["location_id"]),
        "plan_id": str(proposal.plan_id),
        "snapshot_id": str(proposal.snapshot_id),
        "risk_report_id": str(proposal.risk_report_id),
        "location_revision": proposal.location_revision,
        "version": proposal.version,
        "status": _effective_status(proposal, current_revision, now),
        "evidence": proposal.evidence,
        "created_at": proposal.created_at.isoformat(),
        "expires_at": proposal.expires_at.isoformat(),
    }


def _decision_response(
    decision: ProposalDecision, actor: User, status: str
) -> dict[str, object]:
    return {
        "decision_id": str(decision.id),
        "proposal_id": str(decision.proposal_id),
        "action": decision.action,
        "actor_id": str(actor.public_id),
        "decided_at": decision.decided_at.isoformat(),
        "proposal_version": decision.proposal_version,
        "version": decision.resulting_version,
        "location_revision": decision.location_revision,
        "reason": decision.reason,
        "status": status,
    }


@router.post("/proposals", status_code=201, dependencies=[Depends(require_csrf)])
def create_proposal(
    location_id: UUID,
    body: ProposalCreate,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    route = f"/api/v1/locations/{location_id}/proposals"
    record, replay = start_request(
        db, membership, route, idempotency_key, body.model_dump(mode="json")
    )
    if replay is not None:
        return replay

    location = _current_location(db, membership.location_id)
    now = utc_now()
    plan = db.scalar(
        select(ProcurementPlan).where(
            ProcurementPlan.id == body.plan_id,
            ProcurementPlan.location_id == membership.location_id,
        )
    )
    if plan is None:
        raise HTTPException(404, "Procurement plan not found")
    if location.revision != plan.snapshot_revision:
        raise HTTPException(409, "STALE_PROPOSAL: Create a new procurement plan")
    if now >= proposal_expiration(plan.created_at, plan.cutoff):
        raise HTTPException(409, "Procurement plan has expired")
    existing = db.scalar(
        select(ProcurementProposal).where(
            ProcurementProposal.plan_id == plan.id,
            ProcurementProposal.location_id == membership.location_id,
        )
    )
    if existing is not None:
        raise HTTPException(409, "Procurement plan already has a proposal")

    expires_at = proposal_expiration(now, plan.cutoff)
    proposal = ProcurementProposal(
        id=uuid4(),
        location_id=membership.location_id,
        plan_id=plan.id,
        snapshot_id=plan.snapshot_id,
        risk_report_id=plan.risk_report_id,
        created_by=membership.user_id,
        location_revision=plan.snapshot_revision,
        version=1,
        status="pending",
        evidence=_plan_response(db, plan),
        created_at=now,
        expires_at=expires_at,
    )
    db.add(proposal)
    db.flush()
    if record is None:
        raise RuntimeError("Proposal idempotency record disappeared")
    try:
        return finish_request(
            db, record, _response(proposal, location.revision, now), 201
        )
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Procurement plan already has a proposal") from None


@router.get("/proposals")
def list_proposals(
    location_id: UUID,
    membership: Annotated[Membership, Depends(require_membership)],
    db: DatabaseSession,
    status: Literal["pending", "approved", "rejected", "stale", "expired"]
    | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, object]:
    after = _decode_cursor(cursor)
    statement = (
        select(ProcurementProposal, Location.revision)
        .join(Location, Location.id == ProcurementProposal.location_id)
        .where(ProcurementProposal.location_id == membership.location_id)
    )
    if after is not None:
        statement = statement.where(ProcurementProposal.id > after)
    if status == "expired":
        statement = statement.where(
            ProcurementProposal.status == "pending",
            ProcurementProposal.expires_at <= utc_now(),
        )
    elif status == "stale":
        statement = statement.where(
            ProcurementProposal.status == "pending",
            ProcurementProposal.location_revision != Location.revision,
        )
    elif status is not None:
        statement = statement.where(ProcurementProposal.status == status)
        if status == "pending":
            statement = statement.where(
                ProcurementProposal.location_revision == Location.revision,
                ProcurementProposal.expires_at > utc_now(),
            )
    rows = list(db.execute(statement.order_by(ProcurementProposal.id).limit(limit + 1)))
    page = rows[:limit]
    return {
        "items": [
            _response(proposal, revision, utc_now()) for proposal, revision in page
        ],
        "next_cursor": _cursor(page[-1][0].id) if len(rows) > limit else None,
    }


@router.get("/proposals/{proposal_id}")
def get_proposal(
    location_id: UUID,
    proposal_id: UUID,
    membership: Annotated[Membership, Depends(require_membership)],
    db: DatabaseSession,
) -> dict[str, object]:
    row = db.execute(
        select(ProcurementProposal, Location.revision)
        .join(Location, Location.id == ProcurementProposal.location_id)
        .where(
            ProcurementProposal.id == proposal_id,
            ProcurementProposal.location_id == membership.location_id,
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "Proposal not found")
    proposal, revision = row
    return _response(proposal, revision, utc_now())


@router.post(
    "/proposals/{proposal_id}/decision",
    dependencies=[Depends(require_csrf)],
)
def decide_proposal(
    location_id: UUID,
    proposal_id: UUID,
    body: DecisionCreate,
    membership: Annotated[Membership, Depends(require_operator)],
    db: DatabaseSession,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
) -> JSONResponse:
    route = f"/api/v1/locations/{location_id}/proposals/{proposal_id}/decision"
    record, replay = start_request(
        db, membership, route, idempotency_key, body.model_dump(mode="json")
    )
    if replay is not None:
        return replay

    location = _current_location(db, membership.location_id)
    proposal = db.scalar(
        select(ProcurementProposal)
        .where(
            ProcurementProposal.id == proposal_id,
            ProcurementProposal.location_id == membership.location_id,
        )
        .with_for_update()
    )
    if proposal is None:
        raise HTTPException(404, "Proposal not found")
    if proposal.status != "pending":
        raise HTTPException(409, "Proposal already has a terminal decision")
    if proposal.version != body.expected_version:
        raise HTTPException(409, "Proposal version is stale")
    if proposal.location_revision != location.revision:
        raise HTTPException(409, "STALE_PROPOSAL: Re-evaluate the proposal")

    actor = db.get(User, membership.user_id)
    if actor is None or actor.disabled:
        raise HTTPException(401, "Authentication required")
    now = utc_now()
    if now >= proposal.expires_at:
        raise HTTPException(409, "PROPOSAL_EXPIRED: Proposal has expired")
    resulting_status = "approved" if body.action == "approve" else "rejected"
    decision = ProposalDecision(
        id=uuid4(),
        proposal_id=proposal.id,
        location_id=membership.location_id,
        proposal_version=proposal.version,
        resulting_version=proposal.version + 1,
        action=body.action,
        actor_id=membership.user_id,
        location_revision=location.revision,
        reason=body.reason,
        decided_at=now,
    )
    db.add(decision)
    proposal.status = resulting_status
    proposal.version += 1
    db.flush()
    if record is None:
        raise RuntimeError("Decision idempotency record disappeared")
    return finish_request(
        db,
        record,
        _decision_response(decision, actor, resulting_status),
        200,
    )
