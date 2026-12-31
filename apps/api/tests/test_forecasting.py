from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal

import pytest

from api.forecasting import (
    ForecastMethod,
    ForecastUnavailable,
    Observation,
    calculate_metrics,
    forecast,
    forecast_daily_seasonal_naive,
    forecast_last_observation_naive,
    forecast_trailing_seven_day_mean,
)


def _observations(values: Sequence[Decimal | None]) -> list[Observation]:
    start = date(2026, 1, 1)
    return [
        Observation(start + timedelta(days=index), value)
        for index, value in enumerate(values)
    ]


def test_manual_baseline_predictions_and_exact_date_alignment() -> None:
    history = _observations([Decimal(value) for value in range(1, 8)])
    cutoff = date(2026, 1, 8)

    last = forecast_last_observation_naive(history, cutoff, 3)
    seasonal = forecast_daily_seasonal_naive(history, cutoff, 10)
    moving = forecast_trailing_seven_day_mean(history, cutoff, 2)

    assert [point.period for point in last] == [
        date(2026, 1, 8),
        date(2026, 1, 9),
        date(2026, 1, 10),
    ]
    assert [point.quantity for point in last] == [Decimal(7)] * 3
    assert [point.quantity for point in seasonal] == [
        Decimal(value) for value in (1, 2, 3, 4, 5, 6, 7, 1, 2, 3)
    ]
    assert [point.quantity for point in moving] == [
        Decimal(4),
        Decimal(31) / Decimal(7),
    ]


def test_cutoff_excludes_same_day_and_future_observations() -> None:
    base = _observations([Decimal(value) for value in range(1, 8)])
    cutoff = date(2026, 1, 8)
    changed_future = [
        *base,
        Observation(cutoff, Decimal(1000)),
        Observation(cutoff + timedelta(days=1), Decimal(2000)),
    ]
    original = forecast(ForecastMethod.SEASONAL_NAIVE, base, cutoff, horizon_days=14)
    perturbed = forecast(
        ForecastMethod.SEASONAL_NAIVE, changed_future, cutoff, horizon_days=14
    )
    assert perturbed == original
    assert original == forecast(
        ForecastMethod.SEASONAL_NAIVE, base, cutoff, horizon_days=14
    )
    assert all(point.quantity.is_finite() and point.quantity >= 0 for point in original)


def test_history_requirements_gaps_and_missingness_are_explicit() -> None:
    cutoff = date(2026, 1, 8)
    one_day = _observations([Decimal(8)])
    assert (
        forecast_last_observation_naive(one_day, date(2026, 1, 2), 1)[0].quantity == 8
    )
    with pytest.raises(ForecastUnavailable, match="unavailable"):
        forecast_last_observation_naive([], cutoff, 7)
    with pytest.raises(ForecastUnavailable, match="at least 7"):
        forecast_daily_seasonal_naive(_observations([Decimal(1)] * 6), cutoff, 7)
    with pytest.raises(ForecastUnavailable, match="missing"):
        forecast_trailing_seven_day_mean(
            _observations([Decimal(1)] * 6 + [None]), cutoff, 7
        )
    gap = [Observation(date(2026, 1, day), Decimal(1)) for day in (1, 2, 3, 4, 5, 6, 8)]
    with pytest.raises(ForecastUnavailable, match="gap"):
        forecast_daily_seasonal_naive(gap, date(2026, 1, 9), 7)


def test_zero_demand_is_valid_and_forecasts_remain_finite_nonnegative() -> None:
    points = forecast_trailing_seven_day_mean(
        _observations([Decimal(0)] * 7), date(2026, 1, 8), 30
    )
    assert len(points) == 30
    assert all(point.quantity == 0 and point.quantity.is_finite() for point in points)


def test_invalid_horizons_and_invalid_observed_quantities_are_rejected() -> None:
    history = _observations([Decimal(value) for value in range(1, 8)])
    for horizon in (0, 31, True):
        with pytest.raises(ValueError, match="horizon_days"):
            forecast_last_observation_naive(history, date(2026, 1, 8), horizon)
    invalid = _observations([Decimal(1)] * 6 + [Decimal("NaN")])
    with pytest.raises(ValueError, match="finite and non-negative"):
        forecast_last_observation_naive(invalid, date(2026, 1, 8), 1)
    negative = _observations([Decimal(1)] * 6 + [Decimal(-1)])
    with pytest.raises(ValueError, match="finite and non-negative"):
        forecast_last_observation_naive(negative, date(2026, 1, 8), 1)


def test_mae_wape_and_undefined_zero_denominator() -> None:
    metrics = calculate_metrics([Decimal(2), Decimal(4)], [Decimal(1), Decimal(2)])
    assert metrics.paired_observations == 2
    assert metrics.mae == Decimal("1.5")
    assert metrics.wape_percent == Decimal(50)

    zero_metrics = calculate_metrics([Decimal(0), Decimal(0)], [Decimal(0), Decimal(1)])
    assert zero_metrics.mae == Decimal("0.5")
    assert zero_metrics.wape_percent is None


def test_metrics_require_paired_finite_nonnegative_values() -> None:
    with pytest.raises(ValueError, match="non-empty and paired"):
        calculate_metrics([], [])
    with pytest.raises(ValueError, match="non-empty and paired"):
        calculate_metrics([Decimal(1)], [])
    with pytest.raises(ValueError, match="finite and non-negative"):
        calculate_metrics([Decimal(-1)], [Decimal(0)])
