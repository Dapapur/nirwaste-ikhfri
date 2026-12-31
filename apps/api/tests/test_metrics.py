import csv
import io
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_agent import _seed_scenario
from test_demand_import import BUNDLE, _upload
from test_inventory import _batch
from test_master_data import (
    PASSWORD,
    _headers,
    _item,
    _source,
    _supplier,
    _term_payload,
)

from api import agent
from api.auth import COOKIE_NAME, digest
from api.database import SessionLocal
from api.models import (
    AnalysisSnapshot,
    ForecastPointRecord,
    ForecastRun,
    Inbound,
    InventoryMovement,
    Membership,
    ProcurementPlan,
    ProcurementPlanLine,
    ProcurementProposal,
    ProposalDecision,
    RiskItemResult,
    RiskReport,
    WasteRecord,
)


def _metric(result: dict, name: str, item_id: str | None = None) -> dict:
    matches = [
        row
        for row in result["metrics"]
        if row["name"] == name and (item_id is None or row.get("item_id") == item_id)
    ]
    assert len(matches) == 1
    return matches[0]


def _seed_proposal_states(plan_id: str, account, monkeypatch) -> datetime:
    from api import metrics_service

    now = datetime(2026, 4, 30, 12, tzinfo=UTC)
    monkeypatch.setattr(metrics_service, "utc_now", lambda: now)
    kinds = ("pending", "approved", "rejected", "expired", "stale")
    decisions = []
    with SessionLocal.begin() as db:
        template = db.get(ProcurementPlan, UUID(plan_id))
        assert template is not None
        template_lines = list(
            db.scalars(
                select(ProcurementPlanLine).where(
                    ProcurementPlanLine.plan_id == template.id
                )
            )
        )
        for status in kinds:
            clone_id = uuid4()
            values = {
                column.key: getattr(template, column.key)
                for column in ProcurementPlan.__table__.columns
                if column.key != "id"
            }
            values["created_at"] = template.created_at - timedelta(seconds=1)
            db.add(ProcurementPlan(id=clone_id, **values))
            db.add_all(
                ProcurementPlanLine(
                    **{
                        column.key: (
                            clone_id
                            if column.key == "plan_id"
                            else getattr(line, column.key)
                        )
                        for column in ProcurementPlanLine.__table__.columns
                    }
                )
                for line in template_lines
            )
            expired_at = now - timedelta(seconds=1)
            if status in {"pending", "stale"}:
                expired_at = now + timedelta(hours=1)
            if status == "expired":
                expired_at = now
            version = 2 if status in {"approved", "rejected"} else 1
            proposal = ProcurementProposal(
                id=uuid4(),
                location_id=account[1],
                plan_id=clone_id,
                snapshot_id=template.snapshot_id,
                risk_report_id=template.risk_report_id,
                created_by=account[0],
                location_revision=(template.snapshot_revision - 1)
                if status == "stale"
                else template.snapshot_revision,
                version=version,
                status=status if status in {"approved", "rejected"} else "pending",
                evidence={"fixture_state": status},
                created_at=now - timedelta(hours=1),
                expires_at=expired_at,
            )
            db.add(proposal)
            if status in {"approved", "rejected"}:
                decisions.append(
                    ProposalDecision(
                        id=uuid4(),
                        proposal_id=proposal.id,
                        location_id=account[1],
                        proposal_version=1,
                        resulting_version=2,
                        action="approve" if status == "approved" else "reject",
                        actor_id=account[0],
                        location_revision=template.snapshot_revision,
                        decided_at=now,
                    )
                )
        db.add_all(decisions)
    return now


