import csv
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from decimal import Decimal
from threading import Event
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_demand_import import BUNDLE, _scenario, _upload
from test_inventory import _batch
from test_inventory import _setup as _inventory_setup
from test_master_data import PASSWORD, _headers, _supplier, _term_payload

from api import auth
from api.database import SessionLocal
from api.models import (
    DemandImport,
    DemandObservation,
    ForecastPointRecord,
    ForecastRun,
    InventoryBatch,
    InventoryMovement,
    Location,
    Membership,
    SnapshotBatch,
    SnapshotDemand,
    SnapshotInbound,
    SnapshotSupplierTerm,
    User,
)

AS_OF = date(2026, 5, 1)


def _client(email: str) -> tuple[TestClient, str, str]:
    from api.main import app

    client = TestClient(app, base_url="https://test")
    login = client.post("/session", json={"email": email, "password": PASSWORD})
    assert login.status_code == 201
    current = client.get("/session")
    memberships = current.json()["memberships"]
    selected = next(
        (membership for membership in memberships if membership["role"] == "operator"),
        memberships[0] if memberships else None,
    )
    assert selected is not None
    return (
        client,
        selected["location_id"],
        current.json()["csrf_token"],
    )


def _seed_scenario(account):
    client, location, csrf, source_id, history, items = _scenario(account)
    uploaded = _upload(
        client, location, csrf, source_id, history, "nw012-seed42-history"
    )
    assert uploaded.status_code == 201, uploaded.text
    with (BUNDLE / "initial_batches.csv").open(encoding="utf-8", newline="") as file:
        batches = list(csv.DictReader(file))
    batch_ids = []
    for row in batches:
        created = _batch(
            client,
            location,
            csrf,
            source_id,
            items[row["item_id"]],
            qty=row["opening_qty"],
            expiry=row["expiry_on"],
            external_id=row["batch_id"],
            received_on=row["received_on"],
        )
        assert created.status_code == 201, created.text
        batch_ids.append(created.json()["batch_id"])
    manifest = json.loads((BUNDLE / "manifest.json").read_text(encoding="utf-8"))
    for name, entry in manifest["files"].items():
        raw = (BUNDLE / name).read_bytes()
        assert len(raw) == entry["size_bytes"]
        assert hashlib.sha256(raw).hexdigest() == entry["sha256"]
    return client, location, csrf, source_id, items, batches, batch_ids


