"""One-time independent validation of the frozen NW-021P v1.1.0 candidate."""

from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import random
import tempfile
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from io import StringIO
from pathlib import Path
from typing import Any

from api import policy_evaluation_v11 as development
from api.forecasting import FORECASTER_VERSION, ForecastMethod
from api.policy_evaluation import ExperimentalPolicy, StockLot, simulate_policy
from api.policy_evaluation_v11 import (
    ITEM_PRIORITY,
    PERSISTED_CONFIG_SHA256,
    _gates,
    _original_artifact_hashes,
    _policy_row,
    _pooled_metrics,
    _scenario_summary_rows,
    _validate_simulation,
    _write_daily,
    generate_development_case,
    run_coverage_oracle,
    run_fixtures,
)
from api.synthetic import GENERATOR_VERSION

PROTOCOL_VERSION = "1.1.0"
VALIDATION_SEEDS = tuple(range(62, 72))
NORMAL_VALIDATION_SEEDS = tuple(range(62, 66))
RISK_VALIDATION_SEEDS = tuple(range(66, 72))
EXPECTED_CANDIDATE_ID = (
    "FACTORIAL:trailing_7_day_mean-lead-review-current-objective-"
    "no-stock-guard-shared-marginal"
)
EXPECTED_CANDIDATE_SHA256 = (
    "fdf5e991adb89a13dc946dbe5b172ead3273b8b2713c1fde71461382f7b8a2cb"
)
VALIDATION_PROFILE_BY_SEED = {
    66: "demand_spike",
    67: "demand_spike",
    68: "demand_decrease_short_shelf",
    69: "demand_decrease_short_shelf",
    70: "supplier_pack_moq",
    71: "constrained_budget_confirmed_inbound",
}
ZERO = development.ZERO
OUTPUT_RELATIVE = Path("data/processed/policy-evaluation/nw021v-v1.1.0")
RESULT_FILES = (
    "config.json",
    "scenario_manifests.json",
    "daily_outcomes.csv",
    "per_seed_policy_results.csv",
    "per_seed_item_results.csv",
    "pooled_item_results.csv",
    "pooled_policy_results.csv",
    "run_status.csv",
    "fixture_results.json",
    "primary_results.json",
)


