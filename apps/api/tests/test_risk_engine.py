from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from api.risk_engine import (
    ForecastItemInput,
    ForecastPointInput,
    LotInput,
    project_risk,
)

ITEM = UUID("00000000-0000-0000-0000-000000000001")
SOURCE = UUID("00000000-0000-0000-0000-000000000002")
DAY0 = date(2026, 1, 1)


def _forecast(
    values: list[str], *, cutoff: date = DAY0, status: str = "available"
) -> ForecastItemInput:
    return ForecastItemInput(
        ITEM,
        status,
        "kg",
        "simulated_demand",
        "day",
        tuple(
            ForecastPointInput(
                cutoff + timedelta(days=index),
                Decimal(value),
                "kg",
                "simulated_demand",
                "day",
            )
            for index, value in enumerate(values)
        ),
    )


def _batch(
    qty: str,
    expiry: int | None,
    *,
    received: int = -1,
    eligibility: str = "eligible",
    batch_id: UUID | None = None,
) -> LotInput:
    return LotInput(
        ITEM,
        "kg",
        SOURCE,
        Decimal(qty),
        DAY0 + timedelta(days=expiry) if expiry is not None else None,
        eligibility,
        batch_id or uuid4(),
        received_on=DAY0 + timedelta(days=received),
    )


def test_independent_fefo_oracle_and_mass_balance() -> None:
    batch_a = _batch("5", 1, batch_id=UUID(int=10))
    batch_b = _batch("10", 4, batch_id=UUID(int=20))
    result = project_risk(
        cutoff=DAY0,
        horizon_days=4,
        forecasts=(_forecast(["3", "4", "6", "0"]),),
        lots=(batch_a, batch_b),
    )

    item = result.items[0]
    assert item.projected_expired_qty is not None
    assert item.fulfilled_qty is not None
    assert item.unmet_qty is not None
    assert item.ending_physical_qty is not None
    assert item.projected_expired_qty == Decimal(2)
    assert item.fulfilled_qty == Decimal(13)
    assert item.unmet_qty == Decimal(0)
    assert item.ending_physical_qty == Decimal(0)
    assert sum((row.demand_qty for row in result.days), Decimal(0)) == Decimal(13)
    assert sum((row.fulfilled_qty for row in result.days), Decimal(0)) == Decimal(13)
    assert item.starting_physical_qty == (
        item.fulfilled_qty + item.projected_expired_qty + item.ending_physical_qty
    )
    projections = {row.lot.identity: row for row in result.lots}
    assert projections[batch_a.identity].fulfilled_qty == Decimal(3)
    assert projections[batch_a.identity].projected_expired_qty == Decimal(2)
    assert projections[batch_b.identity].fulfilled_qty == Decimal(10)


def test_fefo_tie_breaks_by_receipt_date_then_batch_uuid() -> None:
    oldest = _batch("2", 3, received=-2, batch_id=UUID(int=3))
    later = _batch("2", 3, received=-1, batch_id=UUID(int=1))
    result = project_risk(
        cutoff=DAY0,
        horizon_days=1,
        forecasts=(_forecast(["1"]),),
        lots=(later, oldest),
    )
    allocation = {row.lot.identity: row.fulfilled_qty for row in result.lots}
    assert allocation[oldest.identity] == Decimal(1)
    assert allocation[later.identity] == Decimal(0)

    same_date_a = _batch("2", 3, received=-1, batch_id=UUID(int=1))
    same_date_b = _batch("2", 3, received=-1, batch_id=UUID(int=2))
    tied = project_risk(
        cutoff=DAY0,
        horizon_days=1,
        forecasts=(_forecast(["1"]),),
        lots=(same_date_b, same_date_a),
    )
    tied_allocation = {row.lot.identity: row.fulfilled_qty for row in tied.lots}
    assert tied_allocation[same_date_a.identity] == Decimal(1)
    assert tied_allocation[same_date_b.identity] == Decimal(0)


def test_expiry_boundary_expired_and_beyond_horizon_are_distinct() -> None:
    already = _batch("4", 0, batch_id=UUID(int=1))
    on_last_day = _batch("3", 2, batch_id=UUID(int=2))
    beyond = _batch("5", 3, batch_id=UUID(int=3))
    result = project_risk(
        cutoff=DAY0,
        horizon_days=3,
        forecasts=(_forecast(["0", "0", "0"]),),
        lots=(already, on_last_day, beyond),
    )
    projections = {row.lot.identity: row for row in result.lots}
    assert projections[already.identity].status == "already_expired"
    assert projections[already.identity].projected_expired_qty == Decimal(0)
    assert projections[on_last_day.identity].projected_expired_qty == Decimal(3)
    assert projections[beyond.identity].status == "outside_horizon"
    assert projections[beyond.identity].projected_expired_qty == Decimal(0)


def test_blocked_unknown_expiry_and_unknown_eligibility_are_not_consumed() -> None:
    blocked = _batch("2", 1, eligibility="blocked", batch_id=UUID(int=1))
    unknown_expiry = _batch("3", None, batch_id=UUID(int=2))
    unknown_eligibility = _batch("4", 1, eligibility="unknown", batch_id=UUID(int=3))
    result = project_risk(
        cutoff=DAY0,
        horizon_days=2,
        forecasts=(_forecast(["10", "0"]),),
        lots=(blocked, unknown_expiry, unknown_eligibility),
    )
    item = result.items[0]
    assert item.fulfilled_qty == Decimal(0)
    assert item.unmet_qty == Decimal(10)
    projections = {row.lot.identity: row for row in result.lots}
    assert projections[blocked.identity].projected_expired_qty == Decimal(2)
    assert projections[unknown_expiry.identity].status == "unknown"
    assert projections[unknown_expiry.identity].ending_usable_qty == Decimal(0)
    assert projections[unknown_eligibility.identity].status == "unknown"


