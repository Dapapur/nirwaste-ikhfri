from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from api import auth
from api.database import SessionLocal
from api.models import DataSource, Item, Location

PASSWORD = "valid-test-password-934!"


def _client(email: str) -> tuple[TestClient, str, str]:
    from api.main import app

    client = TestClient(app, base_url="https://test")
    login = client.post("/session", json={"email": email, "password": PASSWORD})
    assert login.status_code == 201
    current = client.get("/session")
    assert current.status_code == 200
    return (
        client,
        current.json()["memberships"][0]["location_id"],
        current.json()["csrf_token"],
    )


def _headers(csrf: str, key: str | None = None) -> dict[str, str]:
    return {
        "X-CSRF-Token": csrf,
        "Idempotency-Key": key or uuid4().hex,
    }


def _source(
    client: TestClient, location: str, csrf: str, run: str | None = None
) -> dict:
    response = client.post(
        f"/api/v1/locations/{location}/sources",
        headers=_headers(csrf),
        json={
            "kind": "synthetic",
            "origin": "nirwaste-synthetic-generator",
            "version": "1.0.0",
            "license_status": "not_applicable",
            "generator_run_id": run or f"test-run-{uuid4().hex}",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _item(
    client: TestClient, location: str, csrf: str, source_id: str, external_id: str
) -> dict:
    response = client.post(
        f"/api/v1/locations/{location}/items",
        headers=_headers(csrf),
        json={
            "name": f"Item {external_id}",
            "unit": "kg",
            "source_id": source_id,
            "external_id": external_id,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _supplier(
    client: TestClient, location: str, csrf: str, source_id: str, external_id: str
) -> dict:
    response = client.post(
        f"/api/v1/locations/{location}/suppliers",
        headers=_headers(csrf),
        json={"source_id": source_id, "external_id": external_id},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _term_payload(item_id: str, supplier_id: str, source_id: str) -> dict[str, object]:
    return {
        "item_id": item_id,
        "supplier_id": supplier_id,
        "lead_days": 2,
        "pack_qty": "5.000",
        "min_order_qty": "5.000",
        "shelf_life_days": 30,
        "unit_cost": 15000,
        "source_id": source_id,
    }


@pytest.fixture
def context(account):
    _, _, email, _, _ = account
    client, location, csrf = _client(email)
    source = _source(client, location, csrf)
    return client, location, csrf, source["source_id"]


def test_synthetic_master_identity_and_supplier_lifecycle(context):
    client, location, csrf, source_id = context
    item = _item(client, location, csrf, source_id, "SYN-RICE")
    replay = client.post(
        f"/api/v1/locations/{location}/items",
        headers=_headers(csrf),
        json={
            "name": "Item SYN-RICE",
            "unit": "kg",
            "source_id": source_id,
            "external_id": "SYN-RICE",
        },
    )
    assert replay.status_code == 200
    assert replay.json()["item_id"] == item["item_id"]
    assert len(client.get(f"/api/v1/locations/{location}/items").json()["items"]) == 1

    conflict = client.post(
        f"/api/v1/locations/{location}/items",
        headers=_headers(csrf),
        json={
            "name": "Conflicting rice",
            "unit": "kg",
            "source_id": source_id,
            "external_id": "SYN-RICE",
        },
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "CONFLICT"
    assert conflict.json()["error"]["request_id"] == conflict.headers["x-request-id"]

    supplier = _supplier(client, location, csrf, source_id, "SYN-SUPPLIER-001")
    assert supplier["code"] == "SYN-SUPPLIER-001"
    assert supplier["name"] == "Pemasok Simulasi 001"
    assert (
        client.patch(
            f"/api/v1/locations/{location}/suppliers/{supplier['supplier_id']}",
            headers=_headers(csrf),
            json={"code": "CHANGED", "name": "Not allowed"},
        ).status_code
        == 422
    )
    assert (
        client.delete(
            f"/api/v1/locations/{location}/suppliers/{supplier['supplier_id']}"
        ).status_code
        == 405
    )
    assert (
        client.post(
            f"/api/v1/locations/{location}/suppliers",
            headers=_headers(csrf),
            json={"code": supplier["code"], "name": "Duplicate code"},
        ).status_code
        == 409
    )
    same_supplier = client.post(
        f"/api/v1/locations/{location}/suppliers",
        headers=_headers(csrf),
        json={"source_id": source_id, "external_id": "SYN-SUPPLIER-001"},
    )
    assert same_supplier.status_code == 200
    assert same_supplier.json()["supplier_id"] == supplier["supplier_id"]
    assert (
        client.post(
            f"/api/v1/locations/{location}/suppliers",
            headers=_headers(csrf),
            json={"source_id": source_id, "external_id": "SYN-SUPPLIER-1"},
        ).status_code
        == 422
    )

    term_response = client.post(
        f"/api/v1/locations/{location}/supplier-terms",
        headers=_headers(csrf),
        json=_term_payload(item["item_id"], supplier["supplier_id"], source_id),
    )
    assert term_response.status_code == 201
    term = term_response.json()
    updated_term = client.put(
        f"/api/v1/locations/{location}/supplier-terms/{term['term_id']}",
        headers=_headers(csrf),
        json={
            **_term_payload(item["item_id"], supplier["supplier_id"], source_id),
            "active": True,
            "version": term["version"],
            "unit_cost": 16000,
        },
    )
    assert updated_term.status_code == 200
    assert updated_term.json()["unit_cost"] == 16000
    assert updated_term.json()["version"] == term["version"] + 1
    stale_term = client.put(
        f"/api/v1/locations/{location}/supplier-terms/{term['term_id']}",
        headers=_headers(csrf),
        json={
            **_term_payload(item["item_id"], supplier["supplier_id"], source_id),
            "active": True,
            "version": term["version"],
        },
    )
    assert stale_term.status_code == 409
    term = updated_term.json()

    deactivated = client.patch(
        f"/api/v1/locations/{location}/suppliers/{supplier['supplier_id']}",
        headers=_headers(csrf),
        json={"name": "Pemasok Berhenti", "active": False},
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["active"] is False
    stored_term = client.get(
        f"/api/v1/locations/{location}/supplier-terms",
        params={"item_id": item["item_id"]},
    ).json()["items"][0]
    assert stored_term["active"] is False
    assert stored_term["version"] == term["version"] + 1

    rejected = client.post(
        f"/api/v1/locations/{location}/supplier-terms",
        headers=_headers(csrf),
        json=_term_payload(item["item_id"], supplier["supplier_id"], source_id),
    )
    assert rejected.status_code == 422

    reactivated = client.patch(
        f"/api/v1/locations/{location}/suppliers/{supplier['supplier_id']}",
        headers=_headers(csrf),
        json={"active": True},
    )
    assert reactivated.status_code == 200
    assert (
        client.get(
            f"/api/v1/locations/{location}/supplier-terms",
            params={"item_id": item["item_id"]},
        ).json()["items"][0]["active"]
        is False
    )


def test_source_identity_lineage_and_idempotency(context):
    client, location, csrf, source_id = context
    source_body = {
        "kind": "synthetic",
        "origin": "nirwaste-synthetic-generator",
        "version": "1.0.0",
        "license_status": "not_applicable",
        "generator_run_id": "test-run-fixed",
    }
    same_source = client.post(
        f"/api/v1/locations/{location}/sources",
        headers=_headers(csrf),
        json=source_body,
    )
    assert same_source.status_code == 201
    source_replay = client.post(
        f"/api/v1/locations/{location}/sources",
        headers=_headers(csrf),
        json=source_body,
    )
    assert source_replay.status_code == 200
    assert source_replay.json()["source_id"] == same_source.json()["source_id"]
    source_list = client.get(f"/api/v1/locations/{location}/sources")
    listed = next(
        source
        for source in source_list.json()["items"]
        if source["source_id"] == same_source.json()["source_id"]
    )
    assert listed["parent_source_ids"] == []
    source_conflict = client.post(
        f"/api/v1/locations/{location}/sources",
        headers=_headers(csrf),
        json={**source_body, "version": "2.0.0"},
    )
    assert source_conflict.status_code == 409
    key = uuid4().hex
    create = client.post(
        f"/api/v1/locations/{location}/suppliers",
        headers=_headers(csrf, key),
        json={"code": "LOCAL-01", "name": "Pemasok Lokal"},
    )
    assert create.status_code == 201
    replay = client.post(
        f"/api/v1/locations/{location}/suppliers",
        headers=_headers(csrf, key),
        json={"code": "LOCAL-01", "name": "Pemasok Lokal"},
    )
    assert replay.status_code == 201
    assert replay.headers["Idempotency-Replayed"] == "true"
    assert replay.json()["supplier_id"] == create.json()["supplier_id"]
    mismatch = client.post(
        f"/api/v1/locations/{location}/suppliers",
        headers=_headers(csrf, key),
        json={"code": "LOCAL-02", "name": "Other"},
    )
    assert mismatch.status_code == 409

    observed_hash = "a" * 64
    observed = client.post(
        f"/api/v1/locations/{location}/sources",
        headers=_headers(csrf),
        json={
            "kind": "observed",
            "origin": "https://example.test/source.csv",
            "version": "2026-01",
            "license_status": "verified_for_test",
            "acquired_at": datetime.now(UTC).isoformat(),
            "content_hash": observed_hash,
        },
    )
    assert observed.status_code == 201
    derived = client.post(
        f"/api/v1/locations/{location}/sources",
        headers=_headers(csrf),
        json={
            "kind": "derived",
            "origin": "nirwaste-test-transform",
            "version": "1",
            "license_status": "not_applicable",
            "acquired_at": datetime.now(UTC).isoformat(),
            "content_hash": "b" * 64,
            "parent_source_ids": [source_id],
            "transformation_version": "test-v1",
        },
    )
    assert derived.status_code == 201
    assert derived.json()["parent_source_ids"] == [source_id]
    derived_list = client.get(f"/api/v1/locations/{location}/sources")
    listed_derived = next(
        source
        for source in derived_list.json()["items"]
        if source["source_id"] == derived.json()["source_id"]
    )
    assert listed_derived["parent_source_ids"] == [source_id]
    conflict = client.post(
        f"/api/v1/locations/{location}/sources",
        headers=_headers(csrf),
        json={
            "kind": "observed",
            "origin": "https://example.test/source.csv",
            "version": "2026-01",
            "license_status": "changed",
            "acquired_at": datetime.now(UTC).isoformat(),
            "content_hash": observed_hash,
        },
    )
    assert conflict.status_code == 409


def test_viewer_csrf_and_location_scope(context, account):
    client, location, csrf, source_id = context
    user_id, _, _, _, _ = account
    from api.main import app

    unauthenticated = TestClient(app, base_url="https://test")
    assert (
        unauthenticated.get(f"/api/v1/locations/{location}/suppliers").status_code
        == 401
    )
    no_csrf = client.post(
        f"/api/v1/locations/{location}/suppliers",
        headers={"Idempotency-Key": uuid4().hex},
        json={"code": "NO-CSRF", "name": "Denied"},
    )
    assert no_csrf.status_code == 403
    with SessionLocal.begin() as db:
        from api.models import Membership

        membership = db.scalar(select(Membership).where(Membership.user_id == user_id))
        assert membership is not None
        membership.role = "viewer"
    assert client.get(f"/api/v1/locations/{location}/suppliers").status_code == 200
    denied = client.post(
        f"/api/v1/locations/{location}/suppliers",
        headers=_headers(csrf),
        json={"code": "VIEWER", "name": "Denied"},
    )
    assert denied.status_code == 403
    with SessionLocal.begin() as db:
        from api.models import Membership

        membership = db.scalar(select(Membership).where(Membership.user_id == user_id))
        assert membership is not None
        membership.role = "operator"

    other_location = Location(name=f"foreign-{uuid4().hex}")
    with SessionLocal.begin() as db:
        db.add(other_location)
        db.flush()
        foreign_source = DataSource(
            location_id=other_location.id,
            kind="synthetic",
            origin="test",
            version="1",
            license_status="not_applicable",
            generator_run_id=f"foreign-run-{uuid4().hex}",
        )
        db.add(foreign_source)
        db.flush()
        foreign_item = Item(
            location_id=other_location.id,
            name="Foreign item",
            unit="kg",
            source_id=foreign_source.id,
        )
        db.add(foreign_item)
        db.flush()
        foreign_ids = (
            other_location.id,
            foreign_source.id,
            foreign_item.id,
            other_location.public_id,
        )
    try:
        assert (
            client.get(f"/api/v1/locations/{foreign_ids[3]}/suppliers").status_code
            == 404
        )
        lineage = client.post(
            f"/api/v1/locations/{location}/sources",
            headers=_headers(csrf),
            json={
                "kind": "derived",
                "origin": "foreign-parent-test",
                "version": "1",
                "license_status": "not_applicable",
                "acquired_at": datetime.now(UTC).isoformat(),
                "content_hash": "c" * 64,
                "parent_source_ids": [str(foreign_ids[1])],
                "transformation_version": "test-v1",
            },
        )
        assert lineage.status_code == 422
        response = client.post(
            f"/api/v1/locations/{location}/supplier-terms",
            headers=_headers(csrf),
            json=_term_payload(str(foreign_ids[2]), str(uuid4()), source_id),
        )
        assert response.status_code == 422
    finally:
        with SessionLocal.begin() as db:
            db.query(Item).filter(Item.location_id == foreign_ids[0]).delete()
            db.query(DataSource).filter(
                DataSource.location_id == foreign_ids[0]
            ).delete()
            db.query(Location).filter(Location.id == foreign_ids[0]).delete()


def test_concurrent_active_terms_are_constrained(context):
    client, location, csrf, source_id = context
    item = _item(client, location, csrf, source_id, "SYN-CHICKEN")
    first = _supplier(client, location, csrf, source_id, "SYN-SUPPLIER-001")
    second = _supplier(client, location, csrf, source_id, "SYN-SUPPLIER-002")
    barrier = Barrier(2)

    def create(supplier_id: str) -> int:
        from api.main import app

        request_client = TestClient(app, base_url="https://test")
        request_client.cookies.set(auth.COOKIE_NAME, client.cookies[auth.COOKIE_NAME])
        barrier.wait()
        response = request_client.post(
            f"/api/v1/locations/{location}/supplier-terms",
            headers=_headers(csrf),
            json=_term_payload(item["item_id"], supplier_id, source_id),
        )
        return response.status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = sorted(
            executor.map(create, [first["supplier_id"], second["supplier_id"]])
        )
    assert statuses == [201, 409]
    active = client.get(
        f"/api/v1/locations/{location}/supplier-terms",
        params={"item_id": item["item_id"]},
    ).json()["items"]
    assert sum(term["active"] for term in active) == 1


def test_concurrent_synthetic_imports_resolve_same_master_ids(context):
    client, location, csrf, _ = context
    barrier = Barrier(2)
    source_body = {
        "kind": "synthetic",
        "origin": "nirwaste-synthetic-generator",
        "version": "1.0.0",
        "license_status": "not_applicable",
        "generator_run_id": "concurrent-synthetic-run",
    }

    def import_source(_: int) -> tuple[int, str]:
        from api.main import app

        request_client = TestClient(app, base_url="https://test")
        request_client.cookies.set(auth.COOKIE_NAME, client.cookies[auth.COOKIE_NAME])
        barrier.wait()
        response = request_client.post(
            f"/api/v1/locations/{location}/sources",
            headers=_headers(csrf),
            json=source_body,
        )
        return response.status_code, response.json().get("source_id", "")

    with ThreadPoolExecutor(max_workers=2) as executor:
        source_results = list(executor.map(import_source, range(2)))
    assert sorted(status for status, _ in source_results) == [200, 201]
    source_ids = {source_id for _, source_id in source_results}
    assert len(source_ids) == 1
    source_id = source_ids.pop()
    item_barrier = Barrier(2)

    def import_item(_: int) -> tuple[int, str]:
        from api.main import app

        request_client = TestClient(app, base_url="https://test")
        request_client.cookies.set(auth.COOKIE_NAME, client.cookies[auth.COOKIE_NAME])
        item_barrier.wait()
        response = request_client.post(
            f"/api/v1/locations/{location}/items",
            headers=_headers(csrf),
            json={
                "name": "Concurrent rice",
                "unit": "kg",
                "source_id": source_id,
                "external_id": "SYN-RICE",
            },
        )
        return response.status_code, response.json().get("item_id", "")

    with ThreadPoolExecutor(max_workers=2) as executor:
        item_results = list(executor.map(import_item, range(2)))
    assert sorted(status for status, _ in item_results) == [200, 201]
    assert len({item_id for _, item_id in item_results}) == 1


def test_master_data_validation_rejects_invalid_units_and_terms(context):
    client, location, csrf, source_id = context
    invalid_item = client.post(
        f"/api/v1/locations/{location}/items",
        headers=_headers(csrf),
        json={"name": "Bad", "unit": "g", "source_id": source_id},
    )
    assert invalid_item.status_code == 422
    assert invalid_item.json()["error"]["code"] == "INVALID_INPUT"
    assert "input" not in str(invalid_item.json()["error"]["details"])
    item = _item(client, location, csrf, source_id, "SYN-RICE")
    supplier = _supplier(client, location, csrf, source_id, "SYN-SUPPLIER-001")
    invalid_term = client.post(
        f"/api/v1/locations/{location}/supplier-terms",
        headers=_headers(csrf),
        json={
            **_term_payload(item["item_id"], supplier["supplier_id"], source_id),
            "pack_qty": "0",
            "unit_cost": -1,
        },
    )
    assert invalid_term.status_code == 422
    assert (
        client.get(
            f"/api/v1/locations/{location}/supplier-terms",
            params={"item_id": item["item_id"]},
        ).json()["items"]
        == []
    )
