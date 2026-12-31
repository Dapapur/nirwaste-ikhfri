import hashlib
import json
from datetime import date, timedelta
from decimal import Decimal

import duckdb
import pytest

from api.forecasting import ForecastMethod, Observation, forecast
from api.public_forecast_benchmark import (
    DATASET_REVISION,
    PROTOCOL,
    MetricAccumulator,
    Target,
    _iter_paired_partitions,
    _iter_series,
    _score_one_series,
    canonical_sha256,
    freeze_protocol,
    verify_dataset,
    verify_source_files,
)


def _targets(start: date, values: list[str], stockout_days: set[int] | None = None):
    stockout_days = stockout_days or set()
    return [
        Target(start + timedelta(days=index), Decimal(value), index in stockout_days)
        for index, value in enumerate(values)
    ]


def test_protocol_hash_is_canonical_and_existing_freeze_cannot_change(tmp_path):
    frozen = freeze_protocol(tmp_path)
    assert frozen["config_sha256"] == canonical_sha256(PROTOCOL)
    assert json.loads((tmp_path / "protocol.json").read_text())["config"] == PROTOCOL
    assert freeze_protocol(tmp_path) == frozen

    path = tmp_path / "protocol.json"
    stored = json.loads(path.read_text())
    stored["config"]["horizon_days"] = 30
    path.write_text(json.dumps(stored))
    with pytest.raises(ValueError, match="refusing overwrite"):
        freeze_protocol(tmp_path)


def test_source_file_verification_checks_pinned_revision_size_and_hash(
    tmp_path, monkeypatch
):
    train = b"train"
    evaluation = b"evaluation"
    card = b"license: cc-by-4.0\n"
    files = {"train.parquet": train, "eval.parquet": evaluation}
    rows = []
    expected = {}
    for name, payload in files.items():
        (tmp_path / name).write_bytes(payload)
        digest = hashlib.sha256(payload).hexdigest()
        expected[name] = {"size_bytes": len(payload), "sha256": digest}
        rows.append(
            {
                "path": name,
                "size_bytes": len(payload),
                "sha256": digest,
                "source_lfs_sha256": digest,
            }
        )
    (tmp_path / "README.md").write_bytes(card)
    card_digest = hashlib.sha256(card).hexdigest()
    (tmp_path / "manifest.json").write_text(
        json.dumps(
            {
                "repository_revision": DATASET_REVISION,
                "official_source": "https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K",
                "dataset_license": "CC BY 4.0",
                "dataset_card_snapshot": {
                    "size_bytes": len(card),
                    "sha256": card_digest,
                },
                "files": rows,
            }
        )
    )
    monkeypatch.setattr(
        "api.public_forecast_benchmark.EXPECTED_MANIFEST_SHA256",
        hashlib.sha256((tmp_path / "manifest.json").read_bytes()).hexdigest(),
    )
    monkeypatch.setattr(
        "api.public_forecast_benchmark.EXPECTED_CARD_SHA256", card_digest
    )
    monkeypatch.setattr("api.public_forecast_benchmark.EXPECTED_FILES", expected)
    assert verify_source_files(tmp_path) == expected

    (tmp_path / "eval.parquet").write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum mismatch: eval.parquet"):
        verify_source_files(tmp_path)


def test_train_only_dataset_profile_does_not_open_evaluation_partition(
    tmp_path, monkeypatch
):
    profiled: list[str] = []
    monkeypatch.setattr(
        "api.public_forecast_benchmark.verify_source_files", lambda _path: {}
    )

    def profile(_connection, path, _expected):
        profiled.append(path.name)
        return {"rows": 1}

    monkeypatch.setattr("api.public_forecast_benchmark._profile_partition", profile)
    train_only = verify_dataset(tmp_path)
    assert profiled == ["train.parquet"]
    assert train_only["eval_structure"] is None

    profiled.clear()
    with_eval = verify_dataset(tmp_path, include_eval_structure=True)
    assert profiled == ["train.parquet", "eval.parquet"]
    assert with_eval["eval_structure"] == {"rows": 1}


def test_iter_series_keeps_adjacent_series_boundaries_isolated(tmp_path):
    path = tmp_path / "rows.parquet"
    con = duckdb.connect()
    try:
        con.execute(
            "CREATE TABLE t(city_id INTEGER, store_id INTEGER, product_id INTEGER, "
            "dt VARCHAR, sale_amount DOUBLE, stock_hour6_22_cnt INTEGER)"
        )
        con.executemany(
            "INSERT INTO t VALUES (?, ?, ?, ?, ?, ?)",
            [
                (1, 1, 10, "2024-01-01", 2.0, 0),
                (1, 1, 10, "2024-01-02", 3.0, 1),
                (1, 1, 11, "2024-01-01", 7.0, 0),
            ],
        )
        con.execute(f"COPY t TO '{path}' (FORMAT PARQUET)")
        cursor = con.execute(
            f"SELECT city_id,store_id,product_id,dt,sale_amount,stock_hour6_22_cnt "
            f"FROM read_parquet('{path}') ORDER BY city_id,store_id,product_id,dt"
        )
        grouped = list(_iter_series(cursor))
    finally:
        con.close()

    assert [key for key, _ in grouped] == [(1, 1, 10), (1, 1, 11)]
    assert [row.actual for row in grouped[0][1]] == [Decimal("2.0"), Decimal("3.0")]
    assert [row.actual for row in grouped[1][1]] == [Decimal("7.0")]