def test_seed42_snapshot_forecast_persistence_and_immutability(account):
    client, location, csrf, source_id, items, batch_inputs, batch_ids = _seed_scenario(
        account
    )
    snapshot_key = "nw012-seed42-snapshot"
    snapshot_response = client.post(
        f"/api/v1/locations/{location}/snapshots",
        headers=_headers(csrf, snapshot_key),
        json={"as_of": AS_OF.isoformat()},
    )
    assert snapshot_response.status_code == 201, snapshot_response.text
    snapshot = snapshot_response.json()
    assert snapshot["as_of"] == snapshot["demand_cutoff"] == "2026-05-01"
    assert snapshot["item_count"] == 5
    assert snapshot["batch_count"] == 10
    assert snapshot["demand_observation_count"] == 600
    assert snapshot["confirmed_inbound_count"] == 0
    assert snapshot["revision"] == 17
    replay = client.post(
        f"/api/v1/locations/{location}/snapshots",
        headers=_headers(csrf, snapshot_key),
        json={"as_of": AS_OF.isoformat()},
    )
    assert replay.status_code == 201
    assert replay.json() == snapshot
    snapshot_id = UUID(snapshot["snapshot_id"])
    with SessionLocal() as db:
        captured = list(
            db.scalars(
                select(SnapshotDemand).where(SnapshotDemand.snapshot_id == snapshot_id)
            )
        )
        assert len(captured) == 600
        assert min(row.period for row in captured) == date(2026, 1, 1)
        assert max(row.period for row in captured) == date(2026, 4, 30)
        assert {row.target_kind for row in captured} == {"simulated_demand"}
        assert {row.granularity for row in captured} == {"day"}
        assert {row.source_id for row in captured} == {UUID(source_id)}
        batch_rows = list(
            db.scalars(
                select(SnapshotBatch).where(SnapshotBatch.snapshot_id == snapshot_id)
            )
        )
        assert len(batch_rows) == 10
        for captured_batch in batch_rows:
            ledger = list(
                db.scalars(
                    select(InventoryMovement).where(
                        InventoryMovement.location_id == account[1],
                        InventoryMovement.batch_id == captured_batch.batch_id,
                    )
                )
            )
            expected = sum(
                (
                    row.quantity
                    if row.kind in {"receipt", "adjustment_in"}
                    else -row.quantity
                    for row in ledger
                ),
                start=Decimal(0),
            )
            assert captured_batch.physical_qty == expected
            assert captured_batch.usable_qty == (
                expected
                if captured_batch.eligibility == "eligible"
                and captured_batch.expiry_on is not None
                and captured_batch.expiry_on > AS_OF
                else Decimal(0)
            )
    forecast_response = client.post(
        f"/api/v1/locations/{location}/forecasts",
        headers=_headers(csrf, "nw012-seed42-forecast"),
        json={"snapshot_id": snapshot["snapshot_id"], "item_ids": list(items.values())},
    )
    assert forecast_response.status_code == 201, forecast_response.text
    forecast_body = forecast_response.json()
    assert forecast_body["horizon_days"] == 7
    assert forecast_body["status"] == "available"
    assert forecast_body["provisional"] is True
    assert forecast_body["model"] == "last_observation_naive"
    assert forecast_body["model_version"] == "baseline-v1"
    assert forecast_body["cutoff"] == "2026-05-01"
    assert len(forecast_body["items"]) == 5
    assert len(forecast_body["source_ids"]) == 1
    assert forecast_body["input_provenance"] == [
        {
            "source_id": source_id,
            "kind": "synthetic",
            "origin": "nirwaste-synthetic-generator",
            "version": "1.0.0",
            "license_status": "not_applicable",
            "content_hash": None,
            "generator_run_id": "synthetic-scenario-v1.0.0-seed-42",
            "transformation_version": None,
        }
    ]
    expected_last = {}
    with (BUNDLE / "historical_demand.csv").open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            expected_last[row["item_id"]] = row["quantity"]
    ids_to_external = {value: key for key, value in items.items()}
    for series in forecast_body["items"]:
        external_id = ids_to_external[series["item_id"]]
        assert len(series["points"]) == 7
        assert [point["period"] for point in series["points"]] == [
            date(2026, 5, day).isoformat() for day in range(1, 8)
        ]
        assert {point["quantity"] for point in series["points"]} == {
            format(Decimal(expected_last[external_id]), "f")
        }
        assert {point["target_kind"] for point in series["points"]} == {
            "simulated_demand"
        }
        assert {point["unit"] for point in series["points"]} == {"kg"}
    assert (
        client.get(
            f"/api/v1/locations/{location}/forecasts/{forecast_body['forecast_id']}"
        ).json()
        == forecast_body
    )
    forecast_replay = client.post(
        f"/api/v1/locations/{location}/forecasts",
        headers=_headers(csrf, "nw012-seed42-forecast"),
        json={"snapshot_id": snapshot["snapshot_id"], "item_ids": list(items.values())},
    )
    assert forecast_replay.status_code == 201
    assert forecast_replay.headers["Idempotency-Replayed"] == "true"
    assert forecast_replay.json() == forecast_body
    forecast_conflict = client.post(
        f"/api/v1/locations/{location}/forecasts",
        headers=_headers(csrf, "nw012-seed42-forecast"),
        json={
            "snapshot_id": snapshot["snapshot_id"],
            "item_ids": list(items.values()),
            "horizon_days": 1,
        },
    )
    assert forecast_conflict.status_code == 409
    with SessionLocal() as db:
        runs_before = db.scalar(
            select(func.count())
            .select_from(ForecastRun)
            .where(ForecastRun.location_id == account[1])
        )
        points_before = db.scalar(
            select(func.count())
            .select_from(ForecastPointRecord)
            .where(ForecastPointRecord.location_id == account[1])
        )
    invalid_atomic = client.post(
        f"/api/v1/locations/{location}/forecasts",
        headers=_headers(csrf, "invalid-atomic-forecast"),
        json={
            "snapshot_id": snapshot["snapshot_id"],
            "item_ids": [items["SYN-RICE"], str(uuid4())],
        },
    )
    assert invalid_atomic.status_code == 422
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ForecastRun)
                .where(ForecastRun.location_id == account[1])
            )
            == runs_before
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(ForecastPointRecord)
                .where(ForecastPointRecord.location_id == account[1])
            )
            == points_before
        )
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ForecastPointRecord)
                .where(
                    ForecastPointRecord.forecast_id
                    == UUID(forecast_body["forecast_id"])
                )
            )
            == 35
        )

    batch_id = UUID(batch_ids[0])
    movement = client.post(
        f"/api/v1/locations/{location}/inventory/movements",
        headers=_headers(csrf),
        json={
            "event_id": str(uuid4()),
            "batch_id": str(batch_id),
            "kind": "consumption",
            "quantity": "1.000",
            "unit": "kg",
            "occurred_at": datetime.now(UTC).isoformat(),
            "source_id": source_id,
        },
    )
    assert movement.status_code == 201, movement.text
    with SessionLocal() as db:
        original = db.get(SnapshotBatch, (snapshot_id, account[1], batch_id))
        assert original is not None
        assert original.physical_qty == Decimal(batch_inputs[0]["opening_qty"])
        current = sum(
            (
                row.quantity
                if row.kind in {"receipt", "adjustment_in"}
                else -row.quantity
                for row in db.scalars(
                    select(InventoryMovement).where(
                        InventoryMovement.batch_id == batch_id
                    )
                )
            ),
            start=Decimal(0),
        )
        assert current == original.physical_qty - Decimal("1.000")
    assert (
        client.get(
            f"/api/v1/locations/{location}/forecasts/{forecast_body['forecast_id']}"
        ).json()
        == forecast_body
    )


