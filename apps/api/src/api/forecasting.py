"""Deterministic daily forecasting baselines for NW-012 reuse."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum
from itertools import pairwise

DEFAULT_HORIZON_DAYS = 7
MAX_HORIZON_DAYS = 30
SEASONAL_PERIOD_DAYS = 7
MOVING_AVERAGE_DAYS = 7
FORECASTER_VERSION = "baseline-v1"


class ForecastMethod(StrEnum):
    LAST_OBSERVATION = "last_observation_naive"
    SEASONAL_NAIVE = "daily_seasonal_naive_lag_7"
    TRAILING_MEAN = "trailing_7_day_mean"


class ForecastUnavailable(ValueError):
    """Raised when the requested baseline lacks a valid daily history."""


@dataclass(frozen=True, slots=True)
class Observation:
    period: date
    quantity: Decimal | None


@dataclass(frozen=True, slots=True)
class ForecastPoint:
    period: date
    quantity: Decimal


@dataclass(frozen=True, slots=True)
class ForecastMetrics:
    paired_observations: int
    mae: Decimal
    wape_percent: Decimal | None


def _history(
    observations: Sequence[Observation], cutoff: date, horizon_days: int, required: int
) -> list[Decimal]:
    if (
        isinstance(horizon_days, bool)
        or not isinstance(horizon_days, int)
        or not 1 <= horizon_days <= MAX_HORIZON_DAYS
    ):
        raise ValueError(f"horizon_days must be between 1 and {MAX_HORIZON_DAYS}")
    if not observations:
        raise ForecastUnavailable("history is unavailable")

    ordered = list(observations)
    if any(left.period >= right.period for left, right in pairwise(ordered)):
        raise ValueError("observations must be strictly date-ordered and unique")
    available = [point for point in ordered if point.period < cutoff]
    if len(available) < required:
        raise ForecastUnavailable(f"requires at least {required} daily observations")

    tail = available[-required:]
    if tail[-1].period != cutoff - timedelta(days=1):
        raise ForecastUnavailable("history must include the day before cutoff")
    if any(
        later.period - earlier.period != timedelta(days=1)
        for earlier, later in pairwise(tail)
    ):
        raise ForecastUnavailable("a gap exists in the required daily history")
    if any(point.quantity is None for point in tail):
        raise ForecastUnavailable("a required daily observation is missing")

    values = [point.quantity for point in tail]
    if any(value is None or not value.is_finite() or value < 0 for value in values):
        raise ValueError("observed demand must be finite and non-negative")
    return [value for value in values if value is not None]


def _points(cutoff: date, quantities: Sequence[Decimal]) -> tuple[ForecastPoint, ...]:
    return tuple(
        ForecastPoint(cutoff + timedelta(days=step - 1), quantity)
        for step, quantity in enumerate(quantities, start=1)
    )


def forecast_last_observation_naive(
    observations: Sequence[Observation], cutoff: date, horizon_days: int
) -> tuple[ForecastPoint, ...]:
    """Repeat the observation on cutoff minus one day for the full horizon."""
    values = _history(observations, cutoff, horizon_days, required=1)
    return _points(cutoff, [values[-1]] * horizon_days)


def forecast_daily_seasonal_naive(
    observations: Sequence[Observation], cutoff: date, horizon_days: int
) -> tuple[ForecastPoint, ...]:
    """Repeat the complete final seven-day pattern without future actuals."""
    values = _history(observations, cutoff, horizon_days, required=SEASONAL_PERIOD_DAYS)
    return _points(
        cutoff,
        [values[step % SEASONAL_PERIOD_DAYS] for step in range(horizon_days)],
    )


def forecast_trailing_seven_day_mean(
    observations: Sequence[Observation], cutoff: date, horizon_days: int
) -> tuple[ForecastPoint, ...]:
    """Recursively forecast with the mean of the latest seven values."""
    values = _history(observations, cutoff, horizon_days, required=MOVING_AVERAGE_DAYS)
    window = list(values)
    forecasts: list[Decimal] = []
    for _ in range(horizon_days):
        prediction = sum(window, start=Decimal(0)) / Decimal(MOVING_AVERAGE_DAYS)
        forecasts.append(prediction)
        window = [*window[1:], prediction]
    return _points(cutoff, forecasts)


def forecast(
    method: ForecastMethod,
    observations: Sequence[Observation],
    cutoff: date,
    horizon_days: int = DEFAULT_HORIZON_DAYS,
) -> tuple[ForecastPoint, ...]:
    """Dispatch one supported baseline; public benchmark/model choice is separate."""
    if method is ForecastMethod.LAST_OBSERVATION:
        return forecast_last_observation_naive(observations, cutoff, horizon_days)
    if method is ForecastMethod.SEASONAL_NAIVE:
        return forecast_daily_seasonal_naive(observations, cutoff, horizon_days)
    if method is ForecastMethod.TRAILING_MEAN:
        return forecast_trailing_seven_day_mean(observations, cutoff, horizon_days)
    raise ValueError(f"unsupported forecasting method: {method}")


def calculate_metrics(
    actuals: Sequence[Decimal], predictions: Sequence[Decimal]
) -> ForecastMetrics:
    """Calculate paired MAE and WAPE; WAPE is undefined for a zero denominator."""
    if not actuals or len(actuals) != len(predictions):
        raise ValueError("actuals and predictions must be non-empty and paired")
    if any(not value.is_finite() or value < 0 for value in (*actuals, *predictions)):
        raise ValueError("actuals and predictions must be finite and non-negative")
    absolute_error = sum(
        (abs(actual - predicted) for actual, predicted in zip(actuals, predictions)),
        start=Decimal(0),
    )
    actual_total = sum(actuals, start=Decimal(0))
    return ForecastMetrics(
        paired_observations=len(actuals),
        mae=absolute_error / Decimal(len(actuals)),
        wape_percent=(
            absolute_error * Decimal(100) / actual_total if actual_total > 0 else None
        ),
    )
