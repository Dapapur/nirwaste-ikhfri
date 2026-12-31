import csv
import hashlib
import io
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from threading import Barrier
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_master_data import PASSWORD, _headers, _source

from api import auth
from api.database import SessionLocal
from api.models import DemandObservation

REPOSITORY = Path(__file__).resolve().parents[3]
BUNDLE = REPOSITORY / "data/processed/synthetic/seed-42-v1"
RUN_ID = "synthetic-scenario-v1.0.0-seed-42"


def _client(email: str) -> tuple[TestClient, str, str]:
    from api.main import app

    client = TestClient(app, base_url="https://test")
    response = client.post("/session", json={"email": email, "password": PASSWORD})
    assert response.status_code == 201
    current = client.get("/session")
    assert current.status_code == 200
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


def _verified_bundle() -> tuple[dict, bytes]:
    manifest = json.loads((BUNDLE / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["seed"] == 42
    assert manifest["source_id"] == RUN_ID
    assert manifest["provenance"] == "synthetic"
    assert manifest["demand_is_latent"] is True
    assert manifest["public_dataset_inputs"] is False
    assert manifest["historical_days"] == 120
    assert manifest["evaluation_days"] == 60
    assert manifest["historical_end_date"] == "2026-04-30"
    assert manifest["evaluation_start_date"] == "2026-05-01"
    dataset_hash = hashlib.sha256()
    for name in sorted(manifest["files"]):
        metadata = manifest["files"][name]
        content = (BUNDLE / name).read_bytes()
        assert len(content) == metadata["size_bytes"]
        assert hashlib.sha256(content).hexdigest() == metadata["sha256"]
        dataset_hash.update(name.encode("utf-8") + b"\0" + content)
        if name == "evaluation_demand.csv":
            assert content.count(b"\n") == 301
    assert dataset_hash.hexdigest() == manifest["dataset_sha256"]
    history = (BUNDLE / "historical_demand.csv").read_bytes()
    return manifest, history


def _scenario(account) -> tuple[TestClient, str, str, str, bytes, dict]:
    _, _, email, _, _ = account
    client, location, csrf = _client(email)
    source = _source(client, location, csrf, RUN_ID)
    ingredients = list(
        csv.DictReader((BUNDLE / "ingredients.csv").open(encoding="utf-8"))
    )
    item_ids: dict[str, str] = {}
    for ingredient in ingredients:
        created = client.post(
            f"/api/v1/locations/{location}/items",
            headers=_headers(csrf),
            json={
                "name": ingredient["name"],
                "unit": ingredient["unit"],
                "source_id": source["source_id"],
                "external_id": ingredient["item_id"],
            },
        )
        assert created.status_code == 201, created.text
        item_ids[ingredient["item_id"]] = created.json()["item_id"]
    _manifest, history = _verified_bundle()
    return client, location, csrf, source["source_id"], history, item_ids


def _upload(client, location, csrf, source_id, content: bytes, key: str | None = None):
    return client.post(
        f"/api/v1/locations/{location}/imports/demand",
        headers=_headers(csrf, key),
        data={"source_id": source_id},
        files={"file": ("historical_demand.csv", content, "text/csv")},
    )


def test_seed_42_historical_import_and_replay(account):
    client, location, csrf, source_id, history, items = _scenario(account)
    response = _upload(client, location, csrf, source_id, history, "seed-42-history")
    assert response.status_code == 201, response.text
    result = response.json()
    assert result["record_count"] == result["inserted_count"] == 600
    assert result["duplicate_count"] == 0
    assert len(items) == 5

    all_rows = []
    for item_id in items.values():
        rows = []
        cursor = None
        while True:
            params = {
                "item_id": item_id,
                "from": "2026-01-01",
                "to": "2026-04-30",
            }
            if cursor is not None:
                params["cursor"] = cursor
            retrieved = client.get(
                f"/api/v1/locations/{location}/demand", params=params
            )
            assert retrieved.status_code == 200
            page = retrieved.json()["items"]
            assert len(page) <= 50
            rows.extend(page)
            cursor = retrieved.json()["next_cursor"]
            if cursor is None:
                break
        assert len(rows) == 120
        assert {row["unit"] for row in rows} == {"kg"}
        assert {row["granularity"] for row in rows} == {"day"}
        assert {row["target_kind"] for row in rows} == {"simulated_demand"}
        assert {row["availability_flag"] for row in rows} == {None}
        assert {row["provenance"]["kind"] for row in rows} == {"synthetic"}
        assert {row["provenance"]["generator_run_id"] for row in rows} == {RUN_ID}
        all_rows.extend(rows)
    assert len(all_rows) == 600
    assert min(date.fromisoformat(row["period"]) for row in all_rows) == date(
        2026, 1, 1
    )
    assert max(date.fromisoformat(row["period"]) for row in all_rows) == date(
        2026, 4, 30
    )
    original = {
        row["record_id"]: row
        for row in csv.DictReader(io.StringIO(history.decode("utf-8")))
    }
    imported = {row["record_id"]: row for row in all_rows}
    assert imported.keys() == original.keys()
    for record_id, expected in original.items():
        actual = imported[record_id]
        assert actual["period"] == expected["period"]
        assert actual["quantity"] == expected["quantity"]
        assert actual["unit"] == expected["unit"]
        assert actual["source_record_id"] == record_id
    with SessionLocal() as db:
        stored_count = db.scalar(
            select(func.count())
            .select_from(DemandObservation)
            .where(DemandObservation.location_id == account[1])
        )
    assert stored_count == 600

    replay = _upload(
        client, location, csrf, source_id, history, "seed-42-history-replay"
    )
    assert replay.status_code == 201, replay.text
    assert replay.json()["import_id"] == result["import_id"]
    assert replay.json()["inserted_count"] == 0
    assert replay.json()["duplicate_count"] == 600
    keyed_replay = _upload(
        client, location, csrf, source_id, history, "seed-42-history"
    )
    assert keyed_replay.status_code == 201
    assert keyed_replay.headers["Idempotency-Replayed"] == "true"
    assert keyed_replay.json() == result


def test_demand_zero_unknown_and_input_validation(account):
    client, location, csrf, source_id, history, _items = _scenario(account)
    lines = history.decode().splitlines()
    row = next(csv.DictReader(io.StringIO(history.decode())))
    row["record_id"] = "DEMAND-ZERO-UNKNOWN"
    row["period"] = "2026-12-01"
    row.pop("day_index")
    row["quantity"] = "0.000"
    row["availability_flag"] = ""
    zero_run_id = f"synthetic-test-{uuid4().hex}"
    source = _source(client, location, csrf, zero_run_id)
    created = client.post(
        f"/api/v1/locations/{location}/items",
        headers=_headers(csrf),
        json={
            "name": "Rice zero test",
            "unit": "kg",
            "source_id": source["source_id"],
            "external_id": "ZERO-RICE",
        },
    )
    assert created.status_code == 201
    zero_item_id = created.json()["item_id"]
    row["item_id"] = "ZERO-RICE"
    row["source_id"] = zero_run_id
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=next(csv.reader([lines[0]])))
    writer.writeheader()
    writer.writerow(row)
    response = _upload(
        client, location, csrf, source["source_id"], output.getvalue().encode()
    )
    assert response.status_code == 201, response.text
    stored = client.get(
        f"/api/v1/locations/{location}/demand",
        params={"item_id": zero_item_id, "from": "2026-12-01", "to": "2026-12-01"},
    ).json()["items"]
    assert len(stored) == 1
    assert stored[0]["quantity"] == "0.000"
    assert stored[0]["availability_flag"] is None

    for field, bad_value in (
        ("quantity", "-1"),
        ("quantity", "1.0001"),
        ("quantity", ""),
        ("period", "not-a-date"),
        ("period", "20260101"),
        ("item_id", "UNKNOWN-ITEM"),
        ("unit", "L"),
        ("source_id", "wrong-source"),
    ):
        invalid = dict(row)
        invalid["record_id"] = f"INVALID-{field}-{bad_value}"
        invalid[field] = bad_value
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=next(csv.reader([lines[0]])))
        writer.writeheader()
        writer.writerow(invalid)
        rejected = _upload(
            client, location, csrf, source["source_id"], output.getvalue().encode()
        )
        assert rejected.status_code in {409, 422}, (field, rejected.text)

    evaluation_row = next(csv.DictReader(io.StringIO(history.decode())))
    evaluation_row["record_id"] = "EVALUATION-MUST-NOT-IMPORT"
    evaluation_row["day_index"] = "120"
    evaluation_row["period"] = "2026-05-01"
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=next(csv.reader([lines[0]])))
    writer.writeheader()
    writer.writerow(evaluation_row)
    rejected = _upload(client, location, csrf, source_id, output.getvalue().encode())
    assert rejected.status_code == 422


