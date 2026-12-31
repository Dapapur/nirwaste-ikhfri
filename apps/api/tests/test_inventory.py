import csv
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Barrier
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_master_data import PASSWORD, _headers, _source

from api import auth
from api.database import SessionLocal
from api.models import DataSource, InventoryMovement, Location, Membership, User

ROOT = Path(__file__).resolve().parents[3]
BUNDLE = ROOT / "data/processed/synthetic/seed-42-v1"
RUN = "synthetic-scenario-v1.0.0-seed-42"


def _client(email: str):
    from api.main import app

    client = TestClient(app, base_url="https://test")
    login = client.post("/session", json={"email": email, "password": PASSWORD})
    assert login.status_code == 201
    current = client.get("/session")
    return (
        client,
        current.json()["memberships"][0]["location_id"],
        current.json()["csrf_token"],
    )


def _setup(account):
    client, location, csrf = _client(account[2])
    source = _source(client, location, csrf)
    item_response = client.post(
        f"/api/v1/locations/{location}/items",
        headers=_headers(csrf),
        json={
            "name": "Rice",
            "unit": "kg",
            "source_id": source["source_id"],
            "external_id": "RICE",
        },
    )
    assert item_response.status_code == 201
    return client, location, csrf, source["source_id"], item_response.json()["item_id"]


def _batch(
    client,
    location,
    csrf,
    source_id,
    item_id,
    qty="10.000",
    expiry="2027-01-01",
    external_id=None,
    received_on="2026-12-01",
):
    body = {
        "item_id": item_id,
        "received_on": received_on,
        "expiry_on": expiry,
        "eligibility": "eligible",
        "received_qty": qty,
        "unit": "kg",
        "source_id": source_id,
    }
    if external_id is not None:
        body["external_id"] = external_id
        body["opening_balance"] = True
    response = client.post(
        f"/api/v1/locations/{location}/inventory/batches",
        headers=_headers(csrf),
        json=body,
    )
    return response


def test_batch_ledger_receipt_adjustment_and_replay(account):
    client, location, csrf, source_id, item_id = _setup(account)
    created = _batch(client, location, csrf, source_id, item_id)
    assert created.status_code == 201, created.text
    batch_id = created.json()["batch_id"]
    assert created.json()["physical_qty"] == "10.000"
    assert created.json()["usable_qty"] == "10.000"
    earlier = _batch(
        client, location, csrf, source_id, item_id, qty="1.000", expiry="2026-12-20"
    )
    assert earlier.status_code == 201
    ordered = client.get(
        f"/api/v1/locations/{location}/inventory/batches", params={"item_id": item_id}
    ).json()["items"]
    assert ordered[0]["batch_id"] == earlier.json()["batch_id"]
    payload = {
        "event_id": str(uuid4()),
        "batch_id": batch_id,
        "kind": "consumption",
        "quantity": "2.125",
        "unit": "kg",
        "occurred_at": datetime.now(UTC).isoformat(),
        "source_id": source_id,
    }
    key = uuid4().hex
    first = client.post(
        f"/api/v1/locations/{location}/inventory/movements",
        headers=_headers(csrf, key),
        json=payload,
    )
    replay = client.post(
        f"/api/v1/locations/{location}/inventory/movements",
        headers=_headers(csrf, key),
        json=payload,
    )
    assert first.status_code == replay.status_code == 201
    assert replay.headers["Idempotency-Replayed"] == "true"
    assert first.json() == replay.json()
    mismatch = dict(payload, quantity="3.000")
    assert (
        client.post(
            f"/api/v1/locations/{location}/inventory/movements",
            headers=_headers(csrf, key),
            json=mismatch,
        ).status_code
        == 409
    )
    assert first.json()["physical_qty"] == "7.875"
    adjustment = dict(
        payload, event_id=str(uuid4()), kind="adjustment_in", quantity="0.125"
    )
    adjusted = client.post(
        f"/api/v1/locations/{location}/inventory/movements",
        headers=_headers(csrf),
        json=adjustment,
    )
    assert adjusted.status_code == 201
    assert adjusted.json()["physical_qty"] == "8.000"
    adjustment_out = dict(
        payload, event_id=str(uuid4()), kind="adjustment_out", quantity="0.125"
    )
    adjusted_out = client.post(
        f"/api/v1/locations/{location}/inventory/movements",
        headers=_headers(csrf),
        json=adjustment_out,
    )
    assert adjusted_out.status_code == 201
    assert adjusted_out.json()["physical_qty"] == "7.875"
    rows = client.get(
        f"/api/v1/locations/{location}/inventory/batches", params={"item_id": item_id}
    ).json()["items"]
    assert (
        next(row for row in rows if row["batch_id"] == batch_id)["physical_qty"]
        == "7.875"
    )
    with SessionLocal() as db:
        ledger = list(
            db.scalars(
                select(InventoryMovement).where(
                    InventoryMovement.batch_id == UUID(batch_id)
                )
            )
        )
        independently_calculated = sum(
            (
                m.quantity if m.kind in {"receipt", "adjustment_in"} else -m.quantity
                for m in ledger
            ),
            start=0,
        )
        assert independently_calculated == 7.875
        assert (
            db.scalar(
                select(func.count())
                .select_from(InventoryMovement)
                .where(InventoryMovement.batch_id == UUID(batch_id))
            )
            == 4
        )