def test_confirmed_inbound_arrives_before_same_day_demand() -> None:
    inbound_id = UUID(int=99)
    inbound = LotInput(
        ITEM,
        "kg",
        SOURCE,
        Decimal("5.125"),
        DAY0 + timedelta(days=3),
        "eligible",
        inbound_id,
        arrival_on=DAY0 + timedelta(days=1),
        entity_kind="inbound",
    )
    result = project_risk(
        cutoff=DAY0,
        horizon_days=2,
        forecasts=(_forecast(["2", "3"]),),
        lots=(inbound,),
    )
    assert result.days[0].fulfilled_qty == Decimal(0)
    assert result.days[0].unmet_qty == Decimal(2)
    assert result.days[1].fulfilled_qty == Decimal(3)
    assert result.items[0].projected_inbound_qty == Decimal("5.125")
    assert result.items[0].ending_physical_qty == Decimal("2.125")


def test_inbound_expiring_on_arrival_is_not_usable_that_day() -> None:
    inbound = LotInput(
        ITEM,
        "kg",
        SOURCE,
        Decimal(5),
        DAY0 + timedelta(days=1),
        "eligible",
        UUID(int=100),
        arrival_on=DAY0 + timedelta(days=1),
        entity_kind="inbound",
    )
    result = project_risk(
        cutoff=DAY0,
        horizon_days=2,
        forecasts=(_forecast(["0", "3"]),),
        lots=(inbound,),
    )
    assert result.days[1].fulfilled_qty == Decimal(0)
    assert result.days[1].unmet_qty == Decimal(3)
    assert result.items[0].projected_expired_qty == Decimal(5)
    assert result.items[0].ending_physical_qty == Decimal(0)


def test_inbound_expired_before_cutoff_is_not_future_expiry_waste() -> None:
    inbound = LotInput(
        ITEM,
        "kg",
        SOURCE,
        Decimal(5),
        DAY0 - timedelta(days=1),
        "eligible",
        UUID(int=101),
        arrival_on=DAY0 - timedelta(days=2),
        entity_kind="inbound",
    )
    result = project_risk(
        cutoff=DAY0,
        horizon_days=1,
        forecasts=(_forecast(["0"]),),
        lots=(inbound,),
    )
    assert result.items[0].projected_expired_qty == Decimal(0)
    assert result.items[0].projected_inbound_qty == Decimal(0)
    assert result.lots[0].status == "already_expired"
    assert "inbound_expired_before_cutoff" in result.items[0].limitations


def test_zero_demand_preserves_stock_and_unmet_demand_is_explicit() -> None:
    batch = _batch("0.125", 2)
    no_demand = project_risk(
        cutoff=DAY0,
        horizon_days=1,
        forecasts=(_forecast(["0"]),),
        lots=(batch,),
    )
    assert no_demand.items[0].fulfilled_qty == Decimal(0)
    assert no_demand.items[0].ending_physical_qty == Decimal("0.125")

    no_stock = project_risk(
        cutoff=DAY0,
        horizon_days=1,
        forecasts=(_forecast(["0.3"]),),
        lots=(),
    )
    assert no_stock.items[0].unmet_qty == Decimal("0.3")


def test_unavailable_forecast_is_not_substituted_with_zero() -> None:
    result = project_risk(
        cutoff=DAY0,
        horizon_days=2,
        forecasts=(_forecast([], status="unavailable"),),
        lots=(_batch("1", 3),),
    )
    assert result.items[0].status == "unknown"
    assert result.items[0].demand_qty is None
    assert result.items[0].fulfilled_qty is None
    assert "forecast_unavailable" in result.items[0].limitations


def test_available_forecast_requires_exact_dates_semantics_and_horizon() -> None:
    with pytest.raises(ValueError, match="exactly one point"):
        project_risk(
            cutoff=DAY0,
            horizon_days=2,
            forecasts=(_forecast(["1"]),),
            lots=(),
        )
    wrong_unit = ForecastItemInput(
        ITEM,
        "available",
        "kg",
        "simulated_demand",
        "day",
        (ForecastPointInput(DAY0, Decimal(1), "L", "simulated_demand", "day"),),
    )
    with pytest.raises(ValueError, match="semantics or quantity"):
        project_risk(cutoff=DAY0, horizon_days=1, forecasts=(wrong_unit,), lots=())


def test_fractional_demand_and_batch_quantities_remain_exact() -> None:
    batch = _batch("0.3", 4)
    result = project_risk(
        cutoff=DAY0,
        horizon_days=1,
        forecasts=(_forecast(["0.1"]),),
        lots=(batch,),
    )
    row = result.lots[0]
    assert row.fulfilled_qty is not None
    assert row.projected_expired_qty is not None
    assert row.ending_physical_qty is not None
    assert row.fulfilled_qty == Decimal("0.1")
    assert row.ending_physical_qty == Decimal("0.2")
    assert row.starting_physical_qty == (
        row.fulfilled_qty + row.projected_expired_qty + row.ending_physical_qty
    )
