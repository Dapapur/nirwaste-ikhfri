import csv
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from test_demand_import import BUNDLE
from test_master_data import _headers
from test_snapshots_forecasts import AS_OF, _seed_scenario

from api.database import SessionLocal
from api.models import (
    AnalysisSnapshot,
    DemandImport,
    DemandObservation,
    ForecastPointRecord,
    ForecastRun,
    IdempotencyRecord,
    InventoryMovement,
    Location,
    Membership,
    RiskBatchResult,
    RiskItemResult,
    RiskReport,
)


def _snapshot_and_forecast(account):
    client, location, csrf, source_id, items, _batches, _batch_ids = _seed_scenario(
        account
    )
    snapshot_response = client.post(
        f"/api/v1/locations/{location}/snapshots",
        headers=_headers(csrf, "nw013-snapshot"),
        json={"as_of": AS_OF.isoformat()},
    )
    assert snapshot_response.status_code == 201, snapshot_response.text
    snapshot = snapshot_response.json()
    forecast_response = client.post(
        f"/api/v1/locations/{location}/forecasts",
        headers=_headers(csrf, "nw013-forecast"),
        json={"snapshot_id": snapshot["snapshot_id"], "item_ids": list(items.values())},
    )
    assert forecast_response.status_code == 201, forecast_response.text
    return client, location, csrf, source_id, items, snapshot, forecast_response.json()


@pytest.fixture
def other_location(account):
    with SessionLocal.begin() as db:
        location = Location(name=f"other-{uuid4().hex}")
        db.add(location)
        db.flush()
        db.add(Membership(user_id=account[0], location_id=location.id, role="viewer"))
        location_id = location.id
        public_id = str(location.public_id)
    try:
        yield public_id
    finally:
        with SessionLocal.begin() as db:
            db.query(Membership).filter(Membership.location_id == location_id).delete()
            db.query(Location).filter(Location.id == location_id).delete()