def test_forecast_horizon_boundaries_and_unsupported_no_write(account):
    client, location, csrf, _source_id, items, _batches, _batch_ids = _seed_scenario(
        account
    )
    snapshot = client.post(
        f"/api/v1/locations/{location}/snapshots",
        headers=_headers(csrf),
        json={"as_of": AS_OF.isoformat()},
    ).json()
    for horizon, count in ((1, 5), (30, 150)):
        response = client.post(
            f"/api/v1/locations/{location}/forecasts",
            headers=_headers(csrf),
            json={
                "snapshot_id": snapshot["snapshot_id"],
                "item_ids": list(items.values()),
                "horizon_days": horizon,
            },
        )
        assert response.status_code == 201, response.text
        with SessionLocal() as db:
            assert (
                db.scalar(
                    select(func.count())
                    .select_from(ForecastPointRecord)
                    .where(
                        ForecastPointRecord.forecast_id
                        == UUID(response.json()["forecast_id"])
                    )
                )
                == count
            )
    with SessionLocal() as db:
        before = db.scalar(
            select(func.count())
            .select_from(ForecastRun)
            .where(ForecastRun.location_id == account[1])
        )
        before_points = db.scalar(
            select(func.count())
            .select_from(ForecastPointRecord)
            .where(ForecastPointRecord.location_id == account[1])
        )
    for horizon in (0, 31):
        response = client.post(
            f"/api/v1/locations/{location}/forecasts",
            headers=_headers(csrf),
            json={
                "snapshot_id": snapshot["snapshot_id"],
                "item_ids": list(items.values()),
                "horizon_days": horizon,
            },
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "HORIZON_UNSUPPORTED"
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ForecastRun)
                .where(ForecastRun.location_id == account[1])
            )
            == before
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(ForecastPointRecord)
                .where(ForecastPointRecord.location_id == account[1])
            )
            == before_points
        )


