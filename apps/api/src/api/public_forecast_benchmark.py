"""Two-stage, streaming FreshRetailNet-50K public sales benchmark."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import resource
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, TypedDict

import duckdb

from api.forecasting import (
    FORECASTER_VERSION,
    ForecastMethod,
    Observation,
    forecast,
)

DATASET_REVISION = "c374e85975c82816c495acfa904cc55ab14a47d3"
DATASET_ID = "FreshRetailNet-50K"
SOURCE_ID = f"hf://datasets/Dingdong-Inc/FreshRetailNet-50K@{DATASET_REVISION}"
EXPECTED_MANIFEST_SHA256 = (
    "5a3d6b69ac00251ed7fc33d1fd3a0ce2807418ede43cf21394f526f108c06189"
)
EXPECTED_CARD_SHA256 = (
    "655d967d41d9faf1fbb1b5f725a4d3567b76ecceac6dccdea1dd418a1c865210"
)


class ExpectedPartition(TypedDict):
    size_bytes: int
    sha256: str
    rows: int
    start: date
    end: date
    days: int


EXPECTED_FILES: dict[str, ExpectedPartition] = {
    "train.parquet": {
        "size_bytes": 106_436_287,
        "sha256": "6706832db892bbae4969c19d87e07975d2543d2ba7d7d4756360654785de5a3d",
        "rows": 4_500_000,
        "start": date(2024, 3, 28),
        "end": date(2024, 6, 25),
        "days": 90,
    },
    "eval.parquet": {
        "size_bytes": 8_440_124,
        "sha256": "1b118840664280c6b88bffc84c80ee1f54c05d911e354b7599e5da10995e960e",
        "rows": 350_000,
        "start": date(2024, 6, 26),
        "end": date(2024, 7, 2),
        "days": 7,
    },
}


def _fetch_one(con: duckdb.DuckDBPyConnection, query: str) -> tuple[Any, ...]:
    row = con.execute(query).fetchone()
    if row is None:
        raise ValueError("dataset profiling query returned no row")
    return row


EXPECTED_SCHEMA = {
    "city_id": "BIGINT",
    "store_id": "BIGINT",
    "management_group_id": "BIGINT",
    "first_category_id": "BIGINT",
    "second_category_id": "BIGINT",
    "third_category_id": "BIGINT",
    "product_id": "BIGINT",
    "dt": "VARCHAR",
    "sale_amount": "DOUBLE",
    "hours_sale": "DOUBLE[]",
    "stock_hour6_22_cnt": "INTEGER",
    "hours_stock_status": "BIGINT[]",
    "discount": "DOUBLE",
    "holiday_flag": "INTEGER",
    "activity_flag": "INTEGER",
    "precpt": "DOUBLE",
    "avg_temperature": "DOUBLE",
    "avg_humidity": "DOUBLE",
    "avg_wind_level": "DOUBLE",
}
METHODS = tuple(ForecastMethod)
METHOD_COMPLEXITY = {
    ForecastMethod.LAST_OBSERVATION: 0,
    ForecastMethod.SEASONAL_NAIVE: 1,
    ForecastMethod.TRAILING_MEAN: 2,
}
VALIDATION_CUTOFFS = (
    date(2024, 5, 30),
    date(2024, 6, 6),
    date(2024, 6, 13),
    date(2024, 6, 20),
)
OFFICIAL_EVAL_CUTOFF = date(2024, 6, 26)
HORIZON_DAYS = 7
PROTOCOL_VERSION = "freshretailnet-observed-sales-v1.0.0"

PROTOCOL: dict[str, Any] = {
    "protocol_version": PROTOCOL_VERSION,
    "dataset_id": DATASET_ID,
    "dataset_revision": DATASET_REVISION,
    "source_id": SOURCE_ID,
    "dataset_license": "CC BY 4.0",
    "acquisition_manifest_sha256": EXPECTED_MANIFEST_SHA256,
    "source_files": {
        name: {"size_bytes": values["size_bytes"], "sha256": values["sha256"]}
        for name, values in EXPECTED_FILES.items()
    },
    "target": "sale_amount",
    "target_semantics": "globally normalized observed retail sales; not a physical unit",
    "series_key": ["city_id", "store_id", "product_id"],
    "row_key": ["city_id", "store_id", "product_id", "dt"],
    "series_inclusion": "all series present in both official files with 90 consecutive train days and 7 consecutive eval days; observed profile has 50,000 and excludes none",
    "missing_values": "missing observations are not zero; any missing or duplicate required key aborts the benchmark; no imputation",
    "stockout_treatment": "forecast observed sale_amount; do not impute latent demand; out-of-stock labels are diagnostics only and never forecast inputs",
    "validation": {
        "partition": "train.parquet only",
        "initial_history": ["2024-03-28", "2024-05-29"],
        "forecast_cutoffs": [d.isoformat() for d in VALIDATION_CUTOFFS],
        "forecast_date_windows": [
            ["2024-05-30", "2024-06-05"],
            ["2024-06-06", "2024-06-12"],
            ["2024-06-13", "2024-06-19"],
            ["2024-06-20", "2024-06-25"],
        ],
        "minimum_history_days": 7,
        "horizon_days": HORIZON_DAYS,
        "cutoff_semantics": "forecast date; only observations with date strictly before cutoff are passed to the forecaster",
    },
    "official_evaluation": {
        "partition": "eval.parquet",
        "cutoff": OFFICIAL_EVAL_CUTOFF.isoformat(),
        "date_window": ["2024-06-26", "2024-07-02"],
        "horizon_days": HORIZON_DAYS,
        "procedure": "after candidate config is frozen, fit each fixed baseline on all 90 train dates and score eval once; no retuning or replacement based on eval results",
    },
    "methods": [method.value for method in METHODS],
    "method_version": FORECASTER_VERSION,
    "metrics": {
        "mae": "sum(abs(actual-prediction))/paired_observation_count",
        "wape_percent": "100*sum(abs(actual-prediction))/sum(actual); undefined when denominator is zero",
        "primary_aggregation": "micro-pooled over paired series/date/forecast-step observations",
        "required_breakdowns": [
            "per-series",
            "per-horizon",
            "stockout-stratum descriptive",
        ],
        "macro_per_series_mean": "secondary diagnostic only",
    },
    "candidate_selection": {
        "data": "train-only rolling validation",
        "ordering": [
            "lowest micro-pooled MAE across all validation observations",
            "lowest micro-pooled WAPE on an exact MAE tie",
            "lowest complexity order on an exact metric tie",
        ],
        "complexity_order": [
            ForecastMethod.LAST_OBSERVATION.value,
            ForecastMethod.SEASONAL_NAIVE.value,
            ForecastMethod.TRAILING_MEAN.value,
        ],
    },
    "leakage_controls": [
        "forecasting function receives only observations strictly before the forecast cutoff",
        "validation reads train.parquet only; eval.parquet labels are not opened by the validation command",
        "official eval outcomes are not used for selection, tuning, or replacement",
        "stockout annotations and future covariates are not forecast inputs",
        "all 50,000 profiled series are retained; no post-outcome exclusions",
    ],
    "historical_policy_gates": "NW-021/NW-021V2 procurement acceptance thresholds and FAIL outcomes are unchanged and do not define retail forecast accuracy thresholds",
}


@dataclass(slots=True)
class MetricAccumulator:
    count: int = 0
    absolute_error: Decimal = Decimal(0)
    actual_total: Decimal = Decimal(0)

    def add(self, actual: Decimal, prediction: Decimal) -> None:
        self.count += 1
        self.absolute_error += abs(actual - prediction)
        self.actual_total += actual

    def values(self) -> tuple[int, Decimal, Decimal | None]:
        if not self.count:
            raise ValueError("cannot calculate empty metrics")
        return (
            self.count,
            self.absolute_error / Decimal(self.count),
            (
                self.absolute_error * Decimal(100) / self.actual_total
                if self.actual_total > 0
                else None
            ),
        )


@dataclass(frozen=True, slots=True)
class Target:
    period: date
    actual: Decimal
    stockout: bool


def canonical_sha256(value: object) -> str:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _write_artifact_manifest(
    output_dir: Path, *, phase: str, artifact_names: Sequence[str]
) -> dict[str, object]:
    artifacts = {
        name: {
            "size_bytes": (output_dir / name).stat().st_size,
            "sha256": _sha256_file(output_dir / name),
        }
        for name in sorted(artifact_names)
    }
    manifest = {
        "protocol_version": PROTOCOL_VERSION,
        "protocol_config_sha256": _validate_frozen_protocol(output_dir),
        "dataset_revision": DATASET_REVISION,
        "phase": phase,
        "artifacts": artifacts,
    }
    _write_json(output_dir / "artifact_manifest.json", manifest)
    return manifest


def freeze_protocol(output_dir: Path) -> dict[str, object]:
    digest = canonical_sha256(PROTOCOL)
    frozen = {"config": PROTOCOL, "config_sha256": digest}
    target = output_dir / "protocol.json"
    if target.exists() and json.loads(target.read_text("utf-8")) != frozen:
        raise ValueError("existing frozen protocol differs; refusing overwrite")
    _write_json(target, frozen)
    return {"protocol_path": str(target), "config_sha256": digest}


def _validate_frozen_protocol(output_dir: Path) -> str:
    path = output_dir / "protocol.json"
    frozen = json.loads(path.read_text("utf-8"))
    if frozen.get("config") != PROTOCOL:
        raise ValueError("frozen protocol differs from implementation")
    expected = canonical_sha256(PROTOCOL)
    if frozen.get("config_sha256") != expected:
        raise ValueError("frozen protocol checksum mismatch")
    return expected


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def verify_source_files(data_dir: Path) -> dict[str, dict[str, object]]:
    manifest_path = data_dir / "manifest.json"
    if _sha256_file(manifest_path) != EXPECTED_MANIFEST_SHA256:
        raise ValueError("local acquisition manifest checksum mismatch")
    manifest = json.loads(manifest_path.read_text("utf-8"))
    if (
        manifest.get("repository_revision") != DATASET_REVISION
        or manifest.get("official_source")
        != "https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K"
    ):
        raise ValueError("dataset revision differs from frozen protocol")
    if (
        manifest.get("dataset_license") is None
        or manifest.get("dataset_card_snapshot", {}).get("sha256") is None
    ):
        raise ValueError("dataset license/card evidence is missing")
    card = data_dir / "README.md"
    card_sha = _sha256_file(card)
    card_metadata = manifest["dataset_card_snapshot"]
    if (
        card_sha != EXPECTED_CARD_SHA256
        or card_sha != card_metadata.get("sha256")
        or card.stat().st_size != card_metadata.get("size_bytes")
        or "cc-by-4.0" not in card.read_text("utf-8").lower()
    ):
        raise ValueError("pinned dataset-card license evidence mismatch")
    result: dict[str, dict[str, object]] = {}
    for name, expected in EXPECTED_FILES.items():
        path = data_dir / name
        actual_size = path.stat().st_size
        actual_hash = _sha256_file(path)
        if actual_size != expected["size_bytes"] or actual_hash != expected["sha256"]:
            raise ValueError(f"dataset size or checksum mismatch: {name}")
        declared = next(
            (row for row in manifest.get("files", []) if row.get("path") == name),
            None,
        )
        if (
            declared is None
            or declared.get("size_bytes") != actual_size
            or declared.get("sha256") != actual_hash
            or declared.get("source_lfs_sha256") != actual_hash
        ):
            raise ValueError(f"local acquisition manifest mismatch: {name}")
        result[name] = {"size_bytes": actual_size, "sha256": actual_hash}
    return result


def _sql_path(path: Path) -> str:
    return str(path.resolve()).replace("'", "''")


def _relation(path: Path) -> str:
    return f"read_parquet('{_sql_path(path)}')"


def _schema(con: duckdb.DuckDBPyConnection, path: Path) -> dict[str, str]:
    rows = con.execute(f"DESCRIBE SELECT * FROM {_relation(path)}").fetchall()
    return {str(name): str(kind) for name, kind, *_ in rows}


def _profile_partition(
    con: duckdb.DuckDBPyConnection, path: Path, expected: ExpectedPartition
) -> dict[str, object]:
    relation = _relation(path)
    schema = _schema(con, path)
    if schema != EXPECTED_SCHEMA:
        raise ValueError(f"unexpected dataset schema in {path.name}")
    rows, min_date, max_date, series_count, date_count = _fetch_one(
        con,
        f"SELECT count(*), min(dt), max(dt), "
        f"count(DISTINCT struct_pack(city:=city_id,store:=store_id,product:=product_id)), "
        f"count(DISTINCT dt) FROM {relation}",
    )
    start = expected["start"].isoformat()
    end = expected["end"].isoformat()
    if (
        rows != expected["rows"]
        or min_date != start
        or max_date != end
        or series_count != 50_000
        or date_count != expected["days"]
    ):
        raise ValueError(f"row count, series count, or coverage mismatch: {path.name}")
    per_series = _fetch_one(
        con,
        f"SELECT min(n), max(n), count(*) FILTER (WHERE n <> nd), "
        f"count(*) FILTER (WHERE n <> {expected['days']}) FROM ("
        f"SELECT city_id,store_id,product_id,count(*) n,count(DISTINCT dt) nd "
        f"FROM {relation} GROUP BY city_id,store_id,product_id)",
    )
    duplicates = _fetch_one(
        con,
        f"SELECT count(*) FROM (SELECT city_id,store_id,product_id,dt "
        f"FROM {relation} GROUP BY city_id,store_id,product_id,dt HAVING count(*)>1)",
    )[0]
    nulls = {
        name: _fetch_one(
            con, f'SELECT count(*) FILTER (WHERE "{name}" IS NULL) FROM {relation}'
        )[0]
        for name in EXPECTED_SCHEMA
    }
    malformed_arrays = _fetch_one(
        con,
        f"SELECT count(*) FILTER (WHERE len(hours_sale) <> 24), "
        f"count(*) FILTER (WHERE len(hours_stock_status) <> 24) FROM {relation}",
    )
    if (
        per_series != (expected["days"], expected["days"], 0, 0)
        or duplicates != 0
        or any(nulls.values())
        or malformed_arrays != (0, 0)
    ):
        raise ValueError(
            f"series completeness or structural integrity mismatch: {path.name}"
        )
    result: dict[str, object] = {
        "rows": rows,
        "series": series_count,
        "date_count": date_count,
        "date_min": min_date,
        "date_max": max_date,
        "series_rows_min": per_series[0],
        "series_rows_max": per_series[1],
        "duplicate_series_date_keys": duplicates,
        "missing_values_by_column": nulls,
        "malformed_hourly_arrays": list(malformed_arrays),
    }
    return result


def verify_dataset(
    data_dir: Path, *, include_eval_structure: bool = False
) -> dict[str, object]:
    files = verify_source_files(data_dir)
    con = duckdb.connect(config={"threads": "4"})
    try:
        train = _profile_partition(
            con, data_dir / "train.parquet", EXPECTED_FILES["train.parquet"]
        )
        evaluation = (
            _profile_partition(
                con, data_dir / "eval.parquet", EXPECTED_FILES["eval.parquet"]
            )
            if include_eval_structure
            else None
        )
    finally:
        con.close()
    return {
        "source_files": files,
        "train_structure": train,
        "eval_structure": evaluation,
    }


def _iter_series(
    cursor: duckdb.DuckDBPyConnection,
) -> Iterator[tuple[tuple[int, int, int], list[Target]]]:
    current_key: tuple[int, int, int] | None = None
    targets: list[Target] = []
    while batch := cursor.fetchmany(8192):
        for city, store, product, dt, sales, stockout_hours in batch:
            key = (int(city), int(store), int(product))
            if current_key is not None and key != current_key:
                yield current_key, targets
                targets = []
            current_key = key
            amount = Decimal(str(sales))
            if not amount.is_finite() or amount < 0:
                raise ValueError(f"invalid sale amount for series {key}")
            targets.append(
                Target(date.fromisoformat(str(dt)), amount, int(stockout_hours) > 0)
            )
    if current_key is not None:
        yield current_key, targets


def _iter_paired_partitions(
    con: duckdb.DuckDBPyConnection, train_path: Path, eval_path: Path
) -> Iterator[
    tuple[
        tuple[tuple[int, int, int], list[Target]],
        tuple[tuple[int, int, int], list[Target]],
    ]
]:
    eval_con = con.cursor()
    try:
        train_cursor = con.execute(
            f"SELECT city_id,store_id,product_id,dt,sale_amount,stock_hour6_22_cnt "
            f"FROM {_relation(train_path)} ORDER BY city_id,store_id,product_id,dt"
        )
        eval_cursor = eval_con.execute(
            f"SELECT city_id,store_id,product_id,dt,sale_amount,stock_hour6_22_cnt "
            f"FROM {_relation(eval_path)} ORDER BY city_id,store_id,product_id,dt"
        )
        yield from zip(
            _iter_series(train_cursor), _iter_series(eval_cursor), strict=True
        )
    finally:
        eval_con.close()


def _metrics_rows(
    values: dict[tuple[str, int | str, str], MetricAccumulator],
    series_key: tuple[int, int, int] | None,
    phase: str,
) -> Iterator[dict[str, object]]:
    for (method, step, stratum), accumulator in sorted(
        values.items(), key=lambda item: (item[0][0], str(item[0][1]), item[0][2])
    ):
        if accumulator.count == 0:
            continue
        count, mae, wape = accumulator.values()
        row: dict[str, object] = {
            "phase": phase,
            "method": method,
            "horizon_step": step,
            "stockout_stratum": stratum,
            "paired_observations": count,
            "mae": format(mae, "f"),
            "wape_percent": "undefined" if wape is None else format(wape, "f"),
        }
        if series_key is not None:
            row.update(
                {
                    "city_id": series_key[0],
                    "store_id": series_key[1],
                    "product_id": series_key[2],
                }
            )
        yield row


def _record(
    accumulators: dict[tuple[str, int | str, str], MetricAccumulator],
    method: ForecastMethod,
    step: int,
    target: Target,
    prediction: Decimal,
) -> None:
    strata = ("all", "stockout" if target.stockout else "non_stockout")
    for stratum in strata:
        accumulators.setdefault((method.value, step, stratum), MetricAccumulator()).add(
            target.actual, prediction
        )
        accumulators.setdefault(
            (method.value, "all", stratum), MetricAccumulator()
        ).add(target.actual, prediction)


def _write_gzip_rows(
    path: Path, fieldnames: Sequence[str], rows: Iterator[dict[str, object]]
) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with (
        path.open("wb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed,
        io.TextIOWrapper(compressed, encoding="utf-8", newline="") as stream,
    ):
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return _sha256_file(path)


def _write_csv(
    path: Path, fieldnames: Sequence[str], rows: Iterator[dict[str, object]]
) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return _sha256_file(path)


def _prediction_windows(
    series: Sequence[Target], cutoffs: Sequence[date]
) -> Iterator[tuple[date, list[Target]]]:
    by_date = {target.period: target for target in series}
    for cutoff in cutoffs:
        targets: list[Target] = []
        for step in range(HORIZON_DAYS):
            target = by_date.get(cutoff + timedelta(days=step))
            if target is None:
                break
            targets.append(target)
        if not targets:
            raise ValueError(f"no scored dates available at cutoff {cutoff}")
        yield cutoff, targets


def _score_one_series(
    targets: Sequence[Target], cutoffs: Sequence[date]
) -> dict[tuple[str, int | str, str], MetricAccumulator]:
    accumulators: dict[tuple[str, int | str, str], MetricAccumulator] = {}
    for cutoff, window in _prediction_windows(targets, cutoffs):
        history = [
            Observation(row.period, row.actual)
            for row in targets
            if row.period < cutoff
        ]
        for method in METHODS:
            points = forecast(method, history, cutoff, len(window))
            if len(points) != len(window):
                raise ValueError("forecaster returned an unexpected horizon")
            for step, (point, actual) in enumerate(zip(points, window), start=1):
                if point.period != actual.period or point.period < cutoff:
                    raise ValueError("forecast period does not match target window")
                _record(accumulators, method, step, actual, point.quantity)
    return accumulators


def _select_candidate(
    pooled: dict[tuple[str, int | str, str], MetricAccumulator],
) -> dict[str, object]:
    ranked: list[tuple[Decimal, Decimal, int, ForecastMethod]] = []
    for method in METHODS:
        accumulator = pooled[(method.value, "all", "all")]
        _count, mae, wape = accumulator.values()
        if wape is None:
            raise ValueError(
                "pooled validation WAPE is undefined; candidate selection blocked"
            )
        ranked.append((mae, wape, METHOD_COMPLEXITY[method], method))
    mae, wape, _, method = min(ranked)
    return {
        "dataset_revision": DATASET_REVISION,
        "protocol_version": PROTOCOL_VERSION,
        "method": method.value,
        "method_version": FORECASTER_VERSION,
        "selection_metric": "micro-pooled validation MAE, then WAPE, then frozen complexity order",
        "validation_paired_observations": pooled[(method.value, "all", "all")].count,
        "validation_mae": format(mae, "f"),
        "validation_wape_percent": format(wape, "f"),
        "production_default_changed": False,
    }


def run_validation(data_dir: Path, output_dir: Path) -> dict[str, object]:
    protocol_sha = _validate_frozen_protocol(output_dir)
    data_profile = verify_dataset(data_dir)
    start = time.perf_counter()
    pooled: dict[tuple[str, int | str, str], MetricAccumulator] = {}
    metrics_path = output_dir / "validation_series_metrics.csv.gz"
    fields = (
        "phase",
        "city_id",
        "store_id",
        "product_id",
        "method",
        "horizon_step",
        "stockout_stratum",
        "paired_observations",
        "mae",
        "wape_percent",
    )
    con = duckdb.connect(config={"threads": "4"})
    try:
        cursor = con.execute(
            f"SELECT city_id,store_id,product_id,dt,sale_amount,stock_hour6_22_cnt "
            f"FROM {_relation(data_dir / 'train.parquet')} "
            "ORDER BY city_id,store_id,product_id,dt"
        )

        def rows() -> Iterator[dict[str, object]]:
            count = 0
            for key, targets in _iter_series(cursor):
                if (
                    len(targets) != 90
                    or targets[0].period != date(2024, 3, 28)
                    or targets[-1].period != date(2024, 6, 25)
                ):
                    raise ValueError(f"invalid training series coverage: {key}")
                expected_periods = [
                    targets[0].period + timedelta(days=index) for index in range(90)
                ]
                if [row.period for row in targets] != expected_periods:
                    raise ValueError(
                        f"training series has missing or duplicate date: {key}"
                    )
                per_series = _score_one_series(targets, VALIDATION_CUTOFFS)
                for metric_key, accumulator in per_series.items():
                    pooled.setdefault(metric_key, MetricAccumulator())
                    pooled[metric_key].count += accumulator.count
                    pooled[metric_key].absolute_error += accumulator.absolute_error
                    pooled[metric_key].actual_total += accumulator.actual_total
                count += 1
                yield from _metrics_rows(per_series, key, "train_validation")
            if count != 50_000:
                raise ValueError(
                    f"expected 50,000 complete training series, found {count}"
                )

        series_sha = _write_gzip_rows(metrics_path, fields, rows())
    finally:
        con.close()
    pooled_path = output_dir / "validation_pooled_metrics.csv"
    pooled_sha = _write_csv(
        pooled_path,
        (
            "phase",
            "method",
            "horizon_step",
            "stockout_stratum",
            "paired_observations",
            "mae",
            "wape_percent",
        ),
        _metrics_rows(pooled, None, "train_validation"),
    )
    candidate = _select_candidate(pooled)
    candidate["protocol_config_sha256"] = protocol_sha
    candidate_sha = canonical_sha256(candidate)
    candidate["candidate_config_sha256"] = candidate_sha
    candidate_path = output_dir / "candidate.json"
    if (
        candidate_path.exists()
        and json.loads(candidate_path.read_text("utf-8")) != candidate
    ):
        raise ValueError("existing candidate differs; refusing overwrite")
    _write_json(candidate_path, candidate)
    result = {
        "phase": "train_only_validation",
        "protocol_config_sha256": protocol_sha,
        "dataset_revision": DATASET_REVISION,
        "dataset_files": data_profile["source_files"],
        "train_profile": data_profile["train_structure"],
        "series_count": 50_000,
        "validation_cutoffs": [d.isoformat() for d in VALIDATION_CUTOFFS],
        "forecast_methods": [method.value for method in METHODS],
        "candidate": candidate,
        "candidate_config_sha256": candidate_sha,
        "series_metrics_sha256": series_sha,
        "pooled_metrics_sha256": pooled_sha,
        "runtime_seconds": round(time.perf_counter() - start, 6),
        "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "official_eval_targets_opened": False,
    }
    _write_json(output_dir / "validation_run.json", result)
    manifest = _write_artifact_manifest(
        output_dir,
        phase="train_only_validation",
        artifact_names=(
            "protocol.json",
            "candidate.json",
            "validation_series_metrics.csv.gz",
            "validation_pooled_metrics.csv",
        ),
    )
    result["artifact_manifest_sha256"] = _sha256_file(
        output_dir / "artifact_manifest.json"
    )
    result["artifacts"] = manifest["artifacts"]
    _write_json(output_dir / "validation_run.json", result)
    return result


def _load_candidate(output_dir: Path, protocol_sha: str) -> dict[str, object]:
    candidate = json.loads((output_dir / "candidate.json").read_text("utf-8"))
    stored_sha = candidate.pop("candidate_config_sha256", None)
    if candidate.get("protocol_config_sha256") != protocol_sha:
        raise ValueError("candidate belongs to a different protocol")
    if canonical_sha256(candidate) != stored_sha:
        raise ValueError("candidate configuration checksum mismatch")
    candidate["candidate_config_sha256"] = stored_sha
    if candidate.get("method") not in {method.value for method in METHODS}:
        raise ValueError("candidate method is unsupported")
    return candidate


def run_official_evaluation(data_dir: Path, output_dir: Path) -> dict[str, object]:
    protocol_sha = _validate_frozen_protocol(output_dir)
    candidate = _load_candidate(output_dir, protocol_sha)
    data_profile = verify_dataset(data_dir, include_eval_structure=True)
    start = time.perf_counter()
    pooled: dict[tuple[str, int | str, str], MetricAccumulator] = {}
    output_path = output_dir / "official_eval_series_metrics.csv.gz"
    fields = (
        "phase",
        "city_id",
        "store_id",
        "product_id",
        "method",
        "horizon_step",
        "stockout_stratum",
        "paired_observations",
        "mae",
        "wape_percent",
    )
    train_path = data_dir / "train.parquet"
    eval_path = data_dir / "eval.parquet"
    con = duckdb.connect(config={"threads": "4"})
    try:

        def rows() -> Iterator[dict[str, object]]:
            count = 0
            for (train_key, history), (eval_key, targets) in _iter_paired_partitions(
                con, train_path, eval_path
            ):
                if train_key != eval_key or len(history) != 90 or len(targets) != 7:
                    raise ValueError("train/eval series identity or coverage mismatch")
                if (
                    history[-1].period != date(2024, 6, 25)
                    or targets[0].period != OFFICIAL_EVAL_CUTOFF
                ):
                    raise ValueError(f"official split boundary mismatch: {train_key}")
                if any(
                    target.period != OFFICIAL_EVAL_CUTOFF + timedelta(days=index)
                    for index, target in enumerate(targets)
                ):
                    raise ValueError(f"official eval date gap: {eval_key}")
                observations = [Observation(row.period, row.actual) for row in history]
                per_series: dict[tuple[str, int | str, str], MetricAccumulator] = {}
                for method in METHODS:
                    points = forecast(
                        method, observations, OFFICIAL_EVAL_CUTOFF, HORIZON_DAYS
                    )
                    for step, (point, target) in enumerate(
                        zip(points, targets, strict=True), start=1
                    ):
                        if point.period != target.period:
                            raise ValueError("official prediction date mismatch")
                        _record(per_series, method, step, target, point.quantity)
                for metric_key, accumulator in per_series.items():
                    pooled.setdefault(metric_key, MetricAccumulator())
                    pooled[metric_key].count += accumulator.count
                    pooled[metric_key].absolute_error += accumulator.absolute_error
                    pooled[metric_key].actual_total += accumulator.actual_total
                count += 1
                yield from _metrics_rows(per_series, train_key, "official_eval")
            if count != 50_000:
                raise ValueError(f"expected 50,000 eval series, found {count}")

        series_sha = _write_gzip_rows(output_path, fields, rows())
    finally:
        con.close()
    pooled_path = output_dir / "official_eval_pooled_metrics.csv"
    pooled_sha = _write_csv(
        pooled_path,
        (
            "phase",
            "method",
            "horizon_step",
            "stockout_stratum",
            "paired_observations",
            "mae",
            "wape_percent",
        ),
        _metrics_rows(pooled, None, "official_eval"),
    )
    result = {
        "phase": "official_evaluation_final_report",
        "dataset_revision": DATASET_REVISION,
        "protocol_config_sha256": protocol_sha,
        "candidate": candidate,
        "official_eval_profile": data_profile["eval_structure"],
        "forecast_methods_reported": [method.value for method in METHODS],
        "series_count": 50_000,
        "forecast_horizon_days": HORIZON_DAYS,
        "target": "sale_amount (globally normalized observed retail sales)",
        "series_metrics_sha256": series_sha,
        "pooled_metrics_sha256": pooled_sha,
        "runtime_seconds": round(time.perf_counter() - start, 6),
        "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "candidate_selected_or_tuned_from_official_eval": False,
        "limitations": [
            "Normalized retail sales are not restaurant ingredient demand or physical kilograms.",
            "Sales during recorded stockouts are censored; latent demand was not reconstructed.",
            "Stockout-stratified metrics are descriptive and use future labels only after forecasting.",
            "No production forecast default or procurement policy was changed.",
        ],
    }
    _write_json(output_dir / "official_eval_run.json", result)
    manifest = _write_artifact_manifest(
        output_dir,
        phase="official_evaluation_final_report",
        artifact_names=(
            "protocol.json",
            "candidate.json",
            "validation_series_metrics.csv.gz",
            "validation_pooled_metrics.csv",
            "official_eval_attempt_01.json",
            "official_eval_preflight_failure_series_metrics.csv.gz",
            "official_eval_series_metrics.csv.gz",
            "official_eval_pooled_metrics.csv",
        ),
    )
    result["artifact_manifest_sha256"] = _sha256_file(
        output_dir / "artifact_manifest.json"
    )
    result["artifacts"] = manifest["artifacts"]
    _write_json(output_dir / "official_eval_run.json", result)
    return result


def main() -> None:
    root = Path(__file__).resolve().parents[4]
    default_data = root / "data/raw/freshretailnet-50k" / DATASET_REVISION
    default_output = (
        root / "data/processed/public-forecast-benchmark" / DATASET_REVISION
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "validate", "evaluate"))
    parser.add_argument("--data-dir", type=Path, default=default_data)
    parser.add_argument("--output-dir", type=Path, default=default_output)
    args = parser.parse_args()
    if args.command == "freeze":
        result = freeze_protocol(args.output_dir)
    elif args.command == "validate":
        result = run_validation(args.data_dir, args.output_dir)
    else:
        result = run_official_evaluation(args.data_dir, args.output_dir)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
