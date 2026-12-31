import csv
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from api.database import SessionLocal
from api.models import (
    Inbound,
    InventoryBatch,
    InventoryMovement,
    Membership,
    ProcurementPlan,
)
from api.procurement import ItemSearchInput, select_candidate
from api.risk_engine import (
    ForecastItemInput,
    ForecastPointInput,
    LotInput,
    project_risk,
)

BUNDLE = Path(__file__).parents[3] / "data/processed/synthetic/seed-42-v1"


def _search() -> ItemSearchInput:
    item_id = uuid4()
    term_id = uuid4()
    return ItemSearchInput(
        item_id=item_id,
        forecast=ForecastItemInput(
            item_id=item_id,
            status="available",
            unit="kg",
            target_kind="simulated_demand",
            granularity="day",
            points=(
                ForecastPointInput(
                    date(2026, 1, 1), Decimal(3), "kg", "simulated_demand", "day"
                ),
                ForecastPointInput(
                    date(2026, 1, 2), Decimal(4), "kg", "simulated_demand", "day"
                ),
            ),
        ),
        lots=(),
        term_id=term_id,
        supplier_id=uuid4(),
        source_id=uuid4(),
        pack_qty=Decimal(2),
        min_order_qty=Decimal(2),
        lead_days=1,
        shelf_life_days=3,
        unit_cost_idr=10_000,
        max_order_qty=Decimal(4),
        safety_target=Decimal(0),
    )


def test_worked_oracle_selects_four_kg_and_reports_unavoidable_day_zero_shortage():
    result = select_candidate(
        item=_search(), cutoff=date(2026, 1, 1), horizon_days=2, budget_idr=40_000
    )
    assert result is not None
    assert result.quantity == Decimal(4)
    assert result.cost_idr == 40_000
    assert result.unmet == Decimal(3)
    assert result.arrival_on == date(2026, 1, 2)
    assert result.expiry_on == date(2026, 1, 5)


def test_worked_oracle_respects_budget_and_selects_two_kg():
    result = select_candidate(
        item=_search(), cutoff=date(2026, 1, 1), horizon_days=2, budget_idr=20_000
    )
    assert result is not None
    assert result.quantity == Decimal(2)
    assert result.cost_idr == 20_000
    assert result.unmet == Decimal(5)


def test_zero_budget_and_missing_supplier_term_produce_no_order():
    item = _search()
    zero = select_candidate(
        item=item, cutoff=date(2026, 1, 1), horizon_days=2, budget_idr=0
    )
    assert zero is not None
    assert zero.quantity == Decimal(0)
    assert zero.cost_idr == 0
    assert zero.unmet == Decimal(7)
    assert (
        select_candidate(
            item=replace(item, term_id=None),
            cutoff=date(2026, 1, 1),
            horizon_days=2,
            budget_idr=40_000,
        )
        is None
    )
    assert (
        select_candidate(
            item=replace(item, forecast=replace(item.forecast, status="unavailable")),
            cutoff=date(2026, 1, 1),
            horizon_days=2,
            budget_idr=40_000,
        )
        is None
    )


def test_confirmed_inbound_is_available_on_arrival_and_respects_expiry():
    item = _search()
    forecast = replace(
        item.forecast,
        points=tuple(
            ForecastPointInput(
                date(2026, 1, day),
                Decimal(2) if day == 2 else Decimal(0),
                "kg",
                "simulated_demand",
                "day",
            )
            for day in range(1, 4)
        ),
    )
    inbound = LotInput(
        item_id=item.item_id,
        unit="kg",
        source_id=uuid4(),
        quantity=Decimal(2),
        expiry_on=date(2026, 1, 4),
        eligibility="eligible",
        identity=uuid4(),
        arrival_on=date(2026, 1, 2),
        entity_kind="inbound",
    )
    projection = project_risk(
        cutoff=date(2026, 1, 1),
        horizon_days=3,
        forecasts=(forecast,),
        lots=(inbound,),
    )
    assert projection.items[0].projected_inbound_qty == Decimal(2)
    assert projection.items[0].fulfilled_qty == Decimal(2)
    assert projection.items[0].unmet_qty == Decimal(0)