def test_snapshot_copies_confirmed_inbound_and_active_supplier_terms(account):
    client, location, csrf, source_id, item_id = _inventory_setup(account)
    supplier = _supplier(client, location, csrf, source_id, "SYN-SUPPLIER-001")
    term = client.post(
        f"/api/v1/locations/{location}/supplier-terms",
        headers=_headers(csrf),
        json=_term_payload(item_id, supplier["supplier_id"], source_id),
    )
    assert term.status_code == 201, term.text
    common = {
        "item_id": item_id,
        "supplier_id": supplier["supplier_id"],
        "arrival_on": "2026-12-13",
        "quantity": "10.000",
        "unit": "kg",
        "expiry_on": "2027-01-10",
        "source_id": source_id,
    }
    confirmed = client.post(
        f"/api/v1/locations/{location}/inbound",
        headers=_headers(csrf),
        json={**common, "status": "confirmed"},
    )
    pending = client.post(
        f"/api/v1/locations/{location}/inbound",
        headers=_headers(csrf),
        json={**common, "status": "pending", "quantity": "3.000"},
    )
    assert confirmed.status_code == pending.status_code == 201
    snapshot_response = client.post(
        f"/api/v1/locations/{location}/snapshots",
        headers=_headers(csrf),
        json={"as_of": "2026-12-12"},
    )
    assert snapshot_response.status_code == 201, snapshot_response.text
    snapshot_id = UUID(snapshot_response.json()["snapshot_id"])
    assert snapshot_response.json()["confirmed_inbound_count"] == 1
    with SessionLocal() as db:
        inbound = db.get(
            SnapshotInbound,
            (snapshot_id, account[1], UUID(confirmed.json()["inbound_id"])),
        )
        assert inbound is not None
        assert inbound.quantity == Decimal("10.000")
        assert inbound.arrival_on == date(2026, 12, 13)
        assert inbound.expiry_on == date(2027, 1, 10)
        assert inbound.supplier_id == UUID(supplier["supplier_id"])
        captured_terms = list(
            db.scalars(
                select(SnapshotSupplierTerm).where(
                    SnapshotSupplierTerm.snapshot_id == snapshot_id
                )
            )
        )
        assert len(captured_terms) == 1
        assert captured_terms[0].term_id == UUID(term.json()["term_id"])
        assert captured_terms[0].item_id == UUID(item_id)
        assert captured_terms[0].supplier_id == UUID(supplier["supplier_id"])
    client.close()


def test_snapshot_forecast_authorization_csrf_missing_history_and_replay(account):
    client, location, csrf, source_id, items, _batches, _batch_ids = _seed_scenario(
        account
    )
    snapshot_url = f"/api/v1/locations/{location}/snapshots"
    assert (
        client.post(snapshot_url, json={"as_of": AS_OF.isoformat()}).status_code == 403
    )
    missing_item = client.post(
        f"/api/v1/locations/{location}/items",
        headers=_headers(csrf),
        json={
            "name": "No history",
            "unit": "kg",
            "source_id": source_id,
            "external_id": "NO-HISTORY",
        },
    ).json()
    zero_item = client.post(
        f"/api/v1/locations/{location}/items",
        headers=_headers(csrf),
        json={
            "name": "Zero demand",
            "unit": "kg",
            "source_id": source_id,
            "external_id": "ZERO-DEMAND",
        },
    ).json()
    with SessionLocal.begin() as db:
        import_id = uuid4()
        db.add(
            DemandImport(
                id=import_id,
                location_id=account[1],
                source_id=UUID(source_id),
                actor_id=account[0],
                content_hash=hashlib.sha256(b"nw012-zero-history").hexdigest(),
                row_count=7,
            )
        )
        db.flush()
        db.add_all(
            DemandObservation(
                location_id=account[1],
                item_id=UUID(zero_item["item_id"]),
                period=date(2026, 4, day),
                granularity="day",
                quantity=Decimal(0),
                unit="kg",
                target_kind="simulated_demand",
                availability_flag=None,
                source_id=UUID(source_id),
                source_record_id=f"nw012-zero-{day}",
                import_id=import_id,
            )
            for day in range(24, 31)
        )
    snapshot = client.post(
        snapshot_url,
        headers=_headers(csrf, "snapshot-replay"),
        json={"as_of": AS_OF.isoformat()},
    ).json()
    forecast_url = f"/api/v1/locations/{location}/forecasts"
    payload = {
        "snapshot_id": snapshot["snapshot_id"],
        "item_ids": [missing_item["item_id"]],
    }
    first = client.post(
        forecast_url, headers=_headers(csrf, "no-history"), json=payload
    )
    assert first.status_code == 201
    assert first.json()["status"] == "unavailable"
    assert first.json()["items"][0]["item_id"] == missing_item["item_id"]
    assert first.json()["items"][0]["status"] == "unavailable"
    assert first.json()["items"][0]["points"] == []
    assert "history is unavailable" in first.json()["limitations"][0]
    zero_forecast = client.post(
        forecast_url,
        headers=_headers(csrf, "zero-history"),
        json={
            "snapshot_id": snapshot["snapshot_id"],
            "item_ids": [zero_item["item_id"]],
        },
    )
    assert zero_forecast.status_code == 201
    assert zero_forecast.json()["status"] == "available"
    assert [
        point["quantity"] for point in zero_forecast.json()["items"][0]["points"]
    ] == ["0"] * 7
    replay = client.post(
        forecast_url, headers=_headers(csrf, "no-history"), json=payload
    )
    assert replay.status_code == 201
    assert replay.headers["Idempotency-Replayed"] == "true"
    conflict = client.post(
        forecast_url,
        headers=_headers(csrf, "no-history"),
        json={"snapshot_id": snapshot["snapshot_id"], "item_ids": [items["SYN-RICE"]]},
    )
    assert conflict.status_code == 409
    with SessionLocal.begin() as db:
        viewer = User(
            email=f"viewer-{uuid4().hex}@example.test",
            password_hash=auth.password_hash.hash(PASSWORD),
        )
        db.add(viewer)
        db.flush()
        db.add(Membership(user_id=viewer.id, location_id=account[1], role="viewer"))
        viewer_email = viewer.email
    viewer_client, viewer_location, viewer_csrf = _client(viewer_email)
    assert (
        viewer_client.get(
            f"/api/v1/locations/{viewer_location}/forecasts/{first.json()['forecast_id']}"
        ).status_code
        == 200
    )
    assert (
        viewer_client.post(
            f"/api/v1/locations/{viewer_location}/snapshots",
            headers=_headers(viewer_csrf),
            json={"as_of": AS_OF.isoformat()},
        ).status_code
        == 403
    )
    assert (
        viewer_client.post(
            f"/api/v1/locations/{viewer_location}/forecasts",
            headers=_headers(viewer_csrf),
            json=payload,
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/locations/{uuid4()}/forecasts/{first.json()['forecast_id']}"
        ).status_code
        == 404
    )
    viewer_client.close()
    client.close()


