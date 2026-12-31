import csv
from pathlib import Path

from api.forecast_validation import evaluate_bundle

ROOT = Path(__file__).resolve().parents[3]
BUNDLE = ROOT / "data/processed/synthetic/seed-42-v1"


def test_seed42_rolling_origin_results_verify_provenance_and_horizon_rows(tmp_path):
    output = tmp_path / "results.csv"
    result = evaluate_bundle(BUNDLE, output)
    predictions_path = tmp_path / "results_PREDICTIONS.csv"

    assert result["provenance"] == "synthetic"
    assert result["target_kind"] == "simulated_demand"
    assert result["source_id"] == "synthetic-scenario-v1.0.0-seed-42"
    assert result["training_period"] == ["2026-01-01", "2026-04-30"]
    assert result["evaluation_period"] == ["2026-05-01", "2026-06-29"]
    assert result["origins_per_series"] == 60
    assert result["forecast_count"] == 5_985
    assert result["evaluation_horizon_days"] == 7
    limitations = result["limitations"]
    assert isinstance(limitations, list) and isinstance(limitations[0], str)
    assert "not establish public benchmark performance" in limitations[0]

    with output.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == result["metric_rows"]
    assert {row["target_kind"] for row in rows} == {"simulated_demand"}
    assert {row["unit"] for row in rows} == {"kg"}
    assert {row["method"] for row in rows} == {
        "last_observation_naive",
        "daily_seasonal_naive_lag_7",
        "trailing_7_day_mean",
    }
    assert {row["horizon_step"] for row in rows} == {
        "1",
        "2",
        "3",
        "4",
        "5",
        "6",
        "7",
        "all",
    }
    assert {row["item_id"] for row in rows} == {
        "SYN-RICE",
        "SYN-CHICKEN",
        "SYN-VEGETABLES",
        "SYN-EGGS",
        "SYN-MILK",
        "ALL",
    }
    with predictions_path.open(newline="", encoding="utf-8") as stream:
        predictions = list(csv.DictReader(stream))
    assert len(predictions) == result["forecast_count"]
    assert {row["source_id"] for row in predictions} == {
        "synthetic-scenario-v1.0.0-seed-42"
    }
    assert {row["provenance"] for row in predictions} == {"synthetic"}
    assert {row["target_kind"] for row in predictions} == {"simulated_demand"}
    assert all(row["forecast_date"] >= row["cutoff"] for row in predictions)
    repeated_output = tmp_path / "repeat.csv"
    evaluate_bundle(BUNDLE, repeated_output)
    assert repeated_output.read_bytes() == output.read_bytes()
    assert (
        tmp_path / "repeat_PREDICTIONS.csv"
    ).read_bytes() == predictions_path.read_bytes()