def test_conflicting_demand_duplicate_rolls_back(account):
    client, location, csrf, source_id, history, _ = _scenario(account)
    rows = list(csv.DictReader(io.StringIO(history.decode())))
    initial = io.StringIO()
    writer = csv.DictWriter(initial, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows[:-1])
    assert (
        _upload(
            client, location, csrf, source_id, initial.getvalue().encode()
        ).status_code
        == 201
    )
    rows[0]["quantity"] = "999.000"
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerow(rows[-1])
    writer.writerow(rows[0])
    conflict = _upload(client, location, csrf, source_id, output.getvalue().encode())
    assert conflict.status_code == 409, conflict.text
    with SessionLocal() as db:
        count = db.scalar(
            select(func.count())
            .select_from(DemandObservation)
            .where(DemandObservation.location_id == account[1])
        )
    assert count == 599


def test_concurrent_identical_demand_import_is_idempotent(account):
    client, _location, _csrf, source_id, history, _ = _scenario(account)
    client.close()
    barrier = Barrier(2)

    def upload() -> tuple[int, dict]:
        request_client, request_location, request_csrf = _client(account[2])
        barrier.wait()
        try:
            response = _upload(
                request_client,
                request_location,
                request_csrf,
                source_id,
                history,
                f"concurrent-history-{uuid4().hex}",
            )
            return response.status_code, response.json()
        finally:
            request_client.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(lambda _: upload(), range(2)))
    assert [status for status, _ in statuses] == [201, 201]
    results = [result for _, result in statuses]
    assert results[0]["import_id"] == results[1]["import_id"]
    assert sorted(result["inserted_count"] for result in results) == [0, 600]
    assert sorted(result["duplicate_count"] for result in results) == [0, 600]
    with SessionLocal() as db:
        count = db.scalar(
            select(func.count())
            .select_from(DemandObservation)
            .where(DemandObservation.location_id == account[1])
        )
    assert count == 600