def test_snapshot_and_concurrent_inventory_update_are_serialized(account):
    from api import snapshots
    from api.location_revision import increment_location_revision

    client, location, csrf, source_id, item_id = _inventory_setup(account)
    batch = _batch(client, location, csrf, source_id, item_id)
    assert batch.status_code == 201, batch.text
    batch_id = batch.json()["batch_id"]
    snapshot_locked = Event()
    writer_waiting = Event()
    allow_snapshot = Event()
    capture = snapshots._capture_snapshot

    def capture_task():
        with SessionLocal.begin() as db:
            db.scalar(
                select(Location)
                .where(Location.id == account[1])
                .with_for_update(key_share=True)
            )
            snapshot_locked.set()
            assert allow_snapshot.wait(timeout=5)
            snapshot = capture(db, account[1], date(2026, 12, 12))
            return snapshot.id, snapshot.revision

    def movement_task():
        with SessionLocal.begin() as db:
            writer_waiting.set()
            increment_location_revision(db, account[1])
            batch_row = db.scalar(
                select(InventoryBatch)
                .where(
                    InventoryBatch.id == UUID(batch_id),
                    InventoryBatch.location_id == account[1],
                )
                .with_for_update()
            )
            assert batch_row is not None
            db.add(
                InventoryMovement(
                    location_id=account[1],
                    event_id=uuid4(),
                    batch_id=UUID(batch_id),
                    kind="consumption",
                    quantity=Decimal("3.000"),
                    occurred_at=datetime.now(UTC),
                    source_id=UUID(source_id),
                )
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        snapshot_future = pool.submit(capture_task)
        assert snapshot_locked.wait(timeout=5)
        movement_future = pool.submit(movement_task)
        assert writer_waiting.wait(timeout=5)
        assert not movement_future.done()
        allow_snapshot.set()
        snapshot_id, snapshot_revision = snapshot_future.result(timeout=10)
        movement_future.result(timeout=10)
    with SessionLocal() as db:
        captured = db.get(SnapshotBatch, (snapshot_id, account[1], UUID(batch_id)))
        assert captured is not None
        assert captured.physical_qty == Decimal("10.000")
        ledger = list(
            db.scalars(
                select(InventoryMovement).where(
                    InventoryMovement.batch_id == UUID(batch_id)
                )
            )
        )
        final_qty = sum(
            (
                row.quantity
                if row.kind in {"receipt", "adjustment_in"}
                else -row.quantity
                for row in ledger
            ),
            start=Decimal(0),
        )
        assert final_qty == Decimal("7.000")
        location_row = db.get(Location, account[1])
        assert location_row is not None
        assert location_row.revision == snapshot_revision + 1
    client.close()
