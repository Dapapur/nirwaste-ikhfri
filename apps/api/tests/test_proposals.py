from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from datetime import date as calendar_date
from decimal import Decimal
from threading import Barrier, Event
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select
from test_master_data import PASSWORD, _headers, _supplier, _term_payload
from test_snapshots_forecasts import AS_OF, _seed_scenario

from api.database import SessionLocal
from api.forecasting import ForecastMethod
from api.models import (
    DemandObservation,
    Inbound,
    InventoryMovement,
    Location,
    Membership,
    ProcurementProposal,
    ProposalDecision,
    Supplier,
)


def _pending_proposal(account, monkeypatch, *, proposal_now=None, as_of=AS_OF):
    from api import proposals

    monkeypatch.setattr(
        proposals,
        "utc_now",
        lambda: proposal_now or datetime(2026, 5, 1, 7, tzinfo=UTC),
    )
    client, location, csrf, source_id, items, _batches, batch_ids = _seed_scenario(
        account
    )
    base = f"/api/v1/locations/{location}"
    supplier = _supplier(client, location, csrf, source_id, "SYN-SUPPLIER-019")
    term = client.post(
        f"{base}/supplier-terms",
        headers=_headers(csrf),
        json=_term_payload(
            next(iter(items.values())), supplier["supplier_id"], source_id
        ),
    )
    assert term.status_code == 201, term.text
    snapshot_response = client.post(
        f"{base}/snapshots",
        headers=_headers(csrf),
        json={"as_of": as_of.isoformat()},
    )
    assert snapshot_response.status_code == 201, snapshot_response.text
    snapshot = snapshot_response.json()
    forecast_response = client.post(
        f"{base}/forecasts",
        headers=_headers(csrf),
        json={"snapshot_id": snapshot["snapshot_id"], "item_ids": list(items.values())},
    )
    assert forecast_response.status_code == 201, forecast_response.text
    forecast = forecast_response.json()
    risk_response = client.post(
        f"{base}/risk-reports",
        headers=_headers(csrf),
        json={
            "snapshot_id": snapshot["snapshot_id"],
            "forecast_ids": [forecast["forecast_id"]],
        },
    )
    assert risk_response.status_code == 201, risk_response.text
    risk = risk_response.json()
    priority = list(items.values())
    plan_response = client.post(
        f"{base}/procurement-plans",
        headers=_headers(csrf),
        json={
            "snapshot_id": snapshot["snapshot_id"],
            "risk_report_id": risk["risk_report_id"],
            "forecast_ids": [forecast["forecast_id"]],
            "budget_idr": 500_000,
            "item_priority": priority,
            "order_bounds": {item_id: "20" for item_id in priority},
        },
    )
    assert plan_response.status_code == 201, plan_response.text
    plan = plan_response.json()
    proposal_response = client.post(
        f"{base}/proposals",
        headers=_headers(csrf, "proposal-create-once"),
        json={"plan_id": plan["plan_id"]},
    )
    assert proposal_response.status_code == 201, proposal_response.text
    return (
        client,
        location,
        csrf,
        source_id,
        base,
        plan,
        proposal_response.json(),
        batch_ids,
    )


def _decision(
    client: TestClient, base: str, csrf: str, proposal_id: str, action: str, key=None
):
    return client.post(
        f"{base}/proposals/{proposal_id}/decision",
        headers=_headers(csrf, key),
        json={"action": action, "expected_version": 1},
    )