def test_metrics_are_location_scoped_read_only_and_match_agent_tool(
    account, monkeypatch
):
    from api import inventory

    class ScenarioDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            value = cls(2026, 12, 13, 12)
            return value.replace(tzinfo=tz) if tz is not None else value

    monkeypatch.setattr(inventory, "datetime", ScenarioDateTime)
    client, location_id, csrf, source_id, items, _batches, batch_ids = _seed_scenario(
        account
    )
    login = client.get("/session").json()
    assert login["memberships"][0]["location_id"] == location_id
    rice_id = items["SYN-RICE"]
    body = {
        "event_id": str(uuid4()),
        "batch_id": batch_ids[0],
        "quantity": "2.000",
        "unit": "kg",
        "reason": "synthetic analytics fixture",
        "occurred_at": datetime(2026, 12, 13, 12, tzinfo=UTC).isoformat(),
        "source_id": source_id,
        "measurement_kind": "simulated",
    }
    recorded = client.post(
        f"/api/v1/locations/{location_id}/waste",
        headers=_headers(csrf),
        json=body,
    )
    assert recorded.status_code == 201, recorded.text
    expiring_batch = _batch(
        client,
        location_id,
        csrf,
        source_id,
        rice_id,
        qty="3.000",
        expiry="2026-12-14",
        received_on="2026-12-12",
    )
    assert expiring_batch.status_code == 201, expiring_batch.text
    supplier = _supplier(client, location_id, csrf, source_id, "SYN-SUPPLIER-017")
    term = client.post(
        f"/api/v1/locations/{location_id}/supplier-terms",
        headers=_headers(csrf),
        json=_term_payload(rice_id, supplier["supplier_id"], source_id),
    )
    assert term.status_code == 201, term.text

    snapshot_response = client.post(
        f"/api/v1/locations/{location_id}/snapshots",
        headers=_headers(csrf),
        json={"as_of": "2026-04-30"},
    )
    assert snapshot_response.status_code == 201, snapshot_response.text
    snapshot_id = snapshot_response.json()["snapshot_id"]
    forecast_response = client.post(
        f"/api/v1/locations/{location_id}/forecasts",
        headers=_headers(csrf),
        json={"snapshot_id": snapshot_id, "item_ids": list(items.values())},
    )
    assert forecast_response.status_code == 201, forecast_response.text
    forecast_id = forecast_response.json()["forecast_id"]
    risk_response = client.post(
        f"/api/v1/locations/{location_id}/risk-reports",
        headers=_headers(csrf),
        json={"snapshot_id": snapshot_id, "forecast_ids": [forecast_id]},
    )
    assert risk_response.status_code == 201, risk_response.text
    risk_id = risk_response.json()["risk_report_id"]
    plan = client.post(
        f"/api/v1/locations/{location_id}/procurement-plans",
        headers=_headers(csrf),
        json={
            "snapshot_id": snapshot_id,
            "risk_report_id": risk_id,
            "forecast_ids": [forecast_id],
            "budget_idr": 500000,
            "item_priority": list(items.values()),
            "order_bounds": {item_id: "100" for item_id in items.values()},
        },
    )
    assert plan.status_code == 201, plan.text
    fixed_now = _seed_proposal_states(plan.json()["plan_id"], account, monkeypatch)

    history = list(
        csv.DictReader(
            (BUNDLE / "historical_demand.csv").open(encoding="utf-8", newline="")
        )
    )
    expected_demand = sum(
        (Decimal(row["quantity"]) for row in history if row["item_id"] == "SYN-RICE"),
        start=Decimal(0),
    )
    before = {}
    with SessionLocal() as db:
        counted_models = {
            "snapshots": AnalysisSnapshot,
            "forecasts": ForecastRun,
            "risk_reports": RiskReport,
            "plans": ProcurementPlan,
            "proposals": ProcurementProposal,
            "decisions": ProposalDecision,
            "inbound": Inbound,
            "movements": InventoryMovement,
            "waste": WasteRecord,
        }
        before = {
            key: db.scalar(
                select(func.count())
                .select_from(model)
                .where(model.location_id == account[1])
            )
            for key, model in counted_models.items()
        }

    params = {
        "from": "2026-01-01",
        "to": "2026-12-13",
        "provenance": "synthetic",
        "item_ids": rice_id,
    }
    response = client.get(f"/api/v1/locations/{location_id}/metrics", params=params)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["operational_cutoff"]["timezone"] == "Asia/Jakarta"
    assert result["operational_cutoff"]["date"] == "2026-12-13"
    demand = _metric(result, "demand.total", rice_id)
    assert demand["value"] == format(expected_demand, "f")
    assert demand["unit"] == "kg"
    assert demand["provenance"]["kind"] == "synthetic"
    assert demand["provenance"]["target_kind"] == "simulated_demand"
    waste = _metric(result, "waste.recorded", rice_id)
    assert Decimal(waste["value"]) == Decimal(2)
    assert waste["provenance"]["measurement_kind"] == "simulated"
    assert "linked discard movements are excluded" in waste["limitations"][0]

    all_metrics = client.get(
        f"/api/v1/locations/{location_id}/metrics",
        params={"from": "2026-01-01", "to": "2026-12-13", "item_ids": rice_id},
    ).json()
    assert Decimal(
        _metric(all_metrics, "inventory.physical", rice_id)["value"]
    ) == Decimal(41)
    assert Decimal(
        _metric(all_metrics, "inventory.usable", rice_id)["value"]
    ) == Decimal(3)
    assert Decimal(
        _metric(all_metrics, "inventory.expired", rice_id)["value"]
    ) == Decimal(38)
    assert Decimal(
        _metric(all_metrics, "inventory.expiring", rice_id)["value"]
    ) == Decimal(3)
    risk_metric = _metric(all_metrics, "risk.projected_expiry", rice_id)
    assert risk_metric["status"] == "available"
    assert risk_metric["provenance"]["risk_report_id"] == risk_id
    forecast_metric = _metric(all_metrics, "forecast.demand", rice_id)
    assert forecast_metric["status"] == "available"
    assert forecast_metric["provenance"]["forecast_id"] == forecast_id
    assert forecast_metric["provenance"]["provisional"] is True
    with SessionLocal() as db:
        forecast_points = list(
            db.scalars(
                select(ForecastPointRecord).where(
                    ForecastPointRecord.forecast_id == UUID(forecast_id),
                    ForecastPointRecord.item_id == UUID(rice_id),
                )
            )
        )
        forecast_run = db.get(ForecastRun, UUID(forecast_id))
        risk_item = db.scalar(
            select(RiskItemResult).where(
                RiskItemResult.risk_report_id == UUID(risk_id),
                RiskItemResult.item_id == UUID(rice_id),
            )
        )
        rice_plan_line = db.scalar(
            select(ProcurementPlanLine).where(
                ProcurementPlanLine.plan_id == UUID(plan.json()["plan_id"]),
                ProcurementPlanLine.item_id == UUID(rice_id),
            )
        )
    assert forecast_points and forecast_run is not None
    expected_forecast_demand = sum(
        (
            Decimal(point.quantity)
            for point in forecast_points
            if forecast_run.cutoff
            < point.period
            <= forecast_run.cutoff + timedelta(days=forecast_run.horizon_days)
        ),
        start=Decimal(0),
    )
    assert Decimal(forecast_metric["value"]) == expected_forecast_demand
    assert risk_item is not None and risk_item.projected_expired_qty is not None
    assert Decimal(risk_metric["value"]) == Decimal(risk_item.projected_expired_qty)
    assert rice_plan_line is not None and rice_plan_line.unit_cost_idr is not None
    plan_metric = _metric(all_metrics, "procurement.estimated_cost_idr", rice_id)
    assert plan_metric["status"] == "available", plan_metric
    assert plan_metric["provenance"]["plan_id"] == plan.json()["plan_id"]
    assert plan_metric["provenance"]["actual_expenditure"] is False
    expected_rice_cost = rice_plan_line.quantity * rice_plan_line.unit_cost_idr
    assert expected_rice_cost == rice_plan_line.cost_idr
    assert plan_metric["value"] == rice_plan_line.cost_idr
    states = {
        status: _metric(all_metrics, f"proposals.{status}")["value"]
        for status in ("pending", "approved", "rejected", "expired", "stale")
    }
    assert states == {
        "pending": 1,
        "approved": 1,
        "rejected": 1,
        "expired": 1,
        "stale": 1,
    }
    assert _metric(all_metrics, "proposals.decisions.approve")["value"] == 1
    assert _metric(all_metrics, "proposals.decisions.reject")["value"] == 1
    assert all(
        row["provenance"].get("as_of") == fixed_now.isoformat()
        for row in all_metrics["metrics"]
        if row["name"].startswith("proposals.")
        and row["provenance"]["kind"] == "derived"
    )

    cookie = client.cookies.get(COOKIE_NAME)
    assert cookie is not None
    with SessionLocal() as db:
        membership = db.scalar(
            select(Membership).where(
                Membership.user_id == account[0], Membership.location_id == account[1]
            )
        )
        assert membership is not None
        arguments = agent.MetricsArgs.model_validate(
            {
                "from": params["from"],
                "to": params["to"],
                "provenance": "synthetic",
                "item_ids": [rice_id],
            }
        )
        tool_result = agent._execute_tool(
            "get_metrics",
            arguments,
            run_id=uuid4(),
            location_id=UUID(location_id),
            membership=membership,
            session_digest=digest(cookie),
            deadline=time.monotonic() + 10,
        )
    assert tool_result.result == result

    with SessionLocal() as db:
        after_metrics = {
            key: db.scalar(
                select(func.count())
                .select_from(model)
                .where(model.location_id == account[1])
            )
            for key, model in counted_models.items()
        }
    assert after_metrics == before

    extra_item = _item(client, location_id, csrf, source_id, "METRICS-STALE-ITEM")
    assert extra_item["item_id"] not in items.values()
    stale = client.get(
        f"/api/v1/locations/{location_id}/metrics",
        params={"from": "2026-01-01", "to": "2026-12-13", "item_ids": rice_id},
    )
    assert stale.status_code == 200
    stale_result = stale.json()
    assert (
        _metric(stale_result, "risk.projected_expiry", rice_id)["status"]
        == "unavailable"
    )
    assert (
        "stale"
        in _metric(stale_result, "risk.projected_expiry", rice_id)["limitations"][0]
    )
    assert _metric(stale_result, "forecast.demand", rice_id)["status"] == "unavailable"
    assert (
        "stale" in _metric(stale_result, "forecast.demand", rice_id)["limitations"][0]
    )
    assert (
        _metric(stale_result, "procurement.estimated_quantity", rice_id)["status"]
        == "unavailable"
    )
    assert (
        "stale"
        in _metric(stale_result, "procurement.estimated_quantity", rice_id)[
            "limitations"
        ][0]
    )

    with SessionLocal() as db:
        db.query(Membership).filter(
            Membership.user_id == account[0], Membership.location_id == account[1]
        ).update({Membership.role: "viewer"})
        db.commit()
    viewer = client.get(f"/api/v1/locations/{location_id}/metrics", params=params)
    assert viewer.status_code == 200
    cross_location = client.get(
        f"/api/v1/locations/{uuid4()}/metrics",
        params={"from": "2026-01-01", "to": "2026-12-13"},
    )
    assert cross_location.status_code == 404
    client.close()


