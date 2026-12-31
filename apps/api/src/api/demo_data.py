"""Prepare a synthetic browser-demo scenario in a guarded isolated database."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
from datetime import datetime, timedelta
from getpass import getpass
from pathlib import Path
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError

REPOSITORY = Path(__file__).resolve().parents[4]
BUNDLE = REPOSITORY / "data/processed/synthetic/seed-42-v1"
GENERATOR_RUN_ID = "synthetic-scenario-v1.0.0-seed-42"
DEMO_RUN_PREFIX = "nw022p-demo-seed42-"
BUSINESS_ZONE = ZoneInfo("Asia/Jakarta")


def _identity(url: str) -> tuple[object, ...]:
    engine = create_engine(url, connect_args={"connect_timeout": 2}, pool_size=1)
    try:
        with engine.connect() as connection:
            return tuple(
                connection.execute(
                    text(
                        "SELECT current_database(), inet_server_addr()::text, "
                        "inet_server_port(), (SELECT oid FROM pg_database "
                        "WHERE datname = current_database()), "
                        "pg_postmaster_start_time()::text"
                    )
                ).one()
            )
    finally:
        engine.dispose()


def require_isolated_target() -> str:
    """Fail closed unless TEST_DATABASE_URL is distinct from the dev DB."""
    test_url = os.environ.get("TEST_DATABASE_URL")
    dev_url = os.environ.get("NW016R_DEVELOPMENT_DATABASE_URL")
    if dev_url is None:
        dev_url = os.environ.get("DATABASE_URL")
    if dev_url is None:
        value = dotenv_values(REPOSITORY / "apps/api/.env").get("DATABASE_URL")
        dev_url = value if isinstance(value, str) else None
    if not test_url or not dev_url:
        raise RuntimeError(
            "TEST_DATABASE_URL and the development DATABASE_URL are required"
        )
    try:
        expected_name = make_url(test_url).database
        target = _identity(test_url)
        development = _identity(dev_url)
    except (ArgumentError, SQLAlchemyError, ValueError) as exc:
        raise RuntimeError("Could not verify isolated PostgreSQL identity") from exc
    if not expected_name or target[0] != expected_name:
        raise RuntimeError("TEST_DATABASE_URL resolved to an unexpected database")
    if target == development:
        raise RuntimeError("Demo preparation refuses the development database")
    os.environ["DATABASE_URL"] = test_url
    return test_url


def verify_bundle() -> tuple[dict[str, Any], bytes, list[dict[str, str]]]:
    manifest = json.loads((BUNDLE / "manifest.json").read_text(encoding="utf-8"))
    if (
        manifest.get("seed") != 42
        or manifest.get("source_id") != GENERATOR_RUN_ID
        or manifest.get("provenance") != "synthetic"
        or manifest.get("public_dataset_inputs") is not False
        or manifest.get("demand_is_latent") is not True
    ):
        raise RuntimeError("The seed-42 bundle identity or provenance is invalid")
    aggregate = hashlib.sha256()
    for name in sorted(manifest["files"]):
        content = (BUNDLE / name).read_bytes()
        metadata = manifest["files"][name]
        if len(content) != metadata["size_bytes"]:
            raise RuntimeError(f"Synthetic bundle size check failed for {name}")
        if hashlib.sha256(content).hexdigest() != metadata["sha256"]:
            raise RuntimeError(f"Synthetic bundle checksum failed for {name}")
        aggregate.update(name.encode("utf-8") + b"\0" + content)
    if aggregate.hexdigest() != manifest["dataset_sha256"]:
        raise RuntimeError("Synthetic bundle aggregate checksum failed")
    history = (BUNDLE / "historical_demand.csv").read_bytes()
    if history.count(b"\n") != 601:
        raise RuntimeError("Expected exactly 600 historical demand records")
    with (BUNDLE / "ingredients.csv").open(encoding="utf-8", newline="") as file:
        ingredients = list(csv.DictReader(file))
    return manifest, history, ingredients


def _headers(csrf: str, key: str) -> dict[str, str]:
    return {"X-CSRF-Token": csrf, "Idempotency-Key": key}


def _expect(
    response: Any, status: int | tuple[int, ...], operation: str
) -> dict[str, Any]:
    expected = (status,) if isinstance(status, int) else status
    if response.status_code not in expected:
        detail = response.text[:500]
        raise RuntimeError(f"{operation} failed ({response.status_code}): {detail}")
    return response.json()


def prepare(location_id: UUID, email: str, password: str) -> dict[str, Any]:
    manifest, _reference_history, ingredients = verify_bundle()
    from api.main import app
    from api.synthetic import generate_scenario

    with TestClient(app, base_url="https://demo.local") as client:
        login = _expect(
            client.post("/session", json={"email": email, "password": password}),
            201,
            "Operator login",
        )
        membership = next(
            (
                entry
                for entry in login["memberships"]
                if entry["location_id"] == str(location_id)
                and entry["role"] == "operator"
            ),
            None,
        )
        if membership is None:
            raise RuntimeError("Account has no operator membership for this location")
        session = _expect(client.get("/session"), 200, "Current session")
        csrf = session["csrf_token"]
        today = datetime.now().astimezone(BUSINESS_ZONE).date()
        prefix = f"{DEMO_RUN_PREFIX}{today.isoformat()}"
        base = f"/api/v1/locations/{location_id}"

        existing_sources = _expect(
            client.get(f"{base}/sources"), 200, "Existing source lookup"
        )["items"]
        demo_sources = [
            row
            for row in existing_sources
            if row["generator_run_id"] == GENERATOR_RUN_ID
            or str(row["generator_run_id"]).startswith(DEMO_RUN_PREFIX)
        ]
        if any(row["generator_run_id"] != prefix for row in demo_sources):
            raise RuntimeError(
                "Location already has a different demo date; prepare a fresh isolated location"
            )

        source = _expect(
            client.post(
                f"{base}/sources",
                headers=_headers(csrf, "nw022p-demo-source-seed42"),
                json={
                    "kind": "synthetic",
                    "origin": "nirwaste-synthetic-generator",
                    "version": "1.0.0",
                    "license_status": "not_applicable",
                    "generator_run_id": prefix,
                },
            ),
            (200, 201),
            "Synthetic source registration",
        )
        source_id = source["source_id"]
        scenario = generate_scenario(seed=42, start_date=today - timedelta(days=120))
        history_buffer = io.StringIO(newline="")
        history_writer = csv.writer(history_buffer, lineterminator="\n")
        history_writer.writerow(
            (
                "record_id",
                "item_id",
                "period",
                "quantity",
                "unit",
                "target_kind",
                "availability_flag",
                "source_id",
            )
        )
        history_writer.writerows(
            (
                point.record_id,
                point.item_id,
                point.period.isoformat(),
                format(point.quantity, "f"),
                point.unit,
                point.target_kind,
                "",
                prefix,
            )
            for point in scenario.historical_demand
        )
        history = history_buffer.getvalue().encode("utf-8")
        items: dict[str, str] = {}
        for ingredient in ingredients:
            item = _expect(
                client.post(
                    f"{base}/items",
                    headers=_headers(csrf, f"nw022p-demo-item-{ingredient['item_id']}"),
                    json={
                        "name": ingredient["name"],
                        "unit": ingredient["unit"],
                        "source_id": source_id,
                        "external_id": ingredient["item_id"],
                    },
                ),
                (200, 201),
                f"Item {ingredient['item_id']} registration",
            )
            items[ingredient["item_id"]] = item["item_id"]

        suppliers: dict[str, str] = {}
        with (BUNDLE / "supplier_terms.csv").open(encoding="utf-8", newline="") as file:
            terms = list(csv.DictReader(file))
        for row in terms:
            external_id = row["supplier_id"]
            supplier = _expect(
                client.post(
                    f"{base}/suppliers",
                    headers=_headers(csrf, f"nw022p-demo-supplier-{external_id}"),
                    json={"source_id": source_id, "external_id": external_id},
                ),
                (200, 201),
                f"Supplier {external_id} registration",
            )
            suppliers[external_id] = supplier["supplier_id"]
            _expect(
                client.post(
                    f"{base}/supplier-terms",
                    headers=_headers(csrf, f"nw022p-demo-term-{row['term_id']}"),
                    json={
                        "item_id": items[row["item_id"]],
                        "supplier_id": supplier["supplier_id"],
                        "lead_days": int(row["lead_days"]),
                        "pack_qty": row["pack_qty"],
                        "min_order_qty": row["min_order_qty"],
                        "shelf_life_days": int(row["shelf_life_days"]),
                        "unit_cost": int(row["unit_cost_idr"]),
                        "source_id": source_id,
                    },
                ),
                201,
                f"Supplier term {row['term_id']} registration",
            )

        demand = _expect(
            client.post(
                f"{base}/imports/demand",
                headers=_headers(csrf, "nw022p-demo-history-seed42"),
                data={"source_id": source_id},
                files={"file": ("historical_demand.csv", history, "text/csv")},
            ),
            201,
            "Historical demand import",
        )

        batches: list[str] = []
        for index, ingredient in enumerate(ingredients):
            expiry_in = 2 if ingredient["item_id"] == "SYN-VEGETABLES" else 10 + index
            batch_id = f"NW022-DEMO-{today.isoformat()}-{ingredient['item_id']}"
            response = _expect(
                client.post(
                    f"{base}/inventory/batches",
                    headers=_headers(csrf, f"{prefix}-batch-{ingredient['item_id']}"),
                    json={
                        "item_id": items[ingredient["item_id"]],
                        "received_on": today.isoformat(),
                        "expiry_on": (today + timedelta(days=expiry_in)).isoformat(),
                        "eligibility": "eligible",
                        "received_qty": (
                            "60.000"
                            if ingredient["item_id"] == "SYN-VEGETABLES"
                            else ingredient["mean_daily_demand"]
                        ),
                        "unit": ingredient["unit"],
                        "source_id": source_id,
                        "external_id": batch_id,
                        "opening_balance": True,
                    },
                ),
                201,
                f"Opening batch {ingredient['item_id']} creation",
            )
            batches.append(response["batch_id"])

        milk = next(row for row in terms if row["item_id"] == "SYN-MILK")
        inbound = _expect(
            client.post(
                f"{base}/inbound",
                headers=_headers(csrf, f"{prefix}-confirmed-inbound-milk"),
                json={
                    "item_id": items["SYN-MILK"],
                    "supplier_id": suppliers[milk["supplier_id"]],
                    "arrival_on": today.isoformat(),
                    "quantity": milk["pack_qty"],
                    "unit": "kg",
                    "expiry_on": (
                        today + timedelta(days=int(milk["shelf_life_days"]))
                    ).isoformat(),
                    "status": "confirmed",
                    "source_id": source_id,
                },
            ),
            201,
            "Confirmed inbound registration",
        )
        return {
            "location_id": str(location_id),
            "provenance": "synthetic",
            "generator_run_id": prefix,
            "dataset_sha256": manifest["dataset_sha256"],
            "historical_period": [
                scenario.historical_demand[0].period.isoformat(),
                scenario.historical_demand[-1].period.isoformat(),
            ],
            "demand_import_id": demand["import_id"],
            "demand_records_inserted": demand["inserted_count"],
            "item_count": len(items),
            "supplier_count": len(suppliers),
            "batch_ids": batches,
            "confirmed_inbound_id": inbound["inbound_id"],
            "operational_date": today.isoformat(),
            "expiry_risk_item": "SYN-VEGETABLES",
            "note": "Seed-42 synthetic generation; not observed restaurant demand or waste.",
            "reference_bundle_sha256": manifest["dataset_sha256"],
            "generated_history_sha256": hashlib.sha256(history).hexdigest(),
        }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Prepare synthetic demo data in a guarded isolated PostgreSQL database"
    )
    parser.add_argument("--location-id", required=True, type=UUID)
    parser.add_argument("--email", required=True)
    args = parser.parse_args()
    database_url = require_isolated_target()
    os.environ["DATABASE_URL"] = database_url
    password = getpass("Existing operator password: ")
    try:
        result = prepare(args.location_id, args.email, password)
    finally:
        password = ""
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