def test_seed42_risk_report_persists_all_items_and_replays_immutably(account):
    client, location, csrf, source_id, item_ids, snapshot, forecast = (
        _snapshot_and_forecast(account)
    )
    # A later actual observation must not alter a report based on the frozen snapshot/run.
    with SessionLocal.begin() as db:
        demand_import = db.scalar(
            select(DemandImport).where(DemandImport.location_id == account[1])
        )
        assert demand_import is not None
        db.add(
            DemandObservation(
                location_id=account[1],
                item_id=next(iter(item_ids.values())),
                period=AS_OF,
                granularity="day",
                quantity=Decimal(9999),
                unit="kg",
                target_kind="simulated_demand",
                availability_flag=None,
                source_id=UUID(source_id),
                source_record_id="future-evaluation-must-not-leak",
                import_id=demand_import.id,
            )
        )
    with SessionLocal() as db:
        revision_before = db.scalar(
            select(AnalysisSnapshot.revision).where(
                AnalysisSnapshot.id == snapshot["snapshot_id"]
            )
        )
        movements_before = db.scalar(
            select(func.count())
            .select_from(InventoryMovement)
            .where(InventoryMovement.location_id == account[1])
        )
    payload = {
        "snapshot_id": snapshot["snapshot_id"],
        "forecast_ids": [forecast["forecast_id"]],
    }
    url = f"/api/v1/locations/{location}/risk-reports"
    key = "nw013-seed42-report"
    created = client.post(url, headers=_headers(csrf, key), json=payload)
    assert created.status_code == 201, created.text
    report = created.json()
    assert report["snapshot_id"] == snapshot["snapshot_id"]
    assert report["location_revision"] == snapshot["revision"]
    assert report["cutoff"] == "2026-05-01"
    assert report["horizon_days"] == 7
    assert report["algorithm_version"] == "daily-fefo-v1"
    assert report["forecasts"] == [
        {
            "forecast_id": forecast["forecast_id"],
            "model": "last_observation_naive",
            "model_version": "baseline-v1",
            "provisional": True,
            "status": "available",
            "source_ids": forecast["source_ids"],
        }
    ]
    assert len(report["items"]) == 5
    assert sum(len(row["daily"]) for row in report["items"]) == 35
    assert sum(len(row["batches"]) for row in report["items"]) == 10
    assert all(row["target_kind"] == "simulated_demand" for row in report["items"])
    assert all(len(row["batches"]) == 2 for row in report["items"])
    history_last: dict[str, str] = {}
    with (BUNDLE / "historical_demand.csv").open(encoding="utf-8", newline="") as file:
        for source_row in csv.DictReader(file):
            history_last[source_row["item_id"]] = source_row["quantity"]
    opening_by_item: dict[str, Decimal] = {}
    with (BUNDLE / "initial_batches.csv").open(encoding="utf-8", newline="") as file:
        for source_row in csv.DictReader(file):
            opening_by_item[source_row["item_id"]] = opening_by_item.get(
                source_row["item_id"], Decimal(0)
            ) + Decimal(source_row["opening_qty"])
    external_ids = {value: key for key, value in item_ids.items()}
    for row in report["items"]:
        external_id = external_ids[row["item_id"]]
        expected_demand = Decimal(history_last[external_id]) * 7
        assert Decimal(row["demand_qty"]) == expected_demand
        assert Decimal(row["fulfilled_qty"]) == Decimal(0)
        assert Decimal(row["unmet_qty"]) == expected_demand
        assert Decimal(row["projected_expired_qty"]) == Decimal(0)
        assert Decimal(row["ending_physical_qty"]) == opening_by_item[external_id]
        assert Decimal(row["ending_usable_qty"]) == Decimal(0)
        assert Decimal(row["starting_physical_qty"]) + Decimal(
            row["projected_inbound_qty"]
        ) == (
            Decimal(row["fulfilled_qty"])
            + Decimal(row["projected_expired_qty"])
            + Decimal(row["ending_physical_qty"])
        )
        assert {batch["status"] for batch in row["batches"]} == {"already_expired"}

    retrieved = client.get(
        f"/api/v1/locations/{location}/risk-reports/{report['risk_report_id']}"
    )
    assert retrieved.status_code == 200
    assert retrieved.json() == report
    replay = client.post(url, headers=_headers(csrf, key), json=payload)
    assert replay.status_code == 201
    assert replay.headers["Idempotency-Replayed"] == "true"
    assert replay.json() == report
    conflict = client.post(
        url,
        headers=_headers(csrf, key),
        json={"snapshot_id": str(uuid4()), "forecast_ids": payload["forecast_ids"]},
    )
    assert conflict.status_code == 409
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(RiskReport)
                .where(RiskReport.location_id == account[1])
            )
            == 1
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(RiskItemResult)
                .where(RiskItemResult.risk_report_id == report["risk_report_id"])
            )
            == 5
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(RiskBatchResult)
                .where(RiskBatchResult.risk_report_id == report["risk_report_id"])
            )
            == 10
        )
        assert (
            db.scalar(
                select(AnalysisSnapshot.revision).where(
                    AnalysisSnapshot.id == snapshot["snapshot_id"]
                )
            )
            == revision_before
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(InventoryMovement)
                .where(InventoryMovement.location_id == account[1])
            )
            == movements_before
        )

    # New live stock after analysis cannot change an immutable stored report.
    from test_inventory import _batch

    changed_stock = _batch(
        client,
        location,
        csrf,
        source_id,
        item_ids["SYN-RICE"],
        qty="2.000",
        expiry="2026-05-10",
        external_id="NW013-LATER-BATCH",
        received_on="2026-05-01",
    )
    assert changed_stock.status_code == 201, changed_stock.text
    after_stock_change = client.get(
        f"/api/v1/locations/{location}/risk-reports/{report['risk_report_id']}"
    )
    assert after_stock_change.status_code == 200
    assert after_stock_change.json() == report

    # Demand evaluation rows are not in the historical snapshot or persisted report.
    assert max(day["period"] for item in report["items"] for day in item["daily"]) == (
        "2026-05-07"
    )
    # Original evaluation partition remains intact and is not sent to risk.
    with (BUNDLE / "evaluation_demand.csv").open(encoding="utf-8", newline="") as file:
        assert len(list(csv.DictReader(file))) == 300


