"""Independent artifact and acceptance checks for the frozen NW-021V run."""

import csv
import hashlib
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest

from api.policy_evaluation import StockLot
from api.policy_evaluation_v11_validation import (
    EXPECTED_CANDIDATE_ID,
    EXPECTED_CANDIDATE_SHA256,
    NORMAL_VALIDATION_SEEDS,
    PROTOCOL_VERSION,
    RISK_VALIDATION_SEEDS,
    VALIDATION_PROFILE_BY_SEED,
    VALIDATION_SEEDS,
    _candidate_policy,
    _copy_opening_lots,
    _expected_output,
    generate_validation_case,
)


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def _decimal(row: dict[str, str], key: str) -> Decimal:
    return Decimal(row[key])


def test_validation_partition_and_profile_assignment_are_frozen() -> None:
    assert PROTOCOL_VERSION == "1.1.0"
    assert VALIDATION_SEEDS == tuple(range(62, 72))
    assert NORMAL_VALIDATION_SEEDS == (62, 63, 64, 65)
    assert RISK_VALIDATION_SEEDS == (66, 67, 68, 69, 70, 71)
    assert VALIDATION_PROFILE_BY_SEED == {
        66: "demand_spike",
        67: "demand_spike",
        68: "demand_decrease_short_shelf",
        69: "demand_decrease_short_shelf",
        70: "supplier_pack_moq",
        71: "constrained_budget_confirmed_inbound",
    }
    with pytest.raises(ValueError, match="only validation seeds"):
        generate_validation_case(61)
    with pytest.raises(ValueError, match="only validation seeds"):
        generate_validation_case(72)


def test_candidate_configuration_matches_frozen_development_artifact() -> None:
    repo = Path(__file__).resolve().parents[3]
    candidate = json.loads(
        (
            repo
            / "data/processed/policy-evaluation/nw021a-v1.1.0/selected_candidate.json"
        ).read_text("utf-8")
    )
    policy = _candidate_policy(candidate)
    assert candidate["arm_id"] == EXPECTED_CANDIDATE_ID
    assert candidate["configuration_sha256"] == EXPECTED_CANDIDATE_SHA256
    assert policy.forecast_method.value == "trailing_7_day_mean"
    assert policy.lead_time_horizon is True
    assert policy.expiry_first_objective is False
    assert policy.terminal_stock_guard is False
    assert policy.shared_budget_allocator is True


def test_policy_arm_opening_lot_copy_cannot_mutate_paired_scenario() -> None:
    source = (
        StockLot(
            "SYN-RICE",
            uuid4(),
            date(2026, 1, 1),
            date(2026, 1, 20),
            Decimal("4.250"),
            Decimal(15000),
        ),
    )
    original_quantities = tuple(lot.quantity for lot in source)
    isolated = _copy_opening_lots(source)

    assert len(isolated) == len(source)
    assert tuple(lot.quantity for lot in isolated) == original_quantities
    if isolated:
        isolated[0].quantity += Decimal(1)
        assert source[0].quantity == original_quantities[0]