def test_public_benchmark_forecaster_test_override_flows_through_domain_services(
    account, monkeypatch
):
    from api import snapshots

    monkeypatch.setattr(snapshots, "PROVISIONAL_METHOD", ForecastMethod.TRAILING_MEAN)
    client, _location, csrf, _source_id, base, plan, proposal, _batch_ids = (
        _pending_proposal(account, monkeypatch)
    )

    assert proposal["status"] == "pending"
    assert proposal["plan_id"] == plan["plan_id"]
    assert plan["total_cost_idr"] <= plan["budget_idr"]
    assert all(
        line["supplier_id"] is not None
        for line in plan["lines"]
        if Decimal(line["quantity"] or "0") > 0
    )
    risk_response = client.get(f"{base}/risk-reports/{plan['risk_report_id']}")
    assert risk_response.status_code == 200, risk_response.text
    risk = risk_response.json()
    assert len(risk["items"]) == 5
    assert sum(len(item["daily"]) for item in risk["items"]) == 35
    assert risk["forecasts"][0]["model"] == ForecastMethod.TRAILING_MEAN.value
    assert risk["forecasts"][0]["model_version"] == "baseline-v1"
    assert risk["forecasts"][0]["provisional"] is True

    forecast_id = risk["forecasts"][0]["forecast_id"]
    forecast_response = client.get(f"{base}/forecasts/{forecast_id}")
    assert forecast_response.status_code == 200, forecast_response.text
    forecast = forecast_response.json()
    assert forecast["model"] == ForecastMethod.TRAILING_MEAN.value
    assert forecast["model_version"] == "baseline-v1"
    assert forecast["provisional"] is True
    assert forecast["cutoff"] == "2026-05-01"
    assert forecast["horizon_days"] == 7

    first_item = forecast["items"][0]
    with SessionLocal() as db:
        history = list(
            db.scalars(
                select(DemandObservation)
                .where(
                    DemandObservation.location_id == account[1],
                    DemandObservation.item_id == UUID(first_item["item_id"]),
                    DemandObservation.period < calendar_date(2026, 5, 1),
                )
                .order_by(DemandObservation.period)
            )
        )
        decisions = db.scalar(
            select(func.count())
            .select_from(ProposalDecision)
            .where(ProposalDecision.proposal_id == UUID(proposal["proposal_id"]))
        )
    window = [row.quantity for row in history[-7:]]
    assert len(window) == 7
    expected = []
    for _ in range(7):
        point = sum(window, start=Decimal(0)) / Decimal(7)
        expected.append(point)
        window = [*window[1:], point]
    storage_quantum = Decimal("0.000000000000000001")
    assert [Decimal(point["quantity"]) for point in first_item["points"]] == [
        point.quantize(storage_quantum) for point in expected
    ]
    assert decisions == 0

    replay = client.post(
        f"{base}/proposals",
        headers=_headers(csrf, "proposal-create-once"),
        json={"plan_id": plan["plan_id"]},
    )
    assert replay.status_code == 201
    assert replay.headers["Idempotency-Replayed"] == "true"
    assert replay.json() == proposal


def _operator_client(email: str) -> tuple[TestClient, str]:
    from api.main import app

    client = TestClient(app, base_url="https://test")
    assert (
        client.post("/session", json={"email": email, "password": PASSWORD}).status_code
        == 201
    )
    return client, client.get("/session").json()["csrf_token"]


def test_proposal_copies_persisted_plan_and_approval_is_internal_only(
    account, monkeypatch
):
    client, _location, csrf, _source_id, base, plan, proposal, _batch_ids = (
        _pending_proposal(account, monkeypatch)
    )
    assert proposal["status"] == "pending"
    assert proposal["version"] == 1
    assert proposal["location_revision"] == plan["location_revision"]
    assert proposal["evidence"] == plan
    replay = client.post(
        f"{base}/proposals",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "proposal-create-once"},
        json={"plan_id": plan["plan_id"]},
    )
    assert replay.status_code == 201
    assert replay.json() == proposal
    invalid = client.post(
        f"{base}/proposals",
        headers=_headers(csrf),
        json={"plan_id": plan["plan_id"], "quantities": {}},
    )
    assert invalid.status_code == 422
    assert client.get(f"{base}/proposals/{proposal['proposal_id']}").json() == proposal
    listed = client.get(f"{base}/proposals").json()
    assert [row["proposal_id"] for row in listed["items"]] == [proposal["proposal_id"]]

    before_movements = _movement_count(account[1])
    before_inbound = _inbound_count(account[1])
    response = _decision(
        client, base, csrf, proposal["proposal_id"], "approve", "approved-once"
    )
    assert response.status_code == 200, response.text
    decision = response.json()
    assert decision["status"] == "approved"
    assert decision["actor_id"] == account[3]
    assert decision["proposal_version"] == 1
    assert decision["version"] == 2
    same_key_replay = client.post(
        f"{base}/proposals/{proposal['proposal_id']}/decision",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "approved-once"},
        json={"action": "approve", "expected_version": 1},
    )
    assert same_key_replay.status_code == 200
    assert same_key_replay.json() == decision
    conflicting_replay = client.post(
        f"{base}/proposals/{proposal['proposal_id']}/decision",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "approved-once"},
        json={"action": "reject", "expected_version": 1},
    )
    assert conflicting_replay.status_code == 409
    assert (
        client.get(f"{base}/proposals/{proposal['proposal_id']}").json()["status"]
        == "approved"
    )
    assert _movement_count(account[1]) == before_movements
    assert _inbound_count(account[1]) == before_inbound
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ProposalDecision)
                .where(ProposalDecision.proposal_id == proposal["proposal_id"])
            )
            == 1
        )