def test_risk_report_requires_operator_csrf_and_location_scope(account, other_location):
    client, location, csrf, _source_id, _items, snapshot, forecast = (
        _snapshot_and_forecast(account)
    )
    url = f"/api/v1/locations/{location}/risk-reports"
    payload = {
        "snapshot_id": snapshot["snapshot_id"],
        "forecast_ids": [forecast["forecast_id"]],
    }
    missing_csrf = client.post(
        url, json=payload, headers={"Idempotency-Key": uuid4().hex}
    )
    assert missing_csrf.status_code == 403

    with SessionLocal.begin() as db:
        membership = db.scalar(
            select(Membership).where(
                Membership.user_id == account[0], Membership.location_id == account[1]
            )
        )
        assert membership is not None
        membership.role = "viewer"
    try:
        denied = client.post(url, headers=_headers(csrf), json=payload)
        assert denied.status_code == 403
        # A viewer may retrieve a report created by an operator.
        with SessionLocal.begin() as db:
            membership = db.scalar(
                select(Membership).where(
                    Membership.user_id == account[0],
                    Membership.location_id == account[1],
                )
            )
            assert membership is not None
            membership.role = "operator"
        created = client.post(
            url,
            headers=_headers(csrf, "nw013-authorized-report"),
            json=payload,
        )
        assert created.status_code == 201
        with SessionLocal.begin() as db:
            membership = db.scalar(
                select(Membership).where(
                    Membership.user_id == account[0],
                    Membership.location_id == account[1],
                )
            )
            assert membership is not None
            membership.role = "viewer"
        allowed = client.get(
            f"/api/v1/locations/{location}/risk-reports/{created.json()['risk_report_id']}"
        )
        assert allowed.status_code == 200
        concealed = client.get(
            f"/api/v1/locations/{other_location}/risk-reports/{created.json()['risk_report_id']}"
        )
        assert concealed.status_code == 404
    finally:
        with SessionLocal.begin() as db:
            membership = db.scalar(
                select(Membership).where(
                    Membership.user_id == account[0],
                    Membership.location_id == account[1],
                )
            )
            if membership is not None:
                membership.role = "operator"


def test_forecast_contract_failure_rolls_back_report_and_idempotency(account):
    client, location, csrf, _source_id, _items, snapshot, forecast = (
        _snapshot_and_forecast(account)
    )
    with SessionLocal.begin() as db:
        run = db.get(ForecastRun, forecast["forecast_id"])
        assert run is not None
        corrupted = [dict(row) for row in run.item_results]
        corrupted[0]["target_kind"] = "consumption"
        run.item_results = corrupted
    key = "nw013-invalid-contract"
    response = client.post(
        f"/api/v1/locations/{location}/risk-reports",
        headers=_headers(csrf, key),
        json={
            "snapshot_id": snapshot["snapshot_id"],
            "forecast_ids": [forecast["forecast_id"]],
        },
    )
    assert response.status_code == 422
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(RiskReport)
                .where(RiskReport.location_id == account[1])
            )
            == 0
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(IdempotencyRecord)
                .where(
                    IdempotencyRecord.location_id == account[1],
                    IdempotencyRecord.route.endswith("/risk-reports"),
                    IdempotencyRecord.key == key,
                )
            )
            == 0
        )


def test_report_storage_preserves_forecast_decimal_precision(account):
    client, location, csrf, _source_id, _items, snapshot, forecast = (
        _snapshot_and_forecast(account)
    )
    exact = Decimal("123456789012345.123456789012345678")
    with SessionLocal.begin() as db:
        for point in db.scalars(
            select(ForecastPointRecord).where(
                ForecastPointRecord.forecast_id == forecast["forecast_id"]
            )
        ):
            point.quantity = exact
    created = client.post(
        f"/api/v1/locations/{location}/risk-reports",
        headers=_headers(csrf, "nw013-decimal-report"),
        json={
            "snapshot_id": snapshot["snapshot_id"],
            "forecast_ids": [forecast["forecast_id"]],
        },
    )
    assert created.status_code == 201, created.text
    report_id = created.json()["risk_report_id"]
    assert created.json()["items"][0]["daily"][0]["demand_qty"] == str(exact)
    retrieved = client.get(f"/api/v1/locations/{location}/risk-reports/{report_id}")
    assert retrieved.json()["items"][0]["daily"][0]["demand_qty"] == str(exact)
