import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select

from api import demo_data
from api.database import SessionLocal
from api.models import (
    DataSource,
    DemandObservation,
    Inbound,
    InventoryBatch,
    Item,
    Supplier,
    SupplierTerm,
)


def test_demo_guard_fails_before_identity_lookup_without_explicit_test_target(
    monkeypatch,
):
    monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
    monkeypatch.delenv("NW016R_DEVELOPMENT_DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(
        demo_data,
        "dotenv_values",
        lambda _path: {},
    )
    monkeypatch.setattr(
        demo_data,
        "_identity",
        lambda _url: pytest.fail("identity lookup must not happen without both URLs"),
    )
    with pytest.raises(RuntimeError, match="TEST_DATABASE_URL"):
        demo_data.require_isolated_target()


def test_demo_bundle_is_manifest_verified_and_excludes_evaluation_rows():
    manifest, history, ingredients = demo_data.verify_bundle()
    assert manifest["seed"] == 42
    assert manifest["provenance"] == "synthetic"
    assert manifest["dataset_sha256"] == (
        "41a1b3a7132a570bcf978d729c85afd2394124ae09a75aaa63a1458db58e8987"
    )
    assert history.count(b"\n") == 601
    assert len(ingredients) == 5
    assert (
        json.loads((demo_data.BUNDLE / "manifest.json").read_text())[
            "evaluation_start_date"
        ]
        == "2026-05-01"
    )


def test_demo_preparation_replays_without_duplicate_domain_records(account):
    location_uuid = account[4]
    first = demo_data.prepare(location_uuid, account[2], "valid-test-password-934!")
    second = demo_data.prepare(location_uuid, account[2], "valid-test-password-934!")

    assert first["demand_records_inserted"] == second["demand_records_inserted"]
    assert first["demand_records_inserted"] == 600
    assert first["item_count"] == second["item_count"] == 5
    assert first["supplier_count"] == second["supplier_count"] == 5
    assert first["batch_ids"] == second["batch_ids"]
    assert first["confirmed_inbound_id"] == second["confirmed_inbound_id"]
    assert first["provenance"] == "synthetic"
    assert first["expiry_risk_item"] == "SYN-VEGETABLES"
    assert first["generator_run_id"].startswith(demo_data.DEMO_RUN_PREFIX)
    assert (
        first["operational_date"]
        == datetime.now(ZoneInfo("Asia/Jakarta")).date().isoformat()
    )
    assert (
        first["historical_period"][1]
        == (
            datetime.now(ZoneInfo("Asia/Jakarta")).date() - timedelta(days=1)
        ).isoformat()
    )

    with SessionLocal() as db:
        location_id = account[1]
        assert (
            db.scalar(
                select(func.count())
                .select_from(DataSource)
                .where(DataSource.location_id == location_id)
            )
            == 1
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(Item)
                .where(Item.location_id == location_id)
            )
            == 5
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(Supplier)
                .where(Supplier.location_id == location_id)
            )
            == 5
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(SupplierTerm)
                .where(SupplierTerm.location_id == location_id)
            )
            == 5
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(DemandObservation)
                .where(DemandObservation.location_id == location_id)
            )
            == 600
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(InventoryBatch)
                .where(InventoryBatch.location_id == location_id)
            )
            == 5
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(Inbound)
                .where(
                    Inbound.location_id == location_id,
                    Inbound.status == "confirmed",
                )
            )
            == 1
        )
