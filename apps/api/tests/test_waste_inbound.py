from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from threading import Barrier
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_inventory import _batch, _setup
from test_master_data import PASSWORD, _headers

from api import auth
from api.database import SessionLocal
from api.models import (
    Inbound,
    InventoryBatch,
    InventoryMovement,
    Location,
    Membership,
    User,
    WasteRecord,
)


def test_waste_discard_is_atomic_idempotent_and_allows_expired_stock(account):
    client, location, csrf, source_id, item_id = _setup(account)
    batch = _batch(client, location, csrf, source_id, item_id, qty="5.000")
    assert batch.status_code == 201
    batch_id = UUID(batch.json()["batch_id"])
    # Model an existing batch whose expiry has passed; normal batch creation
    # correctly rejects creating a new already-expired batch.
    with SessionLocal.begin() as db:
        row = db.get(InventoryBatch, batch_id)
        assert row is not None
        row.expiry_on = date(2026, 12, 10)
    body = {
        "event_id": str(uuid4()),
        "batch_id": str(batch_id),
        "quantity": "2.000",
        "unit": "kg",
        "reason": "expired product discarded",
        "occurred_at": datetime.now(UTC).isoformat(),
        "source_id": source_id,
        "measurement_kind": "measured",
    }
    key = uuid4().hex
    path = f"/api/v1/locations/{location}/waste"
    missing = client.post(
        path,
        headers=_headers(csrf),
        json=dict(body, batch_id=str(uuid4())),
    )
    incompatible = client.post(
        path,
        headers=_headers(csrf),
        json=dict(body, unit="L"),
    )
    assert missing.status_code == 404
    assert incompatible.status_code == 422
    first = client.post(path, headers=_headers(csrf, key), json=body)
    replay = client.post(path, headers=_headers(csrf, key), json=body)
    assert first.status_code == replay.status_code == 201
    assert replay.headers["Idempotency-Replayed"] == "true"
    assert first.json() == replay.json()
    assert first.json()["physical_qty"] == "3.000"
    conflict = client.post(
        path, headers=_headers(csrf, key), json=dict(body, quantity="1.000")
    )
    assert conflict.status_code == 409
    excessive = client.post(
        path,
        headers=_headers(csrf),
        json=dict(body, event_id=str(uuid4()), quantity="4.000"),
    )
    assert excessive.status_code == 409
    with SessionLocal() as db:
        wastes = db.scalar(
            select(func.count())
            .select_from(WasteRecord)
            .where(WasteRecord.location_id == account[1])
        )
        discards = db.scalar(
            select(func.count())
            .select_from(InventoryMovement)
            .where(
                InventoryMovement.batch_id == UUID(batch.json()["batch_id"]),
                InventoryMovement.kind == "discard",
            )
        )
        ledger = list(
            db.scalars(
                select(InventoryMovement).where(
                    InventoryMovement.batch_id == UUID(batch.json()["batch_id"])
                )
            )
        )
        balance = sum(
            (
                m.quantity if m.kind in {"receipt", "adjustment_in"} else -m.quantity
                for m in ledger
            ),
            start=0,
        )
    assert (wastes, discards, balance) == (1, 1, 3)
    client.close()


def test_waste_rejects_a_batch_from_another_authorized_location(account):
    client, location, csrf, source_id, item_id = _setup(account)
    batch = _batch(client, location, csrf, source_id, item_id)
    assert batch.status_code == 201
    with SessionLocal.begin() as db:
        other = Location(name=f"other-{uuid4().hex}")
        db.add(other)
        db.flush()
        db.add(Membership(user_id=account[0], location_id=other.id, role="operator"))
        other_location = str(other.public_id)
        internal_location_id = other.id
    current_membership = client.get("/session").json()["memberships"]
    assert any(member["location_id"] == other_location for member in current_membership)
    response = client.post(
        f"/api/v1/locations/{other_location}/waste",
        headers=_headers(csrf),
        json={
            "event_id": str(uuid4()),
            "batch_id": batch.json()["batch_id"],
            "quantity": "1.000",
            "unit": "kg",
            "reason": "must be location scoped",
            "occurred_at": datetime.now(UTC).isoformat(),
            "source_id": source_id,
            "measurement_kind": "measured",
        },
    )
    assert response.status_code == 404
    with SessionLocal.begin() as db:
        db.query(Membership).filter(
            Membership.user_id == account[0],
            Membership.location_id == internal_location_id,
        ).delete()
        db.query(Location).filter(Location.id == internal_location_id).delete()
    client.close()