def test_rejection_is_terminal_and_conflicting_same_key_replays_conflict(
    account, monkeypatch
):
    client, _location, csrf, _source_id, base, _plan, proposal, _batch_ids = (
        _pending_proposal(account, monkeypatch)
    )
    response = _decision(
        client, base, csrf, proposal["proposal_id"], "reject", "reject-once"
    )
    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
    conflict = client.post(
        f"{base}/proposals/{proposal['proposal_id']}/decision",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "reject-once"},
        json={"action": "approve", "expected_version": 1},
    )
    assert conflict.status_code == 409
    retry_new_key = _decision(client, base, csrf, proposal["proposal_id"], "approve")
    assert retry_new_key.status_code == 409
    assert (
        client.get(f"{base}/proposals/{proposal['proposal_id']}").json()["status"]
        == "rejected"
    )


def test_revision_change_makes_proposal_stale_and_blocks_approval(account, monkeypatch):
    client, _location, csrf, source_id, base, _plan, proposal, batch_ids = (
        _pending_proposal(account, monkeypatch)
    )
    response = client.post(
        f"{base}/inventory/movements",
        headers=_headers(csrf),
        json={
            "event_id": str(uuid4()),
            "batch_id": batch_ids[0],
            "kind": "adjustment_in",
            "quantity": "1",
            "unit": "kg",
            "occurred_at": "2026-05-01T00:00:00Z",
            "source_id": source_id,
        },
    )
    assert response.status_code == 201, response.text
    stale = client.get(f"{base}/proposals/{proposal['proposal_id']}")
    assert stale.status_code == 200
    assert stale.json()["status"] == "stale"
    decision = _decision(client, base, csrf, proposal["proposal_id"], "approve")
    assert decision.status_code == 409
    assert decision.json()["error"]["code"] == "STALE_PROPOSAL"
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ProposalDecision)
                .where(ProposalDecision.proposal_id == proposal["proposal_id"])
            )
            == 0
        )


def test_supplier_change_makes_proposal_stale(account, monkeypatch):
    client, _location, csrf, _source_id, base, _plan, proposal, _batch_ids = (
        _pending_proposal(account, monkeypatch)
    )
    with SessionLocal() as db:
        supplier_id = db.scalar(
            select(Supplier.id).where(
                Supplier.location_id == account[1],
                Supplier.code == "SYN-SUPPLIER-019",
            )
        )
        assert supplier_id is not None
    changed = client.patch(
        f"{base}/suppliers/{supplier_id}",
        headers=_headers(csrf),
        json={"active": False},
    )
    assert changed.status_code == 200, changed.text
    assert (
        client.get(f"{base}/proposals/{proposal['proposal_id']}").json()["status"]
        == "stale"
    )
    decision = _decision(client, base, csrf, proposal["proposal_id"], "approve")
    assert decision.status_code == 409
    assert decision.json()["error"]["code"] == "STALE_PROPOSAL"


