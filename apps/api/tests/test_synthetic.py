import csv
import hashlib
import json
from datetime import timedelta

import pytest

from api.synthetic import (
    EVALUATION_DAYS,
    HISTORICAL_DAYS,
    INGREDIENTS,
    PERIOD_DAYS,
    generate_scenario,
    write_scenario,
)


def test_same_seed_reproduces_paired_policy_inputs_and_files(tmp_path) -> None:
    first = generate_scenario(seed=42)
    second = generate_scenario(seed=42)

    assert first == second
    first_manifest = write_scenario(first, tmp_path / "first")
    second_manifest = write_scenario(second, tmp_path / "second")
    repeated_manifest = write_scenario(first, tmp_path / "first")
    assert first_manifest["dataset_sha256"] == second_manifest["dataset_sha256"]
    assert first_manifest == repeated_manifest
    assert first_manifest["files"] == second_manifest["files"]


def test_approved_evaluation_seeds_are_supported_and_vary() -> None:
    scenarios = [generate_scenario(seed=seed) for seed in range(42, 52)]

    assert [scenario.seed for scenario in scenarios] == list(range(42, 52))
    assert len({scenario.historical_demand for scenario in scenarios}) == 10


def test_seed_and_period_boundaries_are_valid() -> None:
    scenario = generate_scenario()

    assert len(scenario.ingredients) == 5
    assert PERIOD_DAYS == 180
    assert len(scenario.historical_demand) == 5 * HISTORICAL_DAYS == 600
    assert len(scenario.evaluation_demand) == 5 * EVALUATION_DAYS == 300
    assert min(point.day_index for point in scenario.historical_demand) == 0
    assert max(point.day_index for point in scenario.historical_demand) == 119
    assert min(point.day_index for point in scenario.evaluation_demand) == 120
    assert max(point.day_index for point in scenario.evaluation_demand) == 179
    assert (
        scenario.historical_demand[-1].period + timedelta(days=1)
        == scenario.evaluation_demand[0].period
    )


def test_scenario_keys_units_values_and_provenance_are_valid() -> None:
    scenario = generate_scenario()
    points = scenario.historical_demand + scenario.evaluation_demand
    ids = [point.record_id for point in points]
    keys = [(point.location_id, point.item_id, point.period) for point in points]
    item_ids = {ingredient.item_id for ingredient in INGREDIENTS}

    assert len(item_ids) == 5
    assert len(ids) == len(set(ids)) == 900
    assert len(keys) == len(set(keys)) == 900
    assert {point.item_id for point in points} == item_ids
    assert all(
        point.period == scenario.start_date + timedelta(days=point.day_index)
        for point in points
    )
    assert all(point.quantity >= 0 for point in points)
    assert all(point.quantity.as_tuple().exponent == -3 for point in points)
    assert all(point.unit == "kg" for point in points)
    assert all(point.target_kind == "simulated_demand" for point in points)
    assert all(point.availability_flag is None for point in points)
    assert all(point.source_id == scenario.source_id for point in points)
    assert scenario.source_id.startswith("synthetic-scenario-v")


def test_supplier_terms_and_initial_batches_are_referentially_valid() -> None:
    scenario = generate_scenario()
    item_ids = {ingredient.item_id for ingredient in scenario.ingredients}
    supplier_keys = [
        (term.location_id, term.item_id)
        for term in scenario.supplier_terms
        if term.active
    ]

    assert len(supplier_keys) == len(set(supplier_keys)) == 5
    assert len({term.term_id for term in scenario.supplier_terms}) == 5
    assert {term.item_id for term in scenario.supplier_terms} == item_ids
    assert all(term.lead_days >= 0 for term in scenario.supplier_terms)
    assert all(
        term.pack_qty > 0 and term.min_order_qty >= 0
        for term in scenario.supplier_terms
    )
    assert all(
        term.shelf_life_days > 0 and term.unit_cost_idr >= 0
        for term in scenario.supplier_terms
    )
    assert len(scenario.initial_batches) == 10
    assert len({batch.batch_id for batch in scenario.initial_batches}) == 10
    assert all(batch.item_id in item_ids for batch in scenario.initial_batches)
    assert all(
        batch.opening_qty > 0 and batch.unit == "kg"
        for batch in scenario.initial_batches
    )
    assert all(
        batch.received_on < batch.expiry_on for batch in scenario.initial_batches
    )
    shelf_life_by_item = {
        term.item_id: term.shelf_life_days for term in scenario.supplier_terms
    }
    assert all(
        batch.expiry_on - batch.received_on
        == timedelta(days=shelf_life_by_item[batch.item_id])
        for batch in scenario.initial_batches
    )
    assert all(batch.eligibility == "eligible" for batch in scenario.initial_batches)
    assert all(
        batch.source_id == scenario.source_id for batch in scenario.initial_batches
    )


def test_written_manifest_and_csv_provenance(tmp_path) -> None:
    scenario = generate_scenario()
    manifest = write_scenario(scenario, tmp_path / "scenario")
    destination = tmp_path / "scenario"

    assert manifest["provenance"] == "synthetic"
    assert manifest["public_dataset_inputs"] is False
    assert manifest["demand_is_latent"] is True
    assert manifest["seed"] == 42
    assert manifest["period_days"] == 180
    assert manifest["historical_days"] == 120
    assert manifest["evaluation_days"] == 60
    assert manifest["demand_rows"] == 900
    written_manifest = json.loads((destination / "manifest.json").read_text())
    assert written_manifest == manifest
    dataset_digest = hashlib.sha256()
    for name, details in sorted(written_manifest["files"].items()):
        raw = (destination / name).read_bytes()
        assert details["size_bytes"] == len(raw)
        assert details["sha256"] == hashlib.sha256(raw).hexdigest()
        dataset_digest.update(name.encode("utf-8") + b"\0" + raw)
    assert dataset_digest.hexdigest() == written_manifest["dataset_sha256"]
    with (destination / "evaluation_demand.csv").open(
        newline="", encoding="utf-8"
    ) as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 300
    assert {row["target_kind"] for row in rows} == {"simulated_demand"}
    assert {row["source_id"] for row in rows} == {scenario.source_id}


def test_invalid_seed_is_rejected() -> None:
    with pytest.raises(ValueError, match="non-negative integer"):
        generate_scenario(seed=-1)
    with pytest.raises(ValueError, match="non-negative integer"):
        generate_scenario(seed=True)
