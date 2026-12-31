from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.exc import TimeoutError as SQLAlchemyTimeoutError
from sqlalchemy.orm import joinedload
from starlette.responses import JSONResponse

from api.agent import router as agent_router
from api.auth import (
    COOKIE_NAME,
    DatabaseSession,
    csrf_value,
    current_user,
    digest,
    issue_session,
    password_hash,
    require_csrf,
)
from api.database import check_database
from api.demand import router as demand_router
from api.inventory import router as inventory_router
from api.master_data import router as master_data_router
from api.metrics import router as metrics_router
from api.models import AuthSession, Membership, User
from api.procurement_plans import router as procurement_plans_router
from api.proposals import router as proposals_router
from api.risk_reports import router as risk_reports_router
from api.snapshots import router as snapshots_router
from api.waste_inbound import router as waste_inbound_router

app = FastAPI(title="NIRWASTE API")
app.include_router(agent_router)
app.include_router(master_data_router)
app.include_router(metrics_router)
app.include_router(demand_router)
app.include_router(inventory_router)
app.include_router(waste_inbound_router)
app.include_router(snapshots_router)
app.include_router(risk_reports_router)
app.include_router(procurement_plans_router)
app.include_router(proposals_router)


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request.state.request_id = str(uuid4())
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    return response


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    code = {
        401: "UNAUTHENTICATED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        409: "CONFLICT",
        413: "PAYLOAD_TOO_LARGE",
        422: "INVALID_INPUT",
        429: "RATE_LIMITED",
        503: "DEPENDENCY_UNAVAILABLE",
    }.get(exc.status_code, "REQUEST_FAILED")
    message = str(exc.detail)
    if message.startswith("STALE_PROPOSAL: "):
        code = "STALE_PROPOSAL"
        message = message.removeprefix("STALE_PROPOSAL: ")
    if message.startswith("PROPOSAL_EXPIRED: "):
        code = "PROPOSAL_EXPIRED"
        message = message.removeprefix("PROPOSAL_EXPIRED: ")
    if message.startswith("HORIZON_UNSUPPORTED: "):
        code = "HORIZON_UNSUPPORTED"
        message = message.removeprefix("HORIZON_UNSUPPORTED: ")
    return JSONResponse(
        status_code=exc.status_code,
        headers=exc.headers,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": getattr(request.state, "request_id", str(uuid4())),
                "details": {},
            }
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    details = [
        {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "INVALID_INPUT",
                "message": "Request validation failed",
                "request_id": getattr(request.state, "request_id", str(uuid4())),
                "details": details,
            }
        },
    )


class Liveness(BaseModel):
    status: Literal["ok"] = "ok"


@app.get("/health/live")
async def live() -> Liveness:
    return Liveness()


@app.get("/health/ready")
async def ready() -> Liveness:
    try:
        check_database()
    except OperationalError, SQLAlchemyTimeoutError, DBAPIError:
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    return Liveness()


class LoginRequest(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or len(value) > 320:
            raise ValueError("Invalid email")
        return value


@app.post("/session", status_code=201)
def login(body: LoginRequest, response: Response, db: DatabaseSession):
    user = db.scalar(select(User).where(User.email == body.email))
    valid = (
        password_hash.verify(body.password, user.password_hash)
        if user
        else password_hash.verify(
            body.password, password_hash.hash("invalid-account-password")
        )
    )
    if not user or user.disabled or not valid:
        raise HTTPException(401, "Invalid credentials")
    issue_session(user, db, response)
    db.commit()
    memberships = db.scalars(
        select(Membership)
        .where(Membership.user_id == user.id)
        .options(joinedload(Membership.location))
    )
    return {
        "actor": {"id": str(user.public_id), "email": user.email},
        "memberships": [
            {"location_id": str(m.location.public_id), "role": m.role}
            for m in memberships
        ],
    }


@app.get("/session")
def get_current_session(
    request: Request,
    user: Annotated[User, Depends(current_user)],
    db: DatabaseSession,
):
    token = request.cookies.get(COOKIE_NAME)
    assert token is not None
    memberships = db.scalars(
        select(Membership)
        .where(Membership.user_id == user.id)
        .options(joinedload(Membership.location))
    )
    return {
        "actor": {"id": str(user.public_id), "email": user.email},
        "csrf_token": csrf_value(token),
        "memberships": [
            {"location_id": str(m.location.public_id), "role": m.role}
            for m in memberships
        ],
    }


@app.delete("/session", status_code=204, dependencies=[Depends(require_csrf)])
def logout(
    request: Request,
    response: Response,
    db: DatabaseSession,
    user: Annotated[User, Depends(current_user)],
) -> None:
    token = request.cookies.get(COOKIE_NAME)
    session = db.get(AuthSession, digest(token or ""))
    if session and session.user_id == user.id:
        session.revoked_at = datetime.now(UTC)
        db.commit()
    response.delete_cookie(
        COOKIE_NAME, path="/", secure=True, httponly=True, samesite="lax"
    )