def test_concurrent_waste_requests_cannot_double_discard(account):
    client, location, csrf, source_id, item_id = _setup(account)
    batch = _batch(client, location, csrf, source_id, item_id, qty="5.000")
    barrier = Barrier(2)

    def dispose(_):
        worker, worker_location, worker_csrf = _client(account[2])
        body = {
            "event_id": str(uuid4()),
            "batch_id": batch.json()["batch_id"],
            "quantity": "4.000",
            "unit": "kg",
            "reason": "discard",
            "occurred_at": datetime.now(UTC).isoformat(),
            "source_id": source_id,
            "measurement_kind": "measured",
        }
        barrier.wait()
        response = worker.post(
            f"/api/v1/locations/{worker_location}/waste",
            headers=_headers(worker_csrf),
            json=body,
        )
        worker.close()
        return response.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(dispose, range(2)))
    assert sorted(statuses) == [201, 409]
    with SessionLocal() as db:
        wastes = db.scalar(
            select(func.count())
            .select_from(WasteRecord)
            .where(WasteRecord.location_id == account[1])
        )
        ledger = list(
            db.scalars(
                select(InventoryMovement).where(
                    InventoryMovement.batch_id == UUID(batch.json()["batch_id"])
                )
            )
        )
        balance = sum(
            (
                m.quantity if m.kind in {"receipt", "adjustment_in"} else -m.quantity
                for m in ledger
            ),
            start=0,
        )
    assert wastes == 1 and balance == 1
    client.close()


def test_inbound_confirmed_receipt_and_replay(account):
    client, location, csrf, source_id, item_id = _setup(account)
    supplier = client.post(
        f"/api/v1/locations/{location}/suppliers",
        headers=_headers(csrf),
        json={"code": "S-1", "name": "Supplier"},
    )
    assert supplier.status_code == 201
    body = {
        "item_id": item_id,
        "supplier_id": supplier.json()["supplier_id"],
        "arrival_on": date.today().isoformat(),
        "quantity": "10.000",
        "unit": "kg",
        "expiry_on": "2027-01-10",
        "status": "confirmed",
        "source_id": source_id,
    }
    created = client.post(
        f"/api/v1/locations/{location}/inbound", headers=_headers(csrf), json=body
    )
    assert created.status_code == 201, created.text
    inbound_id = created.json()["inbound_id"]
    assert created.json()["status"] == "confirmed"
    before = client.get(
        f"/api/v1/locations/{location}/inventory/batches", params={"item_id": item_id}
    ).json()["items"]
    assert before == []
    receive = {"event_id": str(uuid4()), "expected_version": 1}
    path = f"/api/v1/locations/{location}/inbound/{inbound_id}/receive"
    key = uuid4().hex
    first = client.post(path, headers=_headers(csrf, key), json=receive)
    replay = client.post(path, headers=_headers(csrf, key), json=receive)
    assert first.status_code == replay.status_code == 200
    assert replay.headers["Idempotency-Replayed"] == "true"
    assert first.json() == replay.json()
    assert first.json()["inbound"]["status"] == "received"
    assert first.json()["batch"]["physical_qty"] == "10.000"
    with SessionLocal() as db:
        inbound = db.get(Inbound, UUID(inbound_id))
        rows = list(
            db.scalars(
                select(InventoryMovement).where(
                    InventoryMovement.batch_id
                    == UUID(first.json()["batch"]["batch_id"])
                )
            )
        )
        assert (
            inbound is not None
            and inbound.version == 2
            and inbound.received_batch_id == UUID(first.json()["batch"]["batch_id"])
        )
        assert len(rows) == 1 and rows[0].kind == "receipt" and rows[0].quantity == 10
    client.close()