def test_optimizer_credits_confirmed_inbound_without_double_counting_it():
    item = _search()
    inbound = LotInput(
        item_id=item.item_id,
        unit="kg",
        source_id=uuid4(),
        quantity=Decimal(2),
        expiry_on=date(2026, 1, 5),
        eligibility="eligible",
        identity=uuid4(),
        arrival_on=date(2026, 1, 1),
        entity_kind="inbound",
    )
    result = select_candidate(
        item=replace(item, lots=(inbound,)),
        cutoff=date(2026, 1, 1),
        horizon_days=2,
        budget_idr=40_000,
    )
    assert result is not None
    assert result.quantity == Decimal(4)
    assert result.cost_idr == 40_000
    assert result.unmet == Decimal(1)


def test_expired_and_blocked_stock_never_reduce_projected_unmet_demand():
    item = _search()
    expired = LotInput(
        item_id=item.item_id,
        unit="kg",
        source_id=uuid4(),
        quantity=Decimal(5),
        expiry_on=date(2025, 12, 31),
        eligibility="eligible",
        identity=uuid4(),
        received_on=date(2025, 12, 1),
    )
    blocked = LotInput(
        item_id=item.item_id,
        unit="kg",
        source_id=uuid4(),
        quantity=Decimal(5),
        expiry_on=date(2026, 1, 5),
        eligibility="blocked",
        identity=uuid4(),
        received_on=date(2025, 12, 1),
    )
    projection = project_risk(
        cutoff=date(2026, 1, 1),
        horizon_days=2,
        forecasts=(item.forecast,),
        lots=(expired, blocked),
    )
    assert projection.items[0].starting_physical_qty == Decimal(10)
    assert projection.items[0].starting_usable_qty == Decimal(0)
    assert projection.items[0].fulfilled_qty == Decimal(0)
    assert projection.items[0].unmet_qty == Decimal(7)


def test_search_rejects_uncovered_lead_time_and_oversized_candidate_space():
    item = _search()
    assert (
        select_candidate(
            item=replace(item, lead_days=2),
            cutoff=date(2026, 1, 1),
            horizon_days=2,
            budget_idr=40_000,
        )
        is None
    )
    with pytest.raises(ValueError, match="search limit"):
        select_candidate(
            item=replace(item, max_order_qty=Decimal(2002)),
            cutoff=date(2026, 1, 1),
            horizon_days=2,
            budget_idr=40_000,
        )


def test_expiry_tradeoff_projects_candidate_waste_without_mutating_live_stock():
    item = _search()
    forecast = replace(
        item.forecast,
        points=tuple(
            ForecastPointInput(
                date(2026, 1, day),
                Decimal(3) if day == 3 else Decimal(0),
                "kg",
                "simulated_demand",
                "day",
            )
            for day in range(1, 5)
        ),
    )
    result = select_candidate(
        item=replace(item, forecast=forecast, shelf_life_days=2),
        cutoff=date(2026, 1, 1),
        horizon_days=4,
        budget_idr=40_000,
    )
    assert result is not None
    assert result.quantity == Decimal(4)
    assert result.unmet == Decimal(0)
    assert result.expiry_waste == Decimal(1)
    assert result.ending_stock == Decimal(0)