def test_metrics_validate_ranges_and_preserve_empty_as_unavailable(account):
    from api.main import app

    client = TestClient(app, base_url="https://test")
    login = client.post("/session", json={"email": account[2], "password": PASSWORD})
    assert login.status_code == 201
    location_id = login.json()["memberships"][0]["location_id"]
    csrf = client.get("/session").json()["csrf_token"]
    run_id = f"metrics-zero-{uuid4().hex}"
    source = _source(client, location_id, csrf, run_id)
    item = _item(client, location_id, csrf, source["source_id"], "METRICS-NO-HISTORY")
    count_item_response = client.post(
        f"/api/v1/locations/{location_id}/items",
        headers=_headers(csrf),
        json={
            "name": "Count item with zero demand",
            "unit": "count",
            "source_id": source["source_id"],
            "external_id": "METRICS-ZERO-COUNT",
        },
    )
    assert count_item_response.status_code == 201, count_item_response.text
    count_item = count_item_response.json()
    contents = io.StringIO()
    writer = csv.DictWriter(
        contents,
        fieldnames=[
            "record_id",
            "item_id",
            "period",
            "quantity",
            "unit",
            "target_kind",
            "availability_flag",
            "source_id",
        ],
    )
    writer.writeheader()
    writer.writerow(
        {
            "record_id": "METRICS-EXPLICIT-ZERO",
            "item_id": "METRICS-ZERO-COUNT",
            "period": "2026-12-05",
            "quantity": "0.000",
            "unit": "count",
            "target_kind": "simulated_demand",
            "availability_flag": "",
            "source_id": run_id,
        }
    )
    imported = _upload(
        client,
        location_id,
        csrf,
        source["source_id"],
        contents.getvalue().encode(),
        f"metrics-zero-{uuid4().hex}",
    )
    assert imported.status_code == 201, imported.text
    assert imported.json()["inserted_count"] == 1
    empty = client.get(
        f"/api/v1/locations/{location_id}/metrics",
        params=[
            ("from", "2026-12-01"),
            ("to", "2026-12-13"),
            ("item_ids", item["item_id"]),
            ("item_ids", count_item["item_id"]),
        ],
    )
    assert empty.status_code == 200
    empty_metrics = empty.json()
    proposal_metrics = {
        row["name"]: row
        for row in empty_metrics["metrics"]
        if row["name"].startswith("proposals.")
    }
    assert set(proposal_metrics) == {
        "proposals.pending",
        "proposals.approved",
        "proposals.rejected",
        "proposals.expired",
        "proposals.stale",
        "proposals.decisions.approve",
        "proposals.decisions.reject",
    }
    assert all(row["value"] == 0 for row in proposal_metrics.values())
    assert all(row["status"] == "available" for row in proposal_metrics.values())
    assert (
        proposal_metrics["proposals.decisions.approve"]["provenance"]["kind"]
        == "observed"
    )
    demand = _metric(empty_metrics, "demand.total", item["item_id"])
    assert demand["value"] is None and demand["status"] == "unavailable"
    zero_demand = _metric(empty_metrics, "demand.total", count_item["item_id"])
    assert zero_demand["value"] == "0" and zero_demand["status"] == "available"
    assert zero_demand["unit"] == "count"
    assert _metric(empty_metrics, "waste.recorded", item["item_id"])["value"] == "0"
    assert _metric(empty_metrics, "inventory.physical", item["item_id"])["value"] == "0"
    assert (
        _metric(empty_metrics, "inventory.physical", count_item["item_id"])["unit"]
        == "count"
    )
    invalid = client.get(
        f"/api/v1/locations/{location_id}/metrics",
        params={"from": "2026-12-14", "to": "2026-12-13"},
    )
    assert invalid.status_code == 422
    too_wide = client.get(
        f"/api/v1/locations/{location_id}/metrics",
        params={"from": "2025-01-01", "to": "2026-12-13"},
    )
    assert too_wide.status_code == 422
    client.close()