def test_validation_artifact_manifest_and_repeat_hashes_are_complete() -> None:
    output = _expected_output()
    manifest = json.loads((output / "artifact_manifest.json").read_text("utf-8"))
    assert len(manifest) >= 10
    primary = json.loads((output / "primary_results.json").read_text("utf-8"))
    for name, expected in manifest.items():
        if name == "scenario_manifest_files":
            actual = hashlib.sha256(
                json.dumps(
                    primary["scenario_manifest_sha256"],
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode()
            ).hexdigest()
        else:
            actual = hashlib.sha256((output / name).read_bytes()).hexdigest()
        assert actual == expected

    reproducibility = json.loads(
        (output / "reproducibility_check.json").read_text("utf-8")
    )
    assert reproducibility["status"] == "PASS"
    assert reproducibility["all_deterministic_output_hashes_equal"] is True
    assert reproducibility["first_pass_hashes"] == reproducibility["repeat_pass_hashes"]


def test_all_thirty_runs_and_each_validation_seed_are_present() -> None:
    output = _expected_output()
    status = _rows(output / "run_status.csv")
    assert len(status) == 30
    assert {int(row["seed"]) for row in status} == set(VALIDATION_SEEDS)
    assert {row["status"] for row in status} == {"COMPLETED"}
    assert {row["arm_id"] for row in status} == {
        "baseline-v1.0",
        "nirwaste-v1.0",
        EXPECTED_CANDIDATE_ID,
    }
    assert len(_rows(output / "per_seed_policy_results.csv")) == 30
    assert len(_rows(output / "per_seed_item_results.csv")) == 150
    assert len(_rows(output / "pooled_policy_results.csv")) == 9
    assert len(_rows(output / "pooled_item_results.csv")) == 45


def test_daily_ledger_budget_and_paired_input_invariants_independently() -> None:
    output = _expected_output()
    daily = _rows(output / "daily_outcomes.csv")
    assert len(daily) == 30 * 180 * 5
    demands: dict[tuple[str, str, str], str] = {}
    budgets: dict[tuple[str, str, str], int] = {}
    for row in daily:
        seed = row["seed"]
        period = row["period"]
        item = row["item_id"]
        physical_in = _decimal(row, "opening_physical_kg")
        receipt = _decimal(row, "received_kg")
        fulfilled = _decimal(row, "fulfilled_kg")
        expired = _decimal(row, "expired_kg")
        closing = _decimal(row, "closing_physical_kg")
        assert physical_in + receipt == fulfilled + expired + closing
        assert closing >= 0
        order = _decimal(row, "order_qty_kg")
        assert order >= 0
        if row["is_evaluation_day"] == "True":
            key = (seed, period, item)
            if key in demands:
                assert demands[key] == row["actual_demand_kg"]
            demands[key] = row["actual_demand_kg"]
        budget_key = (row["arm_id"], seed, period)
        budgets[budget_key] = budgets.get(budget_key, 0) + int(row["commitment_idr"])
    assert len(demands) == 10 * 60 * 5
    by_seed = {int(row["seed"]): int(row["daily_budget_idr"]) for row in daily}
    for (arm, seed, _period), commitment in budgets.items():
        assert commitment <= by_seed[int(seed)]


def test_pooled_metrics_recompute_from_per_seed_rows_and_gate_is_exact() -> None:
    output = _expected_output()
    per_seed = _rows(output / "per_seed_policy_results.csv")
    pooled = _rows(output / "pooled_policy_results.csv")
    primary = json.loads((output / "primary_results.json").read_text("utf-8"))
    assert primary["validation_outcome"] in {"PASS", "FAIL"}
    assert primary["completed_simulation_runs"] == 30
    assert primary["failed_simulation_runs"] == 0

    pools = {
        "risk_six": set(RISK_VALIDATION_SEEDS),
        "normal_four": set(NORMAL_VALIDATION_SEEDS),
        "all_ten": set(VALIDATION_SEEDS),
    }
    for arm in ("baseline-v1.0", "nirwaste-v1.0", EXPECTED_CANDIDATE_ID):
        for pool, seeds in pools.items():
            selected = [
                row
                for row in per_seed
                if row["arm_id"] == arm and int(row["seed"]) in seeds
            ]
            target = next(
                row for row in pooled if row["arm_id"] == arm and row["stratum"] == pool
            )
            demand = sum((_decimal(row, "demand_kg") for row in selected), Decimal(0))
            fulfilled = sum(
                (_decimal(row, "fulfilled_kg") for row in selected), Decimal(0)
            )
            waste = sum(
                (_decimal(row, "expiry_waste_kg") for row in selected), Decimal(0)
            )
            assert demand == _decimal(target, "demand_kg")
            assert fulfilled == _decimal(target, "fulfilled_kg")
            assert waste == _decimal(target, "expiry_waste_kg")

    candidate_rows = [row for row in pooled if row["arm_id"] == EXPECTED_CANDIDATE_ID]
    risk = next(row for row in candidate_rows if row["stratum"] == "risk_six")
    normal = next(row for row in candidate_rows if row["stratum"] == "normal_four")
    all_ten = next(row for row in candidate_rows if row["stratum"] == "all_ten")
    assert _decimal(risk, "expiry_waste_kg") < _decimal(
        risk, "baseline_expiry_waste_kg"
    )
    assert all(
        Decimal(row["fulfillment_delta_vs_baseline_pp"]) >= Decimal("-1.00")
        for row in (risk, normal, all_ten)
    )
    assert all(row["critical_invariant_violations"] == "0" for row in candidate_rows)
    assert (
        primary["candidate_acceptance"]["status"]
        == primary["frozen_policy_gate_outcome"]
    )
    if primary["independent_validation_integrity"] != "INTACT":
        assert primary["validation_outcome"] == "FAIL"


def test_validation_scenarios_have_expected_partition_provenance() -> None:
    output = _expected_output()
    manifests = json.loads((output / "scenario_manifests.json").read_text("utf-8"))
    assert len(manifests) == 10
    by_seed = {int(row["seed"]): row for row in manifests}
    assert set(by_seed) == set(VALIDATION_SEEDS)
    for seed in NORMAL_VALIDATION_SEEDS:
        assert by_seed[seed]["stratum"] == "normal"
        assert by_seed[seed]["provenance"] == "synthetic"
    for seed, profile in VALIDATION_PROFILE_BY_SEED.items():
        assert by_seed[seed]["profile"] == profile
        assert by_seed[seed]["stratum"] == "expiry_risk"
    assert all(row["target_kind"] == "simulated_demand" for row in manifests)
    assert all(row["public_dataset_inputs"] is False for row in manifests)