def test_seed42_persisted_plan_is_provisional_idempotent_and_read_only(account):
    from test_master_data import _headers, _supplier
    from test_snapshots_forecasts import AS_OF, _seed_scenario

    client, location, csrf, source_id, items, _batches, _batch_ids = _seed_scenario(
        account
    )
    with (BUNDLE / "supplier_terms.csv").open(
        encoding="utf-8", newline=""
    ) as source_file:
        supplier_terms = list(csv.DictReader(source_file))
    supplier_ids: dict[str, str] = {}
    for row in supplier_terms:
        supplier_id = supplier_ids.get(row["supplier_id"])
        if supplier_id is None:
            supplier = _supplier(client, location, csrf, source_id, row["supplier_id"])
            supplier_id = supplier["supplier_id"]
            supplier_ids[row["supplier_id"]] = supplier_id
        term = client.post(
            f"/api/v1/locations/{location}/supplier-terms",
            headers=_headers(csrf),
            json={
                "item_id": items[row["item_id"]],
                "supplier_id": supplier_id,
                "lead_days": int(row["lead_days"]),
                "pack_qty": row["pack_qty"],
                "min_order_qty": row["min_order_qty"],
                "shelf_life_days": int(row["shelf_life_days"]),
                "unit_cost": int(row["unit_cost_idr"]),
                "source_id": source_id,
            },
        )
        assert term.status_code == 201, term.text
    snapshot_response = client.post(
        f"/api/v1/locations/{location}/snapshots",
        headers=_headers(csrf),
        json={"as_of": AS_OF.isoformat()},
    )
    assert snapshot_response.status_code == 201, snapshot_response.text
    snapshot = snapshot_response.json()
    forecast_response = client.post(
        f"/api/v1/locations/{location}/forecasts",
        headers=_headers(csrf),
        json={"snapshot_id": snapshot["snapshot_id"], "item_ids": list(items.values())},
    )
    assert forecast_response.status_code == 201, forecast_response.text
    forecast = forecast_response.json()
    risk_response = client.post(
        f"/api/v1/locations/{location}/risk-reports",
        headers=_headers(csrf),
        json={
            "snapshot_id": snapshot["snapshot_id"],
            "forecast_ids": [forecast["forecast_id"]],
        },
    )
    assert risk_response.status_code == 201, risk_response.text
    risk = risk_response.json()
    priority_codes = [
        "SYN-RICE",
        "SYN-CHICKEN",
        "SYN-VEGETABLES",
        "SYN-EGGS",
        "SYN-MILK",
    ]
    priority = [items[code] for code in priority_codes]
    payload = {
        "snapshot_id": snapshot["snapshot_id"],
        "risk_report_id": risk["risk_report_id"],
        "forecast_ids": [forecast["forecast_id"]],
        "budget_idr": 500_000,
        "item_priority": priority,
        "safety_stock_targets": {item_id: "0" for item_id in priority},
        "order_bounds": {item_id: "20" for item_id in priority},
    }
    url = f"/api/v1/locations/{location}/procurement-plans"
    missing_csrf = client.post(
        url,
        headers={"Idempotency-Key": "nw014-missing-csrf"},
        json=payload,
    )
    assert missing_csrf.status_code == 403
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ProcurementPlan)
                .where(ProcurementPlan.location_id == account[1])
            )
            == 0
        )
    oversized = {
        **payload,
        "order_bounds": {
            **payload["order_bounds"],
            items["SYN-CHICKEN"]: "2002",
        },
    }
    rejected = client.post(
        url,
        headers=_headers(csrf, "nw014-too-many-candidates"),
        json=oversized,
    )
    assert rejected.status_code == 422
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(ProcurementPlan)
                .where(ProcurementPlan.location_id == account[1])
            )
            == 0
        )
    with SessionLocal() as db:
        movement_count = db.scalar(
            select(func.count())
            .select_from(InventoryMovement)
            .where(InventoryMovement.location_id == account[1])
        )
        batch_count = db.scalar(
            select(func.count())
            .select_from(InventoryBatch)
            .where(InventoryBatch.location_id == account[1])
        )
        inbound_count = db.scalar(
            select(func.count())
            .select_from(Inbound)
            .where(Inbound.location_id == account[1])
        )
    created = client.post(
        url, headers=_headers(csrf, "nw014-seed42-plan"), json=payload
    )
    assert created.status_code == 201, created.text
    plan = created.json()
    assert plan["budget_idr"] == 500_000
    assert plan["item_priority"] == priority
    assert plan["algorithm_version"] == "bounded-fefo-v1"
    assert len(plan["lines"]) == 5
    assert all(line["provisional"] is True for line in plan["lines"])
    assert [line["item_id"] for line in plan["lines"]] == priority
    for line in plan["lines"]:
        quantity = Decimal(line["quantity"])
        assert quantity <= Decimal(line["max_order_qty"])
        if quantity:
            assert quantity >= Decimal(line["min_order_qty"])
            assert quantity % Decimal(line["pack_qty"]) == Decimal(0)
            assert quantity * line["unit_cost_idr"] == line["cost_idr"]
    assert sum(line["cost_idr"] for line in plan["lines"]) <= 500_000
    assert plan["remaining_budget_idr"] == 500_000 - sum(
        line["cost_idr"] for line in plan["lines"]
    )
    replay = client.post(url, headers=_headers(csrf, "nw014-seed42-plan"), json=payload)
    assert replay.status_code == 201
    assert replay.json() == plan
    retrieved = client.get(f"{url}/{plan['plan_id']}")
    assert retrieved.status_code == 200
    assert retrieved.json() == plan
    conflicting = {**payload, "budget_idr": 499_999}
    conflict_response = client.post(
        url, headers=_headers(csrf, "nw014-seed42-plan"), json=conflicting
    )
    assert conflict_response.status_code == 409
    inactive = client.patch(
        f"/api/v1/locations/{location}/suppliers/{supplier_ids['SYN-SUPPLIER-005']}",
        headers=_headers(csrf),
        json={"active": False},
    )
    assert inactive.status_code == 200, inactive.text
    later_snapshot_response = client.post(
        f"/api/v1/locations/{location}/snapshots",
        headers=_headers(csrf),
        json={"as_of": AS_OF.isoformat()},
    )
    assert later_snapshot_response.status_code == 201, later_snapshot_response.text
    later_snapshot = later_snapshot_response.json()
    later_forecast_response = client.post(
        f"/api/v1/locations/{location}/forecasts",
        headers=_headers(csrf),
        json={
            "snapshot_id": later_snapshot["snapshot_id"],
            "item_ids": list(items.values()),
        },
    )
    assert later_forecast_response.status_code == 201, later_forecast_response.text
    later_forecast = later_forecast_response.json()
    later_risk_response = client.post(
        f"/api/v1/locations/{location}/risk-reports",
        headers=_headers(csrf),
        json={
            "snapshot_id": later_snapshot["snapshot_id"],
            "forecast_ids": [later_forecast["forecast_id"]],
        },
    )
    assert later_risk_response.status_code == 201, later_risk_response.text
    later_plan = client.post(
        url,
        headers=_headers(csrf, "nw014-inactive-supplier"),
        json={
            **payload,
            "snapshot_id": later_snapshot["snapshot_id"],
            "risk_report_id": later_risk_response.json()["risk_report_id"],
            "forecast_ids": [later_forecast["forecast_id"]],
        },
    )
    assert later_plan.status_code == 201, later_plan.text
    milk = next(
        row for row in later_plan.json()["lines"] if row["item_id"] == items["SYN-MILK"]
    )
    assert milk["status"] == "unavailable"
    assert milk["supplier_term_id"] is None
    with SessionLocal.begin() as db:
        membership = db.scalar(
            select(Membership).where(
                Membership.user_id == account[0], Membership.location_id == account[1]
            )
        )
        assert membership is not None
        membership.role = "viewer"
    denied_write = client.post(
        url, headers=_headers(csrf, "nw014-viewer-write"), json=payload
    )
    assert denied_write.status_code == 403
    assert client.get(f"{url}/{plan['plan_id']}").status_code == 200
    assert (
        client.get(
            f"/api/v1/locations/{uuid4()}/procurement-plans/{plan['plan_id']}"
        ).status_code
        == 404
    )
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(InventoryMovement)
                .where(InventoryMovement.location_id == account[1])
            )
            == movement_count
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(InventoryBatch)
                .where(InventoryBatch.location_id == account[1])
            )
            == batch_count
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(Inbound)
                .where(Inbound.location_id == account[1])
            )
            == inbound_count
        )