def test_concurrent_seven_kg_consumptions_serialize(account):
    client, location, csrf, source_id, item_id = _setup(account)
    batch_id = _batch(client, location, csrf, source_id, item_id).json()["batch_id"]
    barrier = Barrier(2)

    def consume(_):
        worker, worker_location, worker_csrf = _client(account[2])
        payload = {
            "event_id": str(uuid4()),
            "batch_id": batch_id,
            "kind": "consumption",
            "quantity": "7.000",
            "unit": "kg",
            "occurred_at": datetime.now(UTC).isoformat(),
            "source_id": source_id,
        }
        barrier.wait()
        response = worker.post(
            f"/api/v1/locations/{worker_location}/inventory/movements",
            headers=_headers(worker_csrf),
            json=payload,
        )
        worker.close()
        return response.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(consume, range(2)))
    assert sorted(statuses) == [201, 409]
    with SessionLocal() as db:
        rows = list(
            db.scalars(
                select(InventoryMovement).where(
                    InventoryMovement.batch_id == UUID(batch_id)
                )
            )
        )
        balance = sum(
            (
                m.quantity if m.kind in {"receipt", "adjustment_in"} else -m.quantity
                for m in rows
            ),
            start=0,
        )
        assert balance == 3
        assert sum(m.kind == "consumption" for m in rows) == 1
    client.close()


def test_seed42_opening_batches_map_and_preserve_checksums(account):
    client, location, csrf = _client(account[2])
    manifest = json.loads((BUNDLE / "manifest.json").read_text())
    for name, meta in manifest["files"].items():
        raw = (BUNDLE / name).read_bytes()
        assert len(raw) == meta["size_bytes"]
        assert hashlib.sha256(raw).hexdigest() == meta["sha256"]
    aggregate = hashlib.sha256()
    for name in sorted(manifest["files"]):
        aggregate.update(name.encode() + b"\0" + (BUNDLE / name).read_bytes())
    assert aggregate.hexdigest() == manifest["dataset_sha256"]
    aggregate = hashlib.sha256()
    for name in sorted(manifest["files"]):
        aggregate.update(name.encode() + b"\0" + (BUNDLE / name).read_bytes())
    assert aggregate.hexdigest() == manifest["dataset_sha256"]
    source = _source(client, location, csrf, RUN)
    ingredients = list(csv.DictReader((BUNDLE / "ingredients.csv").open()))
    ids = {}
    for ingredient in ingredients:
        item = client.post(
            f"/api/v1/locations/{location}/items",
            headers=_headers(csrf),
            json={
                "name": ingredient["name"],
                "unit": ingredient["unit"],
                "source_id": source["source_id"],
                "external_id": ingredient["item_id"],
            },
        )
        assert item.status_code == 201
        ids[ingredient["item_id"]] = item.json()["item_id"]
    snapshots = list(csv.DictReader((BUNDLE / "initial_batches.csv").open()))
    assert len(snapshots) == manifest["initial_batch_rows"] == 10
    for row in snapshots:
        assert row["source_id"] == RUN and row["location_id"] == "SIM-LOCATION-001"
        result = _batch(
            client,
            location,
            csrf,
            source["source_id"],
            ids[row["item_id"]],
            qty=row["opening_qty"],
            expiry=row["expiry_on"],
            external_id=row["batch_id"],
            received_on=row["received_on"],
        )
        assert result.status_code == 201, result.text
        assert result.json()["physical_qty"] == row["opening_qty"]
        assert result.json()["received_on"] == row["received_on"]
        assert result.json()["expiry_on"] == row["expiry_on"]
        assert result.json()["unit"] == row["unit"]
    assert len({row["batch_id"] for row in snapshots}) == 10
    replayed_snapshot = snapshots[0]
    replay = _batch(
        client,
        location,
        csrf,
        source["source_id"],
        ids[replayed_snapshot["item_id"]],
        qty=replayed_snapshot["opening_qty"],
        expiry=replayed_snapshot["expiry_on"],
        external_id=replayed_snapshot["batch_id"],
        received_on=replayed_snapshot["received_on"],
    )
    assert replay.status_code == 201 and replay.json()["duplicate"] is True
    with SessionLocal() as db:
        opening_movements = list(
            db.scalars(
                select(InventoryMovement).where(
                    InventoryMovement.location_id == account[1],
                    InventoryMovement.kind == "adjustment_in",
                )
            )
        )
        assert len(opening_movements) == 10
    client.close()