def test_concurrent_inbound_receipts_create_one_batch_and_movement(account):
    client, location, csrf, source_id, item_id = _setup(account)
    created = client.post(
        f"/api/v1/locations/{location}/inbound",
        headers=_headers(csrf),
        json={
            "item_id": item_id,
            "arrival_on": date.today().isoformat(),
            "quantity": "10.000",
            "unit": "kg",
            "expiry_on": "2027-01-10",
            "status": "confirmed",
            "source_id": source_id,
        },
    )
    assert created.status_code == 201, created.text
    inbound_id = created.json()["inbound_id"]
    barrier = Barrier(2)

    def receive(_):
        worker, worker_location, worker_csrf = _client(account[2])
        barrier.wait()
        response = worker.post(
            f"/api/v1/locations/{worker_location}/inbound/{inbound_id}/receive",
            headers=_headers(worker_csrf),
            json={"event_id": str(uuid4()), "expected_version": 1},
        )
        worker.close()
        return response.status_code, response.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(receive, range(2)))
    assert sorted(status for status, _ in outcomes) == [200, 409]
    successful = next(body for status, body in outcomes if status == 200)
    batch_id = UUID(successful["batch"]["batch_id"])
    with SessionLocal() as db:
        inbound = db.get(Inbound, UUID(inbound_id))
        batches = list(
            db.scalars(
                select(InventoryMovement.batch_id)
                .where(InventoryMovement.location_id == account[1])
                .distinct()
            )
        )
        movements = list(
            db.scalars(
                select(InventoryMovement).where(InventoryMovement.batch_id == batch_id)
            )
        )
        balance = sum(
            (
                movement.quantity
                if movement.kind in {"receipt", "adjustment_in"}
                else -movement.quantity
                for movement in movements
            ),
            start=0,
        )
        assert inbound is not None and inbound.status == "received"
        assert inbound.received_batch_id == batch_id and inbound.version == 2
        assert batches.count(batch_id) == 1
        assert len(movements) == 1 and movements[0].kind == "receipt"
        assert balance == 10
    client.close()


def test_pending_inbound_cannot_be_received_and_viewers_cannot_write(account):
    client, location, csrf, source_id, item_id = _setup(account)
    body = {
        "item_id": item_id,
        "arrival_on": date.today().isoformat(),
        "quantity": "2.000",
        "unit": "kg",
        "expiry_on": "2027-01-10",
        "status": "pending",
        "source_id": source_id,
    }
    pending = client.post(
        f"/api/v1/locations/{location}/inbound", headers=_headers(csrf), json=body
    )
    assert pending.status_code == 201
    receive = client.post(
        f"/api/v1/locations/{location}/inbound/{pending.json()['inbound_id']}/receive",
        headers=_headers(csrf),
        json={"event_id": str(uuid4()), "expected_version": 1},
    )
    assert receive.status_code == 409
    _, _, _, _ = account[:4]
    with SessionLocal.begin() as db:
        viewer = User(
            email=f"waste-viewer-{uuid4().hex}@example.test",
            password_hash=auth.password_hash.hash(PASSWORD),
        )
        db.add(viewer)
        db.flush()
        db.add(Membership(user_id=viewer.id, location_id=account[1], role="viewer"))
        email = viewer.email
    viewer_client, viewer_location, viewer_csrf = _client(email)
    denied = viewer_client.post(
        f"/api/v1/locations/{viewer_location}/inbound",
        headers=_headers(viewer_csrf),
        json=body,
    )
    assert denied.status_code == 403
    no_csrf = client.post(
        f"/api/v1/locations/{location}/waste",
        headers={"Idempotency-Key": uuid4().hex},
        json={},
    )
    assert no_csrf.status_code == 403
    viewer_client.close()
    with SessionLocal.begin() as db:
        db.query(User).filter(User.email == email).delete()
    client.close()


def _client(email):
    from api.main import app

    client = TestClient(app, base_url="https://test")
    assert (
        client.post("/session", json={"email": email, "password": PASSWORD}).status_code
        == 201
    )
    current = client.get("/session")
    return (
        client,
        current.json()["memberships"][0]["location_id"],
        current.json()["csrf_token"],
    )
