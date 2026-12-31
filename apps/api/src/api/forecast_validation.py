"""Reproducible rolling-origin validation for the seed-42 synthetic bundle."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import cast

from api.forecasting import (
    DEFAULT_HORIZON_DAYS,
    FORECASTER_VERSION,
    MAX_HORIZON_DAYS,
    ForecastMethod,
    Observation,
    calculate_metrics,
    forecast,
)

HISTORICAL_DAYS = 120
EVALUATION_DAYS = 60
SEED = 42
PROVENANCE = "synthetic"
TARGET_KIND = "simulated_demand"
UNIT = "kg"
RESULT_VERSION = "nw011s-seed42-v1"


@dataclass(slots=True)
class MetricSamples:
    actuals: list[Decimal] = field(default_factory=list)
    predictions: list[Decimal] = field(default_factory=list)

    def add(self, actual: Decimal, prediction: Decimal) -> None:
        self.actuals.append(actual)
        self.predictions.append(prediction)


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _read_verified_bundle(
    bundle: Path,
) -> tuple[dict[str, object], list[dict[str, str]], list[dict[str, str]]]:
    manifest_path = bundle / "manifest.json"
    manifest = cast(dict[str, object], json.loads(manifest_path.read_text("utf-8")))
    if (
        manifest.get("provenance") != PROVENANCE
        or manifest.get("public_dataset_inputs") is not False
        or manifest.get("demand_is_latent") is not True
        or manifest.get("seed") != SEED
        or manifest.get("historical_days") != HISTORICAL_DAYS
        or manifest.get("evaluation_days") != EVALUATION_DAYS
        or manifest.get("period_days") != HISTORICAL_DAYS + EVALUATION_DAYS
    ):
        raise ValueError("manifest does not describe the approved seed-42 bundle")

    file_entries = cast(dict[str, dict[str, object]], manifest.get("files", {}))
    if not file_entries:
        raise ValueError("manifest has no file checksums")
    dataset_hash = hashlib.sha256()
    for name, metadata in sorted(file_entries.items()):
        content = (bundle / name).read_bytes()
        if len(content) != metadata.get("size_bytes"):
            raise ValueError(f"file size differs from manifest: {name}")
        if _sha256(content) != metadata.get("sha256"):
            raise ValueError(f"file checksum differs from manifest: {name}")
        dataset_hash.update(name.encode("utf-8") + b"\0" + content)
    if dataset_hash.hexdigest() != manifest.get("dataset_sha256"):
        raise ValueError("aggregate dataset checksum differs from manifest")

    historical = _read_demand(bundle / "historical_demand.csv")
    evaluation = _read_demand(bundle / "evaluation_demand.csv")
    if len(historical) != 5 * HISTORICAL_DAYS or len(evaluation) != 5 * EVALUATION_DAYS:
        raise ValueError("demand row counts differ from the approved split")
    source_id = str(manifest["source_id"])
    _validate_partition(
        historical, day_start=0, day_count=HISTORICAL_DAYS, source_id=source_id
    )
    _validate_partition(
        evaluation,
        day_start=HISTORICAL_DAYS,
        day_count=EVALUATION_DAYS,
        source_id=source_id,
    )
    return manifest, historical, evaluation


def _read_demand(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        required = {
            "record_id",
            "location_id",
            "item_id",
            "day_index",
            "period",
            "quantity",
            "unit",
            "target_kind",
            "availability_flag",
            "source_id",
        }
        if set(reader.fieldnames or ()) != required:
            raise ValueError(f"unexpected demand schema: {path.name}")
        return list(reader)


def _validate_partition(
    rows: Sequence[dict[str, str]], day_start: int, day_count: int, source_id: str
) -> None:
    start_date = date(2026, 1, 1)
    keys: set[tuple[str, date]] = set()
    record_ids: set[str] = set()
    for row in rows:
        period = date.fromisoformat(row["period"])
        quantity = Decimal(row["quantity"])
        day_index = int(row["day_index"])
        if (
            day_index != (period - start_date).days
            or not day_start <= day_index < day_start + day_count
            or row["unit"] != UNIT
            or row["target_kind"] != TARGET_KIND
            or row["availability_flag"] != ""
            or row["source_id"] != source_id
            or row["location_id"] != "SIM-LOCATION-001"
            or not row["record_id"]
            or quantity < 0
            or not quantity.is_finite()
        ):
            raise ValueError(f"invalid synthetic demand row: {row['record_id']}")
        key = (row["item_id"], period)
        if key in keys:
            raise ValueError(f"duplicate series period: {key}")
        keys.add(key)
        if row["record_id"] in record_ids:
            raise ValueError(f"duplicate source record ID: {row['record_id']}")
        record_ids.add(row["record_id"])
    item_ids = {row["item_id"] for row in rows}
    if len(item_ids) != 5 or len(keys) != len(item_ids) * day_count:
        raise ValueError("series count or chronological coverage is invalid")


def _observations(rows: Sequence[dict[str, str]]) -> dict[str, dict[date, Decimal]]:
    series: dict[str, dict[date, Decimal]] = defaultdict(dict)
    for row in rows:
        series[row["item_id"]][date.fromisoformat(row["period"])] = Decimal(
            row["quantity"]
        )
    return dict(series)


def _write_results(
    output: Path,
    samples: dict[tuple[str, str, int | str], MetricSamples],
    item_ids: Sequence[str],
) -> int:
    output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=(
                "forecaster_version",
                "method",
                "item_id",
                "target_kind",
                "unit",
                "horizon_step",
                "paired_observations",
                "mae",
                "wape_percent",
            ),
        )
        writer.writeheader()
        for method in ForecastMethod:
            for item_id in (*item_ids, "ALL"):
                for horizon_step in (*range(1, DEFAULT_HORIZON_DAYS + 1), "all"):
                    sample = samples.get((method.value, item_id, horizon_step))
                    if sample is None or not sample.actuals:
                        continue
                    metrics = calculate_metrics(sample.actuals, sample.predictions)
                    writer.writerow(
                        {
                            "forecaster_version": FORECASTER_VERSION,
                            "method": method.value,
                            "item_id": item_id,
                            "target_kind": TARGET_KIND,
                            "unit": UNIT,
                            "horizon_step": horizon_step,
                            "paired_observations": metrics.paired_observations,
                            "mae": format(metrics.mae, ".6f"),
                            "wape_percent": (
                                "undefined"
                                if metrics.wape_percent is None
                                else format(metrics.wape_percent, ".6f")
                            ),
                        }
                    )
                    count += 1
    return count


def _write_predictions(path: Path, rows: Sequence[dict[str, str]]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields: list[str] = [
        "source_id",
        "provenance",
        "target_kind",
        "seed",
        "item_id",
        "method",
        "forecaster_version",
        "cutoff",
        "forecast_date",
        "horizon_step",
        "unit",
        "actual",
        "prediction",
    ]
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return _sha256(path.read_bytes())


def evaluate_bundle(bundle: Path, output: Path) -> dict[str, object]:
    manifest, historical_rows, evaluation_rows = _read_verified_bundle(bundle)
    historical = _observations(historical_rows)
    evaluation = _observations(evaluation_rows)
    item_ids = sorted(historical)
    eval_dates = sorted(next(iter(evaluation.values())))
    if any(sorted(series) != eval_dates for series in evaluation.values()):
        raise ValueError("evaluation series do not share daily origins")

    samples: dict[tuple[str, str, int | str], MetricSamples] = {}
    prediction_rows: list[dict[str, str]] = []
    prediction_count = 0
    origin_count = 0
    for item_id in item_ids:
        for origin_index, cutoff in enumerate(eval_dates):
            available = {
                **historical[item_id],
                **{
                    period: quantity
                    for period, quantity in evaluation[item_id].items()
                    if period < cutoff
                },
            }
            observations = [
                Observation(period, available[period]) for period in sorted(available)
            ]
            horizon = min(
                DEFAULT_HORIZON_DAYS,
                len(eval_dates) - origin_index,
            )
            origin_count += 1
            for method in ForecastMethod:
                points = forecast(method, observations, cutoff, horizon)
                if any(
                    point.period >= eval_dates[-1] + timedelta(days=1)
                    for point in points
                ):
                    raise ValueError("forecast exceeds the evaluation partition")
                for horizon_step, point in enumerate(points, start=1):
                    actual = evaluation[item_id].get(point.period)
                    if actual is None:
                        raise ValueError("forecast target is outside evaluation data")
                    prediction_rows.append(
                        {
                            "source_id": str(manifest["source_id"]),
                            "provenance": PROVENANCE,
                            "target_kind": TARGET_KIND,
                            "seed": str(manifest["seed"]),
                            "item_id": item_id,
                            "method": method.value,
                            "forecaster_version": FORECASTER_VERSION,
                            "cutoff": cutoff.isoformat(),
                            "forecast_date": point.period.isoformat(),
                            "horizon_step": str(horizon_step),
                            "unit": UNIT,
                            "actual": format(actual, "f"),
                            "prediction": format(point.quantity, "f"),
                        }
                    )
                    for key in (
                        (method.value, item_id, horizon_step),
                        (method.value, "ALL", horizon_step),
                        (method.value, item_id, "all"),
                        (method.value, "ALL", "all"),
                    ):
                        samples.setdefault(key, MetricSamples()).add(
                            actual, point.quantity
                        )
                    prediction_count += 1

    result_rows = _write_results(output, samples, item_ids)
    prediction_output = output.with_name(
        f"{output.stem.removesuffix('_RESULTS')}_PREDICTIONS.csv"
    )
    prediction_sha256 = _write_predictions(prediction_output, prediction_rows)
    return {
        "result_version": RESULT_VERSION,
        "provenance": PROVENANCE,
        "target_kind": TARGET_KIND,
        "source_id": manifest["source_id"],
        "seed": manifest["seed"],
        "dataset_sha256": manifest["dataset_sha256"],
        "file_checksums": {
            name: metadata["sha256"]
            for name, metadata in cast(
                dict[str, dict[str, object]], manifest["files"]
            ).items()
        },
        "forecaster_version": FORECASTER_VERSION,
        "methods": [method.value for method in ForecastMethod],
        "training_period": ["2026-01-01", "2026-04-30"],
        "evaluation_period": ["2026-05-01", "2026-06-29"],
        "rolling_origin_cutoff_semantics": "forecast date; observations strictly before cutoff are available",
        "item_series": len(item_ids),
        "origins_per_series": len(eval_dates),
        "series_origin_pairs": origin_count,
        "default_horizon_days": DEFAULT_HORIZON_DAYS,
        "maximum_horizon_days": MAX_HORIZON_DAYS,
        "evaluation_horizon_days": DEFAULT_HORIZON_DAYS,
        "evaluation_horizon_policy": "daily origins; truncate at the 60-day evaluation boundary",
        "forecast_count": prediction_count,
        "metric_rows": result_rows,
        "results_csv": str(output),
        "predictions_csv": str(prediction_output),
        "predictions_sha256": prediction_sha256,
        "limitations": [
            "Synthetic forecast results are development evidence only and do not establish public benchmark performance or select the final applicable model.",
            "Rolling origins after the first evaluation day use only earlier evaluation actuals as past observations; no actual at or after an origin is used to forecast that origin.",
            "No model tuning or selection was performed; the evaluation partition remains reserved for policy replay and is reported only as a provisional diagnostic.",
        ],
    }


def _default_paths() -> tuple[Path, Path]:
    root = Path(__file__).resolve().parents[4]
    return (
        root / "data/processed/synthetic/seed-42-v1",
        root / "docs/data/NW011S_RESULTS.csv",
    )


def main() -> None:
    default_bundle, default_output = _default_paths()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=default_bundle)
    parser.add_argument("--output", type=Path, default=default_output)
    args = parser.parse_args()
    print(
        json.dumps(evaluate_bundle(args.bundle, args.output), indent=2, sort_keys=True)
    )


if __name__ == "__main__":
    main()