def test_operational_day_expiry_boundary_filters_and_blocks_decision(
    account, monkeypatch
):
    from api import proposals as proposal_service

    client, _location, csrf, _source_id, base, _plan, proposal, _batch_ids = (
        _pending_proposal(account, monkeypatch)
    )
    assert proposal["expires_at"] == "2026-05-01T17:00:00+00:00"
    monkeypatch.setattr(
        proposal_service,
        "utc_now",
        lambda: datetime(2026, 5, 1, 16, 59, 59, tzinfo=UTC),
    )
    assert (
        client.get(f"{base}/proposals/{proposal['proposal_id']}").json()["status"]
        == "pending"
    )
    monkeypatch.setattr(
        proposal_service, "utc_now", lambda: datetime(2026, 5, 1, 17, tzinfo=UTC)
    )
    assert (
        client.get(f"{base}/proposals/{proposal['proposal_id']}").json()["status"]
        == "expired"
    )
    assert (
        client.get(f"{base}/proposals?status=expired").json()["items"][0]["status"]
        == "expired"
    )
    denied = _decision(client, base, csrf, proposal["proposal_id"], "approve")
    assert denied.status_code == 409
    assert denied.json()["error"]["code"] == "PROPOSAL_EXPIRED"


def test_december_operational_day_boundary_matches_independent_utc_oracle():
    from api.proposals import proposal_expiration

    created_at = datetime.fromisoformat("2026-12-12T17:00:00+07:00")
    expires_at = proposal_expiration(created_at, calendar_date(2026, 12, 12))
    assert expires_at.isoformat() == "2026-12-12T17:00:00+00:00"
    assert expires_at.astimezone(ZoneInfo("Asia/Jakarta")).isoformat() == (
        "2026-12-13T00:00:00+07:00"
    )


def test_december_boundary_uses_real_proposal_endpoints(account, monkeypatch):
    from api import proposals as proposal_service
    from api.models import ProcurementPlan

    creation = datetime.fromisoformat("2026-12-12T17:00:00+07:00")
    operational_day = calendar_date(2026, 12, 12)
    client, _location, csrf, _source, base, plan, first, _batches = _pending_proposal(
        account, monkeypatch, proposal_now=creation, as_of=operational_day
    )
    expected_utc = "2026-12-12T17:00:00+00:00"
    assert first["expires_at"] == expected_utc

    with SessionLocal.begin() as db:
        original = db.get(ProcurementPlan, plan["plan_id"])
        assert original is not None
        values = {
            column.key: getattr(original, column.key)
            for column in inspect(ProcurementPlan).mapper.column_attrs
            if column.key != "id"
        }
        second_plan = ProcurementPlan(id=uuid4(), **values)
        db.add(second_plan)
        second_plan_id = str(second_plan.id)
    second_created = client.post(
        f"{base}/proposals",
        headers=_headers(csrf, "december-second-proposal"),
        json={"plan_id": second_plan_id},
    )
    assert second_created.status_code == 201, second_created.text
    second = second_created.json()
    assert second["expires_at"] == expected_utc

    before_revision = _location_revision(account[1])
    before_movements = _movement_count(account[1])
    before_inbound = _inbound_count(account[1])
    monkeypatch.setattr(
        proposal_service,
        "utc_now",
        lambda: datetime.fromisoformat("2026-12-12T23:59:59+07:00"),
    )
    first_pending = client.get(f"{base}/proposals/{first['proposal_id']}")
    assert first_pending.status_code == 200
    assert first_pending.json()["status"] == "pending"
    approved = _decision(client, base, csrf, first["proposal_id"], "approve")
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"

    monkeypatch.setattr(
        proposal_service,
        "utc_now",
        lambda: datetime.fromisoformat("2026-12-13T00:00:00+07:00"),
    )
    expired = client.get(f"{base}/proposals/{second['proposal_id']}")
    assert expired.status_code == 200
    assert expired.json()["status"] == "expired"
    denied = _decision(client, base, csrf, second["proposal_id"], "approve")
    assert denied.status_code == 409
    assert denied.json()["error"]["code"] == "PROPOSAL_EXPIRED"
    assert _location_revision(account[1]) == before_revision
    assert _movement_count(account[1]) == before_movements
    assert _inbound_count(account[1]) == before_inbound
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ProposalDecision)
                .where(ProposalDecision.proposal_id == first["proposal_id"])
            )
            == 1
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(ProposalDecision)
                .where(ProposalDecision.proposal_id == second["proposal_id"])
            )
            == 0
        )


def _location_revision(location_id: int) -> int:
    with SessionLocal() as db:
        row = db.get(Location, location_id)
        assert row is not None
        return row.revision