def test_invalid_stock_and_authorization(account):
    client, location, csrf, source_id, item_id = _setup(account)
    batch = _batch(
        client, location, csrf, source_id, item_id, qty="1.000", expiry="2026-12-10"
    )
    assert batch.status_code == 201
    assert batch.json()["physical_qty"] == "1.000"
    assert batch.json()["usable_qty"] == "0.000"
    bad = _batch(client, location, csrf, source_id, item_id, qty="0")
    assert bad.status_code == 422
    assert (
        _batch(client, location, csrf, source_id, item_id, qty="-1").status_code == 422
    )
    assert (
        _batch(client, location, csrf, source_id, item_id, qty="1.0001").status_code
        == 422
    )
    payload = {
        "event_id": str(uuid4()),
        "batch_id": batch.json()["batch_id"],
        "kind": "consumption",
        "quantity": "2",
        "unit": "kg",
        "occurred_at": datetime.now(UTC).isoformat(),
        "source_id": source_id,
    }
    insufficient = client.post(
        f"/api/v1/locations/{location}/inventory/movements",
        headers=_headers(csrf),
        json=payload,
    )
    assert insufficient.status_code == 409
    with SessionLocal() as db:
        before = db.scalar(
            select(func.count())
            .select_from(InventoryMovement)
            .where(InventoryMovement.batch_id == UUID(batch.json()["batch_id"]))
        )
    incompatible = dict(payload, event_id=str(uuid4()), quantity="0.500", unit="L")
    assert (
        client.post(
            f"/api/v1/locations/{location}/inventory/movements",
            headers=_headers(csrf),
            json=incompatible,
        ).status_code
        == 422
    )
    with SessionLocal() as db:
        after = db.scalar(
            select(func.count())
            .select_from(InventoryMovement)
            .where(InventoryMovement.batch_id == UUID(batch.json()["batch_id"]))
        )
    assert before == after == 1
    no_csrf = client.post(
        f"/api/v1/locations/{location}/inventory/movements",
        headers={"Idempotency-Key": uuid4().hex},
        json=payload,
    )
    assert no_csrf.status_code == 403
    assert (
        client.post(
            f"/api/v1/locations/{location}/inventory/batches",
            headers={"Idempotency-Key": uuid4().hex},
            json={},
        ).status_code
        == 403
    )
    with SessionLocal.begin() as db:
        viewer = User(
            email=f"inventory-viewer-{uuid4().hex}@example.test",
            password_hash=auth.password_hash.hash(PASSWORD),
        )
        db.add(viewer)
        db.flush()
        db.add(Membership(user_id=viewer.id, location_id=account[1], role="viewer"))
        viewer_email = viewer.email
        foreign_location = Location(name=f"inventory-foreign-{uuid4().hex}")
        db.add(foreign_location)
        db.flush()
        foreign_source = DataSource(
            location_id=foreign_location.id,
            kind="synthetic",
            origin="test",
            version="1",
            license_status="not_applicable",
            generator_run_id=f"foreign-{uuid4().hex}",
        )
        db.add(foreign_source)
        db.flush()
        foreign_source_id = foreign_source.id
        foreign_location_id = foreign_location.id
    viewer_client, viewer_location, viewer_csrf = _client(viewer_email)
    viewer_write = viewer_client.post(
        f"/api/v1/locations/{viewer_location}/inventory/movements",
        headers=_headers(viewer_csrf),
        json=payload,
    )
    assert viewer_write.status_code == 403
    cross_location_source = client.post(
        f"/api/v1/locations/{location}/inventory/batches",
        headers=_headers(csrf),
        json={
            "item_id": item_id,
            "received_on": "2026-12-01",
            "expiry_on": "2027-01-01",
            "eligibility": "eligible",
            "received_qty": "1",
            "unit": "kg",
            "source_id": str(foreign_source_id),
        },
    )
    assert cross_location_source.status_code == 404
    viewer_client.close()
    with SessionLocal.begin() as db:
        db.query(User).filter(User.email == viewer_email).delete()
        db.query(Location).filter(Location.id == foreign_location_id).delete()
    client.close()