def _canonical_hash(value: dict[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _repository() -> Path:
    return Path(__file__).resolve().parents[4]


def _expected_output() -> Path:
    return _repository() / OUTPUT_RELATIVE


def _candidate_policy(candidate: dict[str, Any]) -> ExperimentalPolicy:
    if candidate.get("arm_id") != EXPECTED_CANDIDATE_ID:
        raise ValueError("frozen candidate identifier does not match NW-021A")
    if candidate.get("protocol_configuration_sha256") != PERSISTED_CONFIG_SHA256:
        raise ValueError("candidate points to a different frozen protocol")
    if candidate.get("configuration_sha256") != EXPECTED_CANDIDATE_SHA256:
        raise ValueError("candidate configuration hash does not match NW-021A")
    raw = candidate.get("experimental_policy")
    if not isinstance(raw, dict):
        raise TypeError("candidate policy configuration is missing")
    expected = {
        "forecast_method": "trailing_7_day_mean",
        "lead_time_horizon": True,
        "expiry_first_objective": False,
        "terminal_stock_guard": False,
        "shared_budget_allocator": True,
    }
    if raw != expected:
        raise ValueError("candidate policy differs from the frozen NW-021A selection")
    return ExperimentalPolicy(
        forecast_method=ForecastMethod(raw["forecast_method"]),
        lead_time_horizon=raw["lead_time_horizon"],
        expiry_first_objective=raw["expiry_first_objective"],
        terminal_stock_guard=raw["terminal_stock_guard"],
        shared_budget_allocator=raw["shared_budget_allocator"],
    )


def _copy_opening_lots(lots: tuple[StockLot, ...]) -> tuple[StockLot, ...]:
    return tuple(copy.deepcopy(lot) for lot in lots)


def _verify_development_evidence() -> dict[str, object]:
    repo = _repository()
    dev = repo / "data/processed/policy-evaluation/nw021a-v1.1.0"
    protocol = json.loads((dev / "config.json").read_text("utf-8"))
    protocol_hash = protocol.pop("configuration_sha256")
    if (
        protocol.get("protocol_version") != PROTOCOL_VERSION
        or protocol_hash != PERSISTED_CONFIG_SHA256
        or _canonical_hash(protocol) != PERSISTED_CONFIG_SHA256
    ):
        raise ValueError("NW-021P frozen protocol verification failed")

    run = json.loads((dev / "primary_results.json").read_text("utf-8"))
    candidate = json.loads((dev / "selected_candidate.json").read_text("utf-8"))
    candidate_hash = candidate.pop("configuration_sha256")
    if (
        run.get("protocol_version") != PROTOCOL_VERSION
        or run.get("configuration_sha256") != PERSISTED_CONFIG_SHA256
        or run.get("development_outcome") != "PASS"
        or run.get("selected_candidate") != EXPECTED_CANDIDATE_ID
        or run.get("selected_candidate_configuration_sha256")
        != EXPECTED_CANDIDATE_SHA256
        or candidate_hash != EXPECTED_CANDIDATE_SHA256
        or _canonical_hash(candidate) != EXPECTED_CANDIDATE_SHA256
        or candidate.get("arm_id") != EXPECTED_CANDIDATE_ID
        or candidate.get("protocol_configuration_sha256") != PERSISTED_CONFIG_SHA256
        or run.get("validation_seeds_generated_or_inspected") is not False
    ):
        raise ValueError("NW-021A selected candidate or result verification failed")
    _candidate_policy({**candidate, "configuration_sha256": candidate_hash})
    source_fingerprint = candidate.get("source_fingerprint")
    if not isinstance(source_fingerprint, dict):
        raise TypeError("NW-021A source fingerprint is missing")
    evaluation_text = (repo / "docs/data/EVALUATION.md").read_text("utf-8")
    report_marker = (
        "\n### NW-021A development evaluation (2026-12-18; complete; development PASS)"
    )
    if report_marker not in evaluation_text:
        raise ValueError("NW-021A execution-time protocol snapshot is unavailable")
    evaluation_snapshot = evaluation_text.split(report_marker, 1)[0].rstrip() + "\n"
    source_paths = (
        repo / "apps/api/src/api/policy_evaluation.py",
        repo / "apps/api/src/api/policy_evaluation_v11.py",
        repo / "apps/api/src/api/forecasting.py",
        repo / "apps/api/src/api/procurement.py",
        repo / "apps/api/src/api/risk_engine.py",
        repo / "apps/api/src/api/synthetic.py",
        repo / "apps/api/uv.lock",
    )
    fingerprint = hashlib.sha256()
    for path in source_paths:
        fingerprint.update(
            str(path.relative_to(repo)).encode()
            + b"\0"
            + hashlib.sha256(path.read_bytes()).digest()
        )
    fingerprint.update(
        b"docs/data/EVALUATION.md\0"
        + hashlib.sha256(evaluation_snapshot.encode()).digest()
    )
    if fingerprint.hexdigest() != source_fingerprint.get(
        "source_manifest_sha256"
    ) or hashlib.sha256(
        (repo / "apps/api/uv.lock").read_bytes()
    ).hexdigest() != source_fingerprint.get("uv_lock_sha256"):
        raise ValueError("NW-021A frozen source fingerprint no longer matches")

    manifest_path = dev / "artifact_manifest.json"
    artifact_manifest = json.loads(manifest_path.read_text("utf-8"))
    if not artifact_manifest:
        raise ValueError("NW-021A artifact manifest is empty")
    verified_artifacts: dict[str, str] = {}
    for name, expected_hash in artifact_manifest.items():
        path = dev / name
        actual = _sha256(path)
        if actual != expected_hash:
            raise ValueError(f"NW-021A artifact checksum mismatch: {name}")
        verified_artifacts[name] = actual

    original_hashes = _original_artifact_hashes(
        repo / "data/processed/policy-evaluation"
    )
    original_text = (repo / "docs/data/EVALUATION.md").read_text("utf-8")
    if "### NW-021 measured primary result" not in original_text or (
        "**FAIL**"
        not in original_text[
            : original_text.find("### NW-021R read-only policy diagnosis")
        ]
    ):
        raise ValueError("original NW-021 FAIL outcome is not documented")
    validation_evidence = {
        "protocol_version": PROTOCOL_VERSION,
        "protocol_configuration_sha256": PERSISTED_CONFIG_SHA256,
        "selected_candidate": EXPECTED_CANDIDATE_ID,
        "candidate_configuration_sha256": EXPECTED_CANDIDATE_SHA256,
        "development_run_manifest_sha256": _sha256(manifest_path),
        "development_artifacts": verified_artifacts,
        "original_nw021_artifacts": original_hashes,
        "original_nw021_outcome": "FAIL",
        "validation_seeds_generated_or_inspected_before_freeze": False,
    }
    return validation_evidence


def _frozen_files() -> dict[str, str]:
    repo = _repository()
    dev = repo / "data/processed/policy-evaluation/nw021a-v1.1.0"
    paths = (
        repo / "apps/api/src/api/policy_evaluation.py",
        repo / "apps/api/src/api/policy_evaluation_v11.py",
        repo / "apps/api/src/api/policy_evaluation_v11_validation.py",
        repo / "apps/api/src/api/forecasting.py",
        repo / "apps/api/src/api/procurement.py",
        repo / "apps/api/src/api/risk_engine.py",
        repo / "apps/api/src/api/synthetic.py",
        repo / "apps/api/tests/test_policy_evaluation_v11_validation.py",
        repo / "apps/api/uv.lock",
        repo / "docs/data/EVALUATION.md",
    )
    result = {str(path.relative_to(repo)): _sha256(path) for path in paths}
    result[str((dev / "config.json").relative_to(repo))] = _sha256(dev / "config.json")
    result[str((dev / "selected_candidate.json").relative_to(repo))] = _sha256(
        dev / "selected_candidate.json"
    )
    result[str((dev / "artifact_manifest.json").relative_to(repo))] = _sha256(
        dev / "artifact_manifest.json"
    )
    return result


def freeze_validation(output: Path | None = None) -> str:
    target = output or _expected_output()
    if target.resolve() != _expected_output().resolve():
        raise ValueError("NW-021V freeze must use its isolated artifact directory")
    preflight_files = sorted(target.glob("freeze_manifest_preflight_*.json"))
    allowed_existing = {
        "config.json",
        "selected_candidate.json",
        "freeze_manifest.json",
        *(path.name for path in preflight_files),
    }
    previous_freeze_hash: str | None = None
    if target.exists():
        unexpected = {path.name for path in target.iterdir()} - allowed_existing
        if unexpected:
            raise FileExistsError(
                "NW-021V validation artifacts already exist; refusing to refreeze"
            )
        current_freeze_path = target / "freeze_manifest.json"
        if current_freeze_path.is_file():
            previous = json.loads(current_freeze_path.read_text("utf-8"))
            previous_freeze_hash = previous.get("freeze_manifest_sha256")
            next_number = len(preflight_files) + 1
            preflight_path = target / f"freeze_manifest_preflight_{next_number}.json"
            preflight_path.write_bytes(current_freeze_path.read_bytes())
    else:
        target.mkdir(parents=True, exist_ok=False)
    evidence = _verify_development_evidence()
    config = {
        "protocol": "NW-021P",
        "protocol_version": PROTOCOL_VERSION,
        "protocol_configuration_sha256": PERSISTED_CONFIG_SHA256,
        "validation_seeds": list(VALIDATION_SEEDS),
        "normal_seeds": list(NORMAL_VALIDATION_SEEDS),
        "expiry_risk_seeds": list(RISK_VALIDATION_SEEDS),
        "profile_map": {str(k): v for k, v in VALIDATION_PROFILE_BY_SEED.items()},
        "policy_arms": [
            "baseline-v1.0",
            "nirwaste-v1.0",
            EXPECTED_CANDIDATE_ID,
        ],
        "candidate_configuration_sha256": EXPECTED_CANDIDATE_SHA256,
        "forecast_version": FORECASTER_VERSION,
        "generator_version": GENERATOR_VERSION,
        "metrics_and_acceptance": "exactly protocol v1.1.0; no parameter override",
        "repeat_policy": "repeat identical frozen simulations using the same saved scenarios; compare canonical deterministic artifact hashes",
    }
    config_bytes = (json.dumps(config, indent=2, sort_keys=True) + "\n").encode()
    (target / "config.json").write_bytes(config_bytes)
    candidate_bytes = (
        _repository()
        / "data/processed/policy-evaluation/nw021a-v1.1.0/selected_candidate.json"
    ).read_bytes()
    (target / "selected_candidate.json").write_bytes(candidate_bytes)
    freeze = {
        "status": "frozen-before-validation-scenario-generation",
        "frozen_at_utc": datetime.now(UTC).isoformat(),
        "protocol_version": PROTOCOL_VERSION,
        "protocol_configuration_sha256": PERSISTED_CONFIG_SHA256,
        "selected_candidate": EXPECTED_CANDIDATE_ID,
        "candidate_configuration_sha256": EXPECTED_CANDIDATE_SHA256,
        "validation_seeds": list(VALIDATION_SEEDS),
        "development_evidence": evidence,
        "frozen_files": _frozen_files(),
        "config_json_sha256": hashlib.sha256(config_bytes).hexdigest(),
        "selected_candidate_file_sha256": hashlib.sha256(candidate_bytes).hexdigest(),
        "supersedes_freeze_manifest_sha256": previous_freeze_hash,
        "validation_scenarios_created": False,
        "validation_outcomes_created": False,
    }
    freeze_hash = _canonical_hash(freeze)
    freeze["freeze_manifest_sha256"] = freeze_hash
    (target / "freeze_manifest.json").write_text(
        json.dumps(freeze, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    return freeze_hash


def verify_validation_freeze(*, before_generation: bool = True) -> str:
    target = _expected_output()
    if not target.is_dir():
        raise FileNotFoundError("NW-021V freeze manifest is missing")
    freeze_path = target / "freeze_manifest.json"
    freeze = json.loads(freeze_path.read_text("utf-8"))
    expected_freeze_hash = freeze.pop("freeze_manifest_sha256")
    if _canonical_hash(freeze) != expected_freeze_hash:
        raise ValueError("NW-021V freeze manifest hash mismatch")
    if (
        freeze.get("validation_scenarios_created") is not False
        or freeze.get("validation_outcomes_created") is not False
    ):
        raise ValueError("NW-021V freeze was not recorded before scenario generation")
    config = json.loads((target / "config.json").read_text("utf-8"))
    if (
        config.get("protocol_configuration_sha256") != PERSISTED_CONFIG_SHA256
        or config.get("candidate_configuration_sha256") != EXPECTED_CANDIDATE_SHA256
        or config.get("validation_seeds") != list(VALIDATION_SEEDS)
    ):
        raise ValueError("NW-021V frozen configuration mismatch")
    for rel, expected_hash in freeze["frozen_files"].items():
        path = _repository() / rel
        if rel == "docs/data/EVALUATION.md":
            report = path.read_text("utf-8")
            marker = "\n### NW-021V independent validation"
            if marker in report:
                report = report.split(marker, 1)[0].rstrip() + "\n"
            actual = hashlib.sha256(report.encode()).hexdigest()
        else:
            actual = _sha256(path)
        correction_path = target / "execution_correction.json"
        corrected = {}
        if correction_path.is_file():
            correction = json.loads(correction_path.read_text("utf-8"))
            correction_hash = correction.pop("correction_manifest_sha256", None)
            if _canonical_hash(correction) != correction_hash:
                raise ValueError("execution correction manifest hash mismatch")
            if (
                correction.get("original_freeze_manifest_sha256")
                != expected_freeze_hash
                or correction.get("protocol_configuration_sha256")
                != PERSISTED_CONFIG_SHA256
                or correction.get("candidate_configuration_sha256")
                != EXPECTED_CANDIDATE_SHA256
            ):
                raise ValueError("execution correction references a different freeze")
            corrected = correction.get("changed_frozen_files", {})
        if actual != expected_hash and corrected.get(rel) != actual:
            raise ValueError(f"frozen validation input changed: {rel}")
    evidence = _verify_development_evidence()
    if evidence != freeze["development_evidence"]:
        raise ValueError("verified development evidence differs from freeze manifest")
    if before_generation and not (target / "execution_correction.json").is_file():
        allowed = {
            "config.json",
            "freeze_manifest.json",
            "selected_candidate.json",
        }
        actual_top = {p.name for p in target.iterdir()}
        previous_paths = sorted(target.glob("freeze_manifest_preflight_*.json"))
        if actual_top != allowed | {path.name for path in previous_paths}:
            raise RuntimeError("validation output changed before frozen preflight")
        previous_hashes: list[str] = []
        for previous_path in previous_paths:
            previous = json.loads(previous_path.read_text("utf-8"))
            prior_hash = previous.pop("freeze_manifest_sha256")
            if _canonical_hash(previous) != prior_hash:
                raise ValueError("prior preflight freeze record is inconsistent")
            previous_hashes.append(prior_hash)
        if (
            previous_hashes
            and freeze.get("supersedes_freeze_manifest_sha256") != previous_hashes[-1]
        ):
            raise ValueError(
                "current freeze does not supersede the latest preflight record"
            )
    return expected_freeze_hash


def _validation_stream(seed: int, name: str) -> random.Random:
    material = f"nirwaste-policy-eval-1.1.0:validation:{seed}:{name}".encode()
    stream_seed = int.from_bytes(hashlib.sha256(material).digest()[:8], "big")
    return random.Random(stream_seed)


def generate_validation_case(seed: int):
    """Generate one validation input using the frozen protocol's partition stream."""
    if seed not in VALIDATION_SEEDS:
        raise ValueError("NW-021V may generate only validation seeds 62 through 71")
    saved = (
        development.DEVELOPMENT_SEEDS,
        development.NORMAL_SEEDS,
        development.RISK_SEEDS,
        development.PROFILE_BY_SEED,
        development._stream,
    )
    development.DEVELOPMENT_SEEDS = VALIDATION_SEEDS
    development.NORMAL_SEEDS = NORMAL_VALIDATION_SEEDS
    development.RISK_SEEDS = RISK_VALIDATION_SEEDS
    development.PROFILE_BY_SEED = {
        seed_no: VALIDATION_PROFILE_BY_SEED[seed_no]
        for seed_no in RISK_VALIDATION_SEEDS
    }
    development._stream = _validation_stream
    try:
        return generate_development_case(seed)
    finally:
        (
            development.DEVELOPMENT_SEEDS,
            development.NORMAL_SEEDS,
            development.RISK_SEEDS,
            development.PROFILE_BY_SEED,
            development._stream,
        ) = saved


def _csv_bytes(records: list[dict[str, object]]) -> bytes:
    fields = list(records[0]) if records else ["metrics_status"]
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    output.seek(0)
    return output.read().encode("utf-8")


def _evaluate(cases: list[Any], manifest_hashes: dict[int, str]) -> dict[str, Any]:
    candidate = _candidate_policy(
        json.loads(
            (
                _repository()
                / "data/processed/policy-evaluation/nw021a-v1.1.0/selected_candidate.json"
            ).read_text("utf-8")
        )
    )
    arms: tuple[tuple[str, str, ExperimentalPolicy | None], ...] = (
        ("baseline-v1.0", "baseline", None),
        ("nirwaste-v1.0", "nirwaste", None),
        (EXPECTED_CANDIDATE_ID, "nirwaste", candidate),
    )
    run_status: list[dict[str, object]] = []
    daily_rows: list[tuple[str, str, Any]] = []
    summaries: list[Any] = []
    per_seed: list[dict[str, object]] = []
    item_rows: list[dict[str, object]] = []
    fixtures = run_fixtures()
    coverage = run_coverage_oracle()
    for case in cases:
        for arm_id, simulator_policy, experimental in arms:
            try:
                daily, summary = simulate_policy(
                    case.scenario,
                    simulator_policy,
                    daily_budget_idr=case.daily_budget_idr,
                    experimental=experimental,
                    confirmed_inbound=case.confirmed_inbound,
                    opening_lots_at_evaluation=_copy_opening_lots(case.opening_lots),
                )
                _validate_simulation(case, daily)
            except (
                AssertionError,
                ArithmeticError,
                RuntimeError,
                TypeError,
                ValueError,
            ) as exc:
                run_status.append(
                    {
                        "seed": case.seed,
                        "profile": case.profile,
                        "stratum": case.stratum,
                        "arm_id": arm_id,
                        "status": "FAILED",
                        "exception_type": type(exc).__name__,
                        "error": str(exc),
                        "input_manifest_sha256": manifest_hashes[case.seed],
                    }
                )
                continue
            run_status.append(
                {
                    "seed": case.seed,
                    "profile": case.profile,
                    "stratum": case.stratum,
                    "arm_id": arm_id,
                    "status": "COMPLETED",
                    "row_count": len(daily),
                    "critical_invariant_violations": summary.critical_invariant_violations,
                    "input_manifest_sha256": manifest_hashes[case.seed],
                }
            )
            summaries.append(replace(summary, policy=arm_id))
            daily_rows.extend((arm_id, case.stratum, row) for row in daily)
            summary_record, seed_items = _scenario_summary_rows(
                case, arm_id, daily, summary, manifest_hashes[case.seed]
            )
            item_rows.extend(seed_items)
            per_seed.append(summary_record)

    summaries_by_seed_arm = {(row.seed, row.policy): row for row in summaries}
    baseline_summaries = {
        row.seed: row for row in summaries if row.policy == "baseline-v1.0"
    }
    current_summaries = {
        row.seed: row for row in summaries if row.policy == "nirwaste-v1.0"
    }
    policy_rows: list[dict[str, object]] = []
    for case in cases:
        for arm_id, _, _ in arms:
            summary = summaries_by_seed_arm.get((case.seed, arm_id))
            if summary is None:
                continue
            policy_rows.append(
                _policy_row(
                    case.seed,
                    case.profile,
                    case.stratum,
                    arm_id,
                    summary,
                    baseline_summaries[case.seed],
                    current_summaries[case.seed],
                )
            )
    per_seed = policy_rows

    item_index = {(r["seed"], r["item_id"], r["arm_id"]): r for r in item_rows}
    for row in item_rows:
        base = item_index[(row["seed"], row["item_id"], "baseline-v1.0")]
        current = item_index[(row["seed"], row["item_id"], "nirwaste-v1.0")]
        demand = Decimal(str(row["demand_kg"]))
        rate = Decimal(str(row["fulfilled_kg"])) * 100 / demand if demand else None
        base_demand = Decimal(str(base["demand_kg"]))
        base_rate = (
            Decimal(str(base["fulfilled_kg"])) * 100 / base_demand
            if base_demand
            else None
        )
        current_demand = Decimal(str(current["demand_kg"]))
        current_rate = (
            Decimal(str(current["fulfilled_kg"])) * 100 / current_demand
            if current_demand
            else None
        )
        waste = Decimal(str(row["expiry_waste_kg"]))
        base_waste = Decimal(str(base["expiry_waste_kg"]))
        current_waste = Decimal(str(current["expiry_waste_kg"]))
        row.update(
            {
                "comparison_status": "AVAILABLE",
                "fulfillment_percent": str(rate) if rate is not None else "UNDEFINED",
                "fulfillment_delta_vs_baseline_pp": str(rate - base_rate)
                if rate is not None and base_rate is not None
                else "UNDEFINED",
                "fulfillment_delta_vs_nirwaste_pp": str(rate - current_rate)
                if rate is not None and current_rate is not None
                else "UNDEFINED",
                "baseline_expiry_waste_kg": str(base_waste),
                "nirwaste_expiry_waste_kg": str(current_waste),
                "waste_delta_vs_baseline_kg": str(waste - base_waste),
                "waste_reduction_vs_baseline_percent": str(
                    (base_waste - waste) * 100 / base_waste
                )
                if base_waste
                else "UNDEFINED",
            }
        )

    strata = {
        "risk_six": set(RISK_VALIDATION_SEEDS),
        "normal_four": set(NORMAL_VALIDATION_SEEDS),
        "all_ten": set(VALIDATION_SEEDS),
    }
    pooled: list[dict[str, object]] = []
    pooled_items: list[dict[str, object]] = []
    acceptance: dict[str, dict[str, object]] = {}
    for arm_id, _, _ in arms:
        rows_arm = [r for r in per_seed if r["arm_id"] == arm_id]
        rows_base = [r for r in per_seed if r["arm_id"] == "baseline-v1.0"]
        rows_current = [r for r in per_seed if r["arm_id"] == "nirwaste-v1.0"]
        group_metrics: dict[str, dict[str, object]] = {}
        for group, selected_seeds in strata.items():
            selected = [r for r in rows_arm if r["seed"] in selected_seeds]
            base = [r for r in rows_base if r["seed"] in selected_seeds]
            current = [r for r in rows_current if r["seed"] in selected_seeds]
            if not (len(selected) == len(base) == len(current) == len(selected_seeds)):
                metric = {
                    "arm_id": arm_id,
                    "stratum": group,
                    "metrics_status": "INCOMPLETE; no imputation",
                    "seed_count": len(selected),
                }
            else:
                metric = _pooled_metrics(selected, base, current, arm_id, group)
            pooled.append(metric)
            group_metrics[group] = metric
        if arm_id == EXPECTED_CANDIDATE_ID:
            candidate_complete = all(
                sum(
                    row["arm_id"] == required_arm and row["status"] == "COMPLETED"
                    for row in run_status
                )
                == len(VALIDATION_SEEDS)
                for required_arm, _, _ in arms
            )
            if candidate_complete:
                acceptance[arm_id] = _gates(
                    group_metrics["risk_six"],
                    group_metrics["normal_four"],
                    group_metrics["all_ten"],
                    fixtures_pass=all(r["status"] == "PASS" for r in fixtures)
                    and coverage["status"] == "PASS",
                    complete_runs=True,
                )
            else:
                acceptance[arm_id] = {
                    "status": "FAIL",
                    "reason": "incomplete policy/seed coverage; no imputation",
                    "completed_candidate_runs": sum(
                        row["arm_id"] == arm_id and row["status"] == "COMPLETED"
                        for row in run_status
                    ),
                    "expected_candidate_runs": len(VALIDATION_SEEDS),
                }
        for item_id in ITEM_PRIORITY:
            for group, selected_seeds in strata.items():
                selected = [
                    r
                    for r in item_rows
                    if r["arm_id"] == arm_id
                    and r["item_id"] == item_id
                    and r["seed"] in selected_seeds
                ]
                base_selected = [
                    r
                    for r in item_rows
                    if r["arm_id"] == "baseline-v1.0"
                    and r["item_id"] == item_id
                    and r["seed"] in selected_seeds
                ]
                current_selected = [
                    r
                    for r in item_rows
                    if r["arm_id"] == "nirwaste-v1.0"
                    and r["item_id"] == item_id
                    and r["seed"] in selected_seeds
                ]
                if not (
                    len(selected)
                    == len(base_selected)
                    == len(current_selected)
                    == len(selected_seeds)
                ):
                    pooled_items.append(
                        {
                            "item_id": item_id,
                            "arm_id": arm_id,
                            "stratum": group,
                            "metrics_status": "INCOMPLETE; no imputation",
                            "seed_count": len(selected),
                        }
                    )
                else:
                    pooled_items.append(
                        {
                            "item_id": item_id,
                            **_pooled_metrics(
                                selected,
                                base_selected,
                                current_selected,
                                arm_id,
                                group,
                            ),
                        }
                    )

    if any(row["status"] != "PASS" for row in fixtures) or coverage["status"] != "PASS":
        acceptance[EXPECTED_CANDIDATE_ID] = {
            "status": "FAIL",
            "reason": "frozen deterministic fixture failure",
        }
    candidate_gate = acceptance[EXPECTED_CANDIDATE_ID]
    outcome = "PASS" if candidate_gate["status"] == "PASS" else "FAIL"
    return {
        "cases": cases,
        "arms": arms,
        "run_status": run_status,
        "daily_rows": daily_rows,
        "per_seed": per_seed,
        "per_seed_items": item_rows,
        "pooled_items": pooled_items,
        "pooled": pooled,
        "acceptance": acceptance,
        "fixtures": fixtures,
        "coverage": coverage,
        "outcome": outcome,
    }


def _records_hash(records: list[dict[str, object]]) -> str:
    return hashlib.sha256(_csv_bytes(records)).hexdigest()


def _materialize_data_artifacts(
    evaluated: dict[str, Any],
    manifest_hashes: dict[int, str],
    target: Path,
) -> dict[str, str]:
    case_by_seed = {case.seed: case for case in evaluated["cases"]}
    arm_configs = {
        arm_id: experimental for arm_id, _, experimental in evaluated["arms"]
    }
    daily_path = target / "daily_outcomes.csv"
    _write_daily(
        daily_path,
        evaluated["daily_rows"],
        case_by_seed,
        manifest_hashes,
        arm_configs,
    )
    records = {
        "run_status.csv": evaluated["run_status"],
        "per_seed_policy_results.csv": evaluated["per_seed"],
        "per_seed_item_results.csv": evaluated["per_seed_items"],
        "pooled_item_results.csv": evaluated["pooled_items"],
        "pooled_policy_results.csv": evaluated["pooled"],
    }
    hashes = {"daily_outcomes.csv": _sha256(daily_path)}
    for filename, rows in records.items():
        content = _csv_bytes(rows)
        (target / filename).write_bytes(content)
        hashes[filename] = hashlib.sha256(content).hexdigest()
    fixture_content = (
        json.dumps(
            {
                "fixtures": evaluated["fixtures"],
                "coverage_oracle": evaluated["coverage"],
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )
    (target / "fixture_results.json").write_text(fixture_content, "utf-8")
    hashes["fixture_results.json"] = hashlib.sha256(
        fixture_content.encode()
    ).hexdigest()
    return hashes


def _verify_repeated(
    evaluated: dict[str, Any], manifest_hashes: dict[int, str], target: Path
) -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="nirwaste-nw021v-repeat-") as temporary:
        repeat_target = Path(temporary)
        second = _evaluate(evaluated["cases"], manifest_hashes)
        repeat_hashes = _materialize_data_artifacts(
            second, manifest_hashes, repeat_target
        )
    with tempfile.TemporaryDirectory(prefix="nirwaste-nw021v-first-") as temporary:
        first_hashes = _materialize_data_artifacts(
            evaluated, manifest_hashes, Path(temporary)
        )
    if first_hashes != repeat_hashes:
        raise AssertionError(
            "repeated frozen validation did not produce identical data hashes"
        )
    return {
        "status": "PASS",
        "same_saved_scenarios_replayed": True,
        "first_pass_hashes": first_hashes,
        "repeat_pass_hashes": repeat_hashes,
        "all_deterministic_output_hashes_equal": True,
    }


def run_validation() -> dict[str, object]:
    target = _expected_output()
    if (
        verify_validation_freeze(before_generation=False)
        != json.loads((target / "freeze_manifest.json").read_text("utf-8"))[
            "freeze_manifest_sha256"
        ]
    ):
        raise ValueError("validation freeze hash did not verify")
    output_files = set(RESULT_FILES) | {
        "artifact_manifest.json",
        "reproducibility_check.json",
    }
    output_files -= {"config.json"}
    if any((target / name).exists() for name in output_files):
        raise FileExistsError("validation results already exist; refusing a rerun")
    started = datetime.now(UTC).isoformat()
    cases = [generate_validation_case(seed) for seed in VALIDATION_SEEDS]
    scenario_manifests = [development._persist_scenario(case, target) for case in cases]
    manifest_hashes: dict[int, str] = {}
    for row in scenario_manifests:
        seed = row.get("seed")
        dataset_hash = row.get("dataset_sha256")
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise TypeError("validation scenario manifest has invalid seed")
        if not isinstance(dataset_hash, str):
            raise TypeError("validation scenario manifest has invalid dataset hash")
        manifest_hashes[seed] = dataset_hash
    evaluated = _evaluate(cases, manifest_hashes)
    reproducibility = _verify_repeated(evaluated, manifest_hashes, target)
    data_hashes = _materialize_data_artifacts(evaluated, manifest_hashes, target)
    config_hash = _sha256(target / "config.json")
    (target / "scenario_manifests.json").write_text(
        json.dumps(scenario_manifests, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    (target / "reproducibility_check.json").write_text(
        json.dumps(reproducibility, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    pooled = evaluated["pooled"]
    summary = {
        "protocol_version": PROTOCOL_VERSION,
        "protocol_configuration_sha256": PERSISTED_CONFIG_SHA256,
        "validation_configuration_sha256": config_hash,
        "freeze_manifest_sha256": verify_validation_freeze(before_generation=False),
        "started_at_utc": started,
        "validation_seeds": list(VALIDATION_SEEDS),
        "normal_seeds": list(NORMAL_VALIDATION_SEEDS),
        "expiry_risk_seeds": list(RISK_VALIDATION_SEEDS),
        "validation_outcome": (
            "FAIL"
            if (target / "execution_correction.json").is_file()
            else evaluated["outcome"]
        ),
        "frozen_policy_gate_outcome": evaluated["outcome"],
        "independent_validation_integrity": (
            "COMPROMISED; post-generation evaluation-harness correction"
            if (target / "execution_correction.json").is_file()
            else "INTACT"
        ),
        "candidate_acceptance": evaluated["acceptance"][EXPECTED_CANDIDATE_ID],
        "completed_simulation_runs": len(evaluated["run_status"]),
        "expected_simulation_runs": 30,
        "failed_simulation_runs": sum(
            row["status"] == "FAILED" for row in evaluated["run_status"]
        ),
        "fixture_count": len(evaluated["fixtures"]),
        "fixtures_passed": sum(
            row["status"] == "PASS" for row in evaluated["fixtures"]
        ),
        "coverage_oracle": evaluated["coverage"],
        "selected_candidate": EXPECTED_CANDIDATE_ID,
        "candidate_configuration_sha256": EXPECTED_CANDIDATE_SHA256,
        "pooled_results": pooled,
        "scenario_manifest_sha256": manifest_hashes,
        "data_output_hashes": data_hashes,
        "repeat_verification": reproducibility,
        "validation_seeds_previously_unopened": True,
        "production_promotion": False,
        "forecast_model_status": "provisional; no final model selection",
        "reproduction_command": "cd apps/api && /home/fahri/.local/bin/uv run --locked python -m api.policy_evaluation_v11_validation --run",
    }
    (target / "primary_results.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    files_to_manifest = {
        name: _sha256(target / name)
        for name in RESULT_FILES
        if (target / name).is_file()
    }
    files_to_manifest["freeze_manifest.json"] = _sha256(target / "freeze_manifest.json")
    if (target / "execution_correction.json").is_file():
        files_to_manifest["execution_correction.json"] = _sha256(
            target / "execution_correction.json"
        )
    for previous_freeze in sorted(target.glob("freeze_manifest_preflight_*.json")):
        files_to_manifest[previous_freeze.name] = _sha256(previous_freeze)
    files_to_manifest["scenario_manifest_files"] = hashlib.sha256(
        json.dumps(manifest_hashes, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    (target / "artifact_manifest.json").write_text(
        json.dumps(files_to_manifest, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze-only", action="store_true")
    mode.add_argument("--verify-frozen", action="store_true")
    mode.add_argument("--run", action="store_true")
    args = parser.parse_args()
    if args.freeze_only:
        print(f"NW-021V freeze SHA-256: {freeze_validation()}")
    elif args.verify_frozen:
        print(f"Verified NW-021V freeze SHA-256: {verify_validation_freeze()}")
    else:
        result = run_validation()
        print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