def test_expired_plan_cannot_be_used_to_create_a_proposal(account, monkeypatch):
    from api import proposals as proposal_service

    client, _location, csrf, _source, base, plan, _proposal, _batches = (
        _pending_proposal(account, monkeypatch)
    )
    monkeypatch.setattr(
        proposal_service, "utc_now", lambda: datetime(2026, 5, 2, 0, tzinfo=UTC)
    )
    response = client.post(
        f"{base}/proposals",
        headers=_headers(csrf, "expired-plan-new-proposal"),
        json={"plan_id": plan["plan_id"]},
    )
    assert response.status_code == 409
    assert client.get(f"{base}/proposals?status=expired").status_code == 200


def test_approved_decision_replay_survives_expiration(account, monkeypatch):
    from api import proposals as proposal_service

    client, _location, csrf, _source_id, base, _plan, proposal, _batch_ids = (
        _pending_proposal(account, monkeypatch)
    )
    first = _decision(
        client, base, csrf, proposal["proposal_id"], "approve", "before-expiry"
    )
    assert first.status_code == 200
    monkeypatch.setattr(
        proposal_service, "utc_now", lambda: datetime(2026, 5, 1, 17, tzinfo=UTC)
    )
    replay = _decision(
        client, base, csrf, proposal["proposal_id"], "approve", "before-expiry"
    )
    assert replay.status_code == 200
    assert replay.json() == first.json()
    assert (
        client.get(f"{base}/proposals/{proposal['proposal_id']}").json()["status"]
        == "approved"
    )


def test_expiration_is_checked_after_location_lock_wait(account, monkeypatch):
    from api import proposals as proposal_service

    _client, _location, _csrf, _source, base, _plan, proposal, _batches = (
        _pending_proposal(account, monkeypatch)
    )
    lock_attempt = Event()
    original_lock = proposal_service._current_location

    def observed_lock(db, location_id):
        lock_attempt.set()
        return original_lock(db, location_id)

    monkeypatch.setattr(proposal_service, "_current_location", observed_lock)
    operator, operator_csrf = _operator_client(account[2])
    with SessionLocal() as lock_session:
        lock_session.begin()
        lock_session.scalar(
            select(Location)
            .where(Location.id == account[1])
            .with_for_update(key_share=True)
        )
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(
                _decision,
                operator,
                base,
                operator_csrf,
                proposal["proposal_id"],
                "approve",
            )
            assert lock_attempt.wait(timeout=5)
            monkeypatch.setattr(
                proposal_service,
                "utc_now",
                lambda: datetime(2026, 5, 1, 17, tzinfo=UTC),
            )
            lock_session.rollback()
            response = result.result(timeout=10)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PROPOSAL_EXPIRED"


def test_proposal_reads_and_writes_enforce_operator_location_and_csrf(
    account, monkeypatch
):
    client, _location, csrf, _source_id, base, plan, proposal, _batch_ids = (
        _pending_proposal(account, monkeypatch)
    )
    missing_csrf = client.post(
        f"{base}/proposals/{proposal['proposal_id']}/decision",
        headers={"Idempotency-Key": "proposal-no-csrf"},
        json={"action": "approve", "expected_version": 1},
    )
    assert missing_csrf.status_code == 403
    assert (
        client.get(
            f"/api/v1/locations/{uuid4()}/proposals/{proposal['proposal_id']}"
        ).status_code
        == 404
    )

    from api.main import app

    anonymous = TestClient(app, base_url="https://test")
    assert (
        anonymous.get(f"{base}/proposals/{proposal['proposal_id']}").status_code == 401
    )
    with SessionLocal.begin() as db:
        membership = db.scalar(
            select(Membership).where(
                Membership.user_id == account[0], Membership.location_id == account[1]
            )
        )
        assert membership is not None
        membership.role = "viewer"
    assert client.get(f"{base}/proposals/{proposal['proposal_id']}").status_code == 200
    assert (
        client.post(
            f"{base}/proposals",
            headers=_headers(csrf),
            json={"plan_id": plan["plan_id"]},
        ).status_code
        == 403
    )
    assert (
        _decision(client, base, csrf, proposal["proposal_id"], "approve").status_code
        == 403
    )