def test_demand_write_requires_operator_csrf_and_authorized_location(account):
    _, _, email, _, _ = account
    operator, location, csrf = _client(email)
    source = _source(operator, location, csrf, RUN_ID)
    owned_item = operator.post(
        f"/api/v1/locations/{location}/items",
        headers=_headers(csrf),
        json={
            "name": "Viewer read item",
            "unit": "kg",
            "source_id": source["source_id"],
            "external_id": "VIEWER-RICE",
        },
    )
    assert owned_item.status_code == 201
    # A separate viewer membership uses a separate account without changing the operator fixture.
    from api.models import DataSource, Item, Location, Membership, User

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
    assert viewer_location == location
    viewer_read = viewer_client.get(
        f"/api/v1/locations/{location}/demand",
        params={
            "item_id": owned_item.json()["item_id"],
            "from": "2026-01-01",
            "to": "2026-01-01",
        },
    )
    assert viewer_read.status_code == 200
    unauthorized_write = viewer_client.post(
        f"/api/v1/locations/{location}/imports/demand",
        headers=_headers(viewer_csrf),
        data={"source_id": source["source_id"]},
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert unauthorized_write.status_code == 403
    no_csrf = operator.post(
        f"/api/v1/locations/{location}/imports/demand",
        headers={"Idempotency-Key": uuid4().hex},
        data={"source_id": source["source_id"]},
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert no_csrf.status_code == 403
    foreign_location = Location(name=f"foreign-demand-{uuid4().hex}")
    with SessionLocal.begin() as db:
        db.add(foreign_location)
        db.flush()
        foreign_source = DataSource(
            location_id=foreign_location.id,
            kind="synthetic",
            origin="nirwaste-synthetic-generator",
            version="1.0.0",
            license_status="not_applicable",
            generator_run_id=f"foreign-run-{uuid4().hex}",
        )
        db.add(foreign_source)
        db.flush()
        foreign_source_id = foreign_source.id
        foreign_item = Item(
            location_id=foreign_location.id,
            name="Foreign demand item",
            unit="kg",
            source_id=foreign_source.id,
        )
        db.add(foreign_item)
        db.flush()
        foreign_item_id = foreign_item.id
        foreign_location_id = foreign_location.id
    cross_location = operator.post(
        f"/api/v1/locations/{location}/imports/demand",
        headers=_headers(csrf),
        data={"source_id": str(foreign_source_id)},
        files={
            "file": (
                "one.csv",
                b"record_id,item_id,period,quantity,unit,target_kind,availability_flag,source_id\n",
                "text/csv",
            )
        },
    )
    assert cross_location.status_code == 404
    concealed_item = operator.get(
        f"/api/v1/locations/{location}/demand",
        params={
            "item_id": str(foreign_item_id),
            "from": "2026-01-01",
            "to": "2026-01-01",
        },
    )
    assert concealed_item.status_code == 404
    foreign = uuid4()
    concealed = operator.get(
        f"/api/v1/locations/{foreign}/demand",
        params={"item_id": str(uuid4()), "from": "2026-01-01", "to": "2026-01-01"},
    )
    assert concealed.status_code == 404
    viewer_client.close()
    operator.close()
    with SessionLocal.begin() as db:
        db.query(User).filter(User.email == viewer_email).delete()
        db.query(Location).filter(Location.id == foreign_location_id).delete()