def test_train_and_eval_series_use_independent_duckdb_cursors(tmp_path):
    train_path = tmp_path / "train.parquet"
    eval_path = tmp_path / "eval.parquet"
    con = duckdb.connect()
    try:
        for name, rows in (
            (
                "train_rows",
                [
                    (1, 2, 10, "2024-01-01", 3.0, 0),
                    (1, 2, 10, "2024-01-02", 4.0, 0),
                    (1, 2, 11, "2024-01-01", 8.0, 0),
                ],
            ),
            (
                "eval_rows",
                [
                    (1, 2, 10, "2024-01-03", 5.0, 1),
                    (1, 2, 11, "2024-01-02", 9.0, 0),
                ],
            ),
        ):
            con.execute(
                f"CREATE TABLE {name}(city_id INTEGER,store_id INTEGER,"
                "product_id INTEGER,dt VARCHAR,sale_amount DOUBLE,"
                "stock_hour6_22_cnt INTEGER)"
            )
            con.executemany(f"INSERT INTO {name} VALUES (?,?,?,?,?,?)", rows)
            output = train_path if name == "train_rows" else eval_path
            con.execute(f"COPY {name} TO '{output}' (FORMAT PARQUET)")
        pairs = list(_iter_paired_partitions(con, train_path, eval_path))
    finally:
        con.close()

    assert [train[0] for train, _ in pairs] == [(1, 2, 10), (1, 2, 11)]
    assert [evaluation[0] for _, evaluation in pairs] == [(1, 2, 10), (1, 2, 11)]
    assert [row.actual for row in pairs[0][0][1]] == [Decimal("3.0"), Decimal("4.0")]
    assert [row.actual for row in pairs[0][1][1]] == [Decimal("5.0")]


def test_future_sales_are_not_forecast_inputs_and_stockout_is_diagnostic():
    start = date(2024, 5, 1)
    values = [str(value) for value in range(1, 22)]
    targets = _targets(start, values, {14, 15})
    cutoff = start + timedelta(days=14)
    history = [
        Observation(row.period, row.actual) for row in targets if row.period < cutoff
    ]
    with_future_rows = [Observation(row.period, row.actual) for row in targets]

    for method in ForecastMethod:
        expected = forecast(method, history, cutoff, 7)
        actual = forecast(method, with_future_rows, cutoff, 7)
        assert actual == expected

    original = _score_one_series(targets, (cutoff,))
    changed_status = [
        Target(row.period, row.actual, not row.stockout) for row in targets
    ]
    relabeled = _score_one_series(changed_status, (cutoff,))
    for method in ForecastMethod:
        assert (
            original[(method.value, "all", "all")].values()
            == relabeled[(method.value, "all", "all")].values()
        )
        assert original[(method.value, "all", "stockout")].count == 2
        assert relabeled[(method.value, "all", "non_stockout")].count == 2


def test_zero_sales_are_observations_and_zero_denominator_wape_is_undefined():
    target = Target(date(2024, 1, 1), Decimal(0), False)
    accumulator = MetricAccumulator()
    accumulator.add(target.actual, Decimal(0))
    count, mae, wape = accumulator.values()
    assert count == 1
    assert mae == Decimal(0)
    assert wape is None


def test_validation_forecasts_use_cutoff_history_and_exact_recursive_baselines():
    start = date(2024, 1, 1)
    targets = _targets(start, [str(value) for value in range(1, 16)])
    cutoff = start + timedelta(days=7)
    metrics = _score_one_series(targets, (cutoff,))

    # At the first validation date, the most recent observed value is 7.
    last = metrics[(ForecastMethod.LAST_OBSERVATION.value, "all", "all")]
    assert last.count == 7
    assert last.absolute_error == Decimal(28)

    # The lag-7 sequence exactly repeats 1..7 against actuals 8..14.
    seasonal = metrics[(ForecastMethod.SEASONAL_NAIVE.value, "all", "all")]
    assert seasonal.absolute_error == Decimal(49)

    # Recursive mean starts at 4 and appends predictions instead of actuals.
    mean = metrics[(ForecastMethod.TRAILING_MEAN.value, "all", "all")]
    assert mean.count == 7
    assert mean.absolute_error > Decimal(0)