def test_concurrent_approve_and_reject_create_exactly_one_terminal_decision(
    account, monkeypatch
):
    _client, _location, _csrf, _source_id, base, _plan, proposal, _batch_ids = (
        _pending_proposal(account, monkeypatch)
    )
    barrier = Barrier(2)

    def submit(action: str):
        client, csrf = _operator_client(account[2])
        barrier.wait(timeout=10)
        response = _decision(client, base, csrf, proposal["proposal_id"], action)
        return response.status_code, response.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, ("approve", "reject")))
    assert sorted(status for status, _ in results) == [200, 409]
    terminal_status = next(body["status"] for status, body in results if status == 200)
    with SessionLocal() as db:
        row = db.scalar(
            select(ProcurementProposal).where(
                ProcurementProposal.id == proposal["proposal_id"]
            )
        )
        assert row is not None and row.status == terminal_status
        assert (
            db.scalar(
                select(func.count())
                .select_from(ProposalDecision)
                .where(ProposalDecision.proposal_id == proposal["proposal_id"])
            )
            == 1
        )


def test_concurrent_identical_approvals_replay_one_decision(account, monkeypatch):
    _client, _location, _csrf, _source_id, base, _plan, proposal, _batch_ids = (
        _pending_proposal(account, monkeypatch)
    )
    barrier = Barrier(2)

    def submit():
        client, csrf = _operator_client(account[2])
        barrier.wait(timeout=10)
        return _decision(
            client, base, csrf, proposal["proposal_id"], "approve", "shared-approval"
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _index: submit(), range(2)))
    assert [response.status_code for response in responses] == [200, 200]
    assert responses[0].json() == responses[1].json()
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ProposalDecision)
                .where(ProposalDecision.proposal_id == proposal["proposal_id"])
            )
            == 1
        )


def test_concurrent_operational_mutation_and_approval_are_serialized(
    account, monkeypatch
):
    _client, _location, _csrf, source_id, base, _plan, proposal, batch_ids = (
        _pending_proposal(account, monkeypatch)
    )
    barrier = Barrier(2)

    def approve():
        operator, operator_csrf = _operator_client(account[2])
        barrier.wait(timeout=10)
        return _decision(
            operator,
            base,
            operator_csrf,
            proposal["proposal_id"],
            "approve",
            "raced-approval",
        )

    def mutate_inventory():
        operator, operator_csrf = _operator_client(account[2])
        barrier.wait(timeout=10)
        return operator.post(
            f"{base}/inventory/movements",
            headers=_headers(operator_csrf, "raced-inventory-mutation"),
            json={
                "event_id": str(uuid4()),
                "batch_id": batch_ids[0],
                "kind": "adjustment_in",
                "quantity": "1",
                "unit": "kg",
                "occurred_at": "2026-05-01T00:00:00Z",
                "source_id": source_id,
            },
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        approval_future = pool.submit(approve)
        mutation_future = pool.submit(mutate_inventory)
        approval = approval_future.result(timeout=20)
        mutation = mutation_future.result(timeout=20)
    assert mutation.status_code == 201, mutation.text
    with SessionLocal() as db:
        location_row = db.get(Location, account[1])
        proposal_row = db.get(ProcurementProposal, proposal["proposal_id"])
        decisions = list(
            db.scalars(
                select(ProposalDecision).where(
                    ProposalDecision.proposal_id == proposal["proposal_id"]
                )
            )
        )
        assert location_row is not None and proposal_row is not None
        assert location_row.revision == proposal["location_revision"] + 1
        if approval.status_code == 200:
            assert proposal_row.status == "approved"
            assert len(decisions) == 1
            assert decisions[0].location_revision == proposal["location_revision"]
        else:
            assert approval.status_code == 409
            assert approval.json()["error"]["code"] == "STALE_PROPOSAL"
            assert proposal_row.status == "pending"
            assert decisions == []


def _movement_count(location_id: int) -> int:
    with SessionLocal() as db:
        return (
            db.scalar(
                select(func.count())
                .select_from(InventoryMovement)
                .where(InventoryMovement.location_id == location_id)
            )
            or 0
        )


def _inbound_count(location_id: int) -> int:
    with SessionLocal() as db:
        return (
            db.scalar(
                select(func.count())
                .select_from(Inbound)
                .where(Inbound.location_id == location_id)
            )
            or 0
        )
