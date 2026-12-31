"""Frozen-harness independent validation for NW-021V2."""

from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import random
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from api import policy_evaluation_v11 as development
from api import policy_evaluation_v11_validation as shared
from api.forecasting import ForecastMethod
from api.policy_evaluation import ExperimentalPolicy, simulate_policy

PROTOCOL_VERSION = "1.2.0"
PROTOCOL_BASE_SHA256 = (
    "824a73b647d4f4b5a253bfd6ebc02d09e6e58473d1cd4a1d2fdb8c87783bcbdd"
)
VALIDATION_SEEDS = tuple(range(72, 82))
NORMAL_SEEDS = tuple(range(72, 76))
RISK_SEEDS = tuple(range(76, 82))
PROFILE_BY_SEED = {
    76: "demand_spike",
    77: "demand_spike",
    78: "demand_decrease_short_shelf",
    79: "demand_decrease_short_shelf",
    80: "supplier_pack_moq",
    81: "constrained_budget_confirmed_inbound",
}
CANDIDATE_ID = "FACTORIAL:daily_seasonal_naive_lag_7-lead-review-current-objective-stock-guard-priority-budget"
CANDIDATE_SHA256 = "04658a749e775a773e2617af2eeff2bdae6181279d7c9b11f360b882f400ff30"
OUTPUT_RELATIVE = Path("data/processed/policy-evaluation/nw021v2-v1.2.0")
EVALUATION_START = "### NW-021V2 frozen protocol (2026-12-22)"
EVALUATION_RESULTS = "### NW-021V2 validation results"
SOURCE_PATHS = (
    "apps/api/src/api/policy_evaluation.py",
    "apps/api/src/api/policy_evaluation_v11.py",
    "apps/api/src/api/policy_evaluation_v11_validation.py",
    "apps/api/src/api/policy_evaluation_v12_validation.py",
    "apps/api/src/api/forecasting.py",
    "apps/api/src/api/procurement.py",
    "apps/api/src/api/risk_engine.py",
    "apps/api/src/api/synthetic.py",
    "apps/api/tests/test_policy_evaluation_v12_validation.py",
    "apps/api/uv.lock",
    "docs/engineering/TESTING_STRATEGY.md",
    "data/processed/policy-evaluation/nw021a-v1.1.0-corrected/selected_candidate.json",
    "data/processed/policy-evaluation/nw021a-v1.1.0-corrected/artifact_manifest.json",
)


def repository() -> Path:
    return Path(__file__).resolve().parents[4]


def output_dir() -> Path:
    return repository() / OUTPUT_RELATIVE


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def canonical_hash(value: Mapping[str, object]) -> str:
    return sha256_bytes(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    )


def corrected_candidate() -> tuple[dict[str, Any], ExperimentalPolicy]:
    path = (
        repository()
        / "data/processed/policy-evaluation/nw021a-v1.1.0-corrected/selected_candidate.json"
    )
    candidate = json.loads(path.read_text("utf-8"))
    claimed = candidate.get("configuration_sha256")
    body = {
        key: value for key, value in candidate.items() if key != "configuration_sha256"
    }
    if (
        candidate.get("arm_id") != CANDIDATE_ID
        or claimed != CANDIDATE_SHA256
        or canonical_hash(body) != CANDIDATE_SHA256
        or candidate.get("protocol_configuration_sha256") != PROTOCOL_BASE_SHA256
        or candidate.get("experimental_policy")
        != {
            "forecast_method": "daily_seasonal_naive_lag_7",
            "lead_time_horizon": True,
            "expiry_first_objective": False,
            "terminal_stock_guard": True,
            "shared_budget_allocator": False,
        }
    ):
        raise ValueError(
            "corrected development candidate identity or configuration failed"
        )
    raw = candidate["experimental_policy"]
    policy = ExperimentalPolicy(
        forecast_method=ForecastMethod(raw["forecast_method"]),
        lead_time_horizon=raw["lead_time_horizon"],
        expiry_first_objective=raw["expiry_first_objective"],
        terminal_stock_guard=raw["terminal_stock_guard"],
        shared_budget_allocator=raw["shared_budget_allocator"],
    )
    return candidate, policy


def verify_historical_evidence() -> dict[str, object]:
    root = repository() / "data/processed/policy-evaluation"
    verified: dict[str, dict[str, str]] = {}
    for dirname in (
        "results",
        "nw021a-v1.1.0",
        "nw021a-v1.1.0-corrected",
        "nw021v-v1.1.0",
    ):
        directory = root / dirname
        manifest = json.loads((directory / "artifact_manifest.json").read_text("utf-8"))
        verified_files: dict[str, str] = {}
        for name, expected in manifest.items():
            if name == "scenario_manifest_files":
                primary = json.loads(
                    (directory / "primary_results.json").read_text("utf-8")
                )
                actual = sha256_bytes(
                    json.dumps(
                        primary["scenario_manifest_sha256"],
                        sort_keys=True,
                        separators=(",", ":"),
                    ).encode()
                )
            else:
                actual = sha256_file(directory / name)
            if actual != expected:
                raise ValueError(f"historical artifact hash mismatch: {dirname}/{name}")
            verified_files[name] = actual
        verified[dirname] = verified_files
    corrected = json.loads(
        (root / "nw021a-v1.1.0-corrected/primary_results.json").read_text("utf-8")
    )
    candidate = json.loads(
        (root / "nw021a-v1.1.0-corrected/selected_candidate.json").read_text("utf-8")
    )
    old_v = json.loads((root / "nw021v-v1.1.0/primary_results.json").read_text("utf-8"))
    historical_candidate = json.loads(
        (root / "nw021a-v1.1.0/selected_candidate.json").read_text("utf-8")
    )
    result_seed_sets: dict[str, list[int]] = {}
    for dirname in (
        "results",
        "nw021a-v1.1.0",
        "nw021v-v1.1.0",
        "nw021a-v1.1.0-corrected",
    ):
        with (root / dirname / "per_seed_policy_results.csv").open(
            newline="", encoding="utf-8"
        ) as stream:
            result_seed_sets[dirname] = sorted(
                {int(row["seed"]) for row in csv.DictReader(stream)}
            )
    original_docs = (repository() / "docs/data/EVALUATION.md").read_text("utf-8")
    original_section = original_docs.split("### NW-021R read-only policy diagnosis", 1)[
        0
    ]
    if (
        corrected.get("development_outcome") != "PASS"
        or corrected.get("completed_simulation_runs") != 560
        or corrected.get("failed_simulation_runs") != 0
        or candidate.get("arm_id") != CANDIDATE_ID
        or candidate.get("configuration_sha256") != CANDIDATE_SHA256
        or old_v.get("validation_outcome") != "FAIL"
        or historical_candidate.get("configuration_sha256")
        != "fdf5e991adb89a13dc946dbe5b172ead3273b8b2713c1fde71461382f7b8a2cb"
        or result_seed_sets["results"] != list(range(42, 52))
        or result_seed_sets["nw021a-v1.1.0"] != list(range(52, 62))
        or result_seed_sets["nw021v-v1.1.0"] != list(range(62, 72))
        or result_seed_sets["nw021a-v1.1.0-corrected"] != list(range(52, 62))
        or "**FAIL**" not in original_section
        or not (root / "nw021v-v1.1.0/execution_correction.json").is_file()
    ):
        raise ValueError(
            "NW-021 historical evidence or corrected candidate verification failed"
        )
    return {
        "artifact_file_hashes": verified,
        "original_nw021_outcome": "FAIL",
        "historical_nw021a_candidate_preserved": "fdf5e991adb89a13dc946dbe5b172ead3273b8b2713c1fde71461382f7b8a2cb",
        "nw021v_outcome": old_v["validation_outcome"],
        "nw021v_invalid_execution_evidence_preserved": True,
        "nw021v_corrected_descriptive_replay_preserved": True,
        "available_result_seed_sets": result_seed_sets,
        "corrected_nw021a_runs": corrected["completed_simulation_runs"],
        "corrected_candidate_sha256": candidate["configuration_sha256"],
    }


def scenario_fingerprint(case: development.DevelopmentCase) -> str:
    files = development._scenario_files(case)
    value: dict[str, object] = {
        "files": {
            name: sha256_bytes(content) for name, content in sorted(files.items())
        },
        "seed": case.seed,
        "profile": case.profile,
        "stratum": case.stratum,
        "daily_budget_idr": case.daily_budget_idr,
        "parameters": case.parameters,
    }
    return canonical_hash(value)


def _stream(seed: int, name: str) -> random.Random:
    material = f"nirwaste-policy-eval-1.1.0:validation:{seed}:{name}".encode()
    value = int.from_bytes(hashlib.sha256(material).digest()[:8], "big")
    return random.Random(value)


@contextmanager
def _development_partition(
    seeds: tuple[int, ...], normal: tuple[int, ...], risk: tuple[int, ...]
) -> Iterator[None]:
    saved = (
        development.DEVELOPMENT_SEEDS,
        development.NORMAL_SEEDS,
        development.RISK_SEEDS,
        development.PROFILE_BY_SEED,
        development._stream,
    )
    development.DEVELOPMENT_SEEDS = seeds
    development.NORMAL_SEEDS = normal
    development.RISK_SEEDS = risk
    development.PROFILE_BY_SEED = {seed: PROFILE_BY_SEED[seed] for seed in risk}
    development._stream = _stream
    try:
        yield
    finally:
        (
            development.DEVELOPMENT_SEEDS,
            development.NORMAL_SEEDS,
            development.RISK_SEEDS,
            development.PROFILE_BY_SEED,
            development._stream,
        ) = saved


def _generate_case(seed: int) -> development.DevelopmentCase:
    if seed not in VALIDATION_SEEDS:
        raise ValueError(
            "NW-021V2 may generate only frozen validation seeds 72 through 81"
        )
    with _development_partition(VALIDATION_SEEDS, NORMAL_SEEDS, RISK_SEEDS):
        return development.generate_development_case(seed)


def _isolated_run(
    case: development.DevelopmentCase,
    arm_id: str,
    experimental: ExperimentalPolicy | None,
) -> tuple[tuple[Any, ...], Any, str]:
    before = scenario_fingerprint(case)
    daily, summary = simulate_policy(
        case.scenario,
        "baseline"
        if experimental is None and arm_id == "baseline-v1.0"
        else "nirwaste",
        daily_budget_idr=case.daily_budget_idr,
        experimental=experimental,
        confirmed_inbound=copy.deepcopy(case.confirmed_inbound),
        opening_lots_at_evaluation=copy.deepcopy(case.opening_lots),
    )
    development._validate_simulation(case, daily)
    after = scenario_fingerprint(case)
    if before != after:
        raise AssertionError(
            f"canonical scenario mutated during {arm_id} seed {case.seed}"
        )
    return daily, summary, before


def _arms(
    policy: ExperimentalPolicy,
) -> tuple[tuple[str, str, ExperimentalPolicy | None], ...]:
    return (
        ("baseline-v1.0", "baseline", None),
        ("nirwaste-v1.0", "nirwaste", None),
        (CANDIDATE_ID, "nirwaste", policy),
    )


def preflight() -> dict[str, object]:
    _, candidate = corrected_candidate()
    arms = _arms(candidate)
    runs = 0
    fingerprints: dict[str, str] = {}
    cases = [
        development.generate_development_case(seed)
        for seed in development.DEVELOPMENT_SEEDS
    ]
    for case in cases:
        before = scenario_fingerprint(case)
        for arm_id, _, experimental in arms:
            _, _, fingerprint = _isolated_run(case, arm_id, experimental)
            if fingerprint != before:
                raise AssertionError(
                    f"input fingerprint changed for {arm_id} seed {case.seed}"
                )
            fingerprints[f"{case.seed}:{arm_id}"] = fingerprint
            runs += 1

    stress = development.generate_development_case(56)
    order_results: dict[str, dict[str, tuple[tuple[Any, ...], Any]]] = {}
    for order in (
        (0, 1, 2),
        (0, 2, 1),
        (1, 0, 2),
        (1, 2, 0),
        (2, 0, 1),
        (2, 1, 0),
    ):
        label = "-".join(arms[index][0] for index in order)
        order_results[label] = {}
        for index in order:
            arm_id, _, experimental = arms[index]
            daily, summary, _ = _isolated_run(stress, arm_id, experimental)
            order_results[label][arm_id] = (daily, summary)
    for index, (arm_id, _, _) in enumerate(arms):
        standalone, standalone_summary, _ = _isolated_run(
            stress, arm_id, arms[index][2]
        )
        for results in order_results.values():
            daily, summary = results[arm_id]
            if daily != standalone or summary != standalone_summary:
                raise AssertionError(
                    f"policy result depends on execution order: {arm_id}"
                )

    fixtures = shared.run_fixtures()
    coverage = shared.run_coverage_oracle()
    if len(fixtures) != 8 or any(row["status"] != "PASS" for row in fixtures):
        raise AssertionError("one or more frozen deterministic stress fixtures failed")
    if coverage.get("status") != "PASS":
        raise AssertionError("frozen COV oracle failed")
    result: dict[str, object] = {
        "status": "PASS",
        "development_seeds_used": list(development.DEVELOPMENT_SEEDS),
        "policy_runs": runs,
        "standalone_paired_and_all_permutations_match": True,
        "input_fingerprint_count": len(fingerprints),
        "input_fingerprints_sha256": canonical_hash(fingerprints),
        "fixtures_passed": len(fixtures),
        "coverage_oracle": coverage,
        "candidate_configuration_sha256": CANDIDATE_SHA256,
        "holdout_scenarios_generated": False,
    }
    result["preflight_sha256"] = canonical_hash(result)
    return result


def _protocol_config(
    preflight_record: dict[str, object], source_hashes: dict[str, str]
) -> dict[str, object]:
    body: dict[str, object] = {
        "protocol": "NW-021V2",
        "protocol_version": PROTOCOL_VERSION,
        "base_methodology": "owner-approved NW-021P v1.1.0",
        "base_protocol_configuration_sha256": PROTOCOL_BASE_SHA256,
        "validation_seeds": list(VALIDATION_SEEDS),
        "normal_seeds": list(NORMAL_SEEDS),
        "expiry_risk_seeds": list(RISK_SEEDS),
        "profile_map": {
            str(seed): profile for seed, profile in PROFILE_BY_SEED.items()
        },
        "policy_arms": ["baseline-v1.0", "nirwaste-v1.0", CANDIDATE_ID],
        "candidate_configuration_sha256": CANDIDATE_SHA256,
        "candidate_policy": {
            "forecast_method": "daily_seasonal_naive_lag_7",
            "lead_time_horizon": True,
            "expiry_first_objective": False,
            "terminal_stock_guard": True,
            "shared_budget_allocator": False,
        },
        "generator_version": development.GENERATOR_VERSION,
        "forecast_version": development.FORECASTER_VERSION,
        "scenario_stream_namespace": "nirwaste-policy-eval-1.1.0:validation:{seed}:{stream_name}",
        "input_isolation": "deep-copy opening StockLot and confirmed PendingOrder for every policy execution; hash canonical scenario before and after every call",
        "metrics_and_acceptance": {
            "risk_waste": "strictly less than baseline pooled expiry waste",
            "fulfillment_degradation_max_percentage_points": "1.00",
            "critical_invariant_violations": 0,
            "zero_baseline_waste": "relative reduction UNDEFINED; strict risk-waste gate not evaluable and cannot pass",
            "aggregation": "v1.1.0 pooled normal-four, expiry-risk-six, all-ten, per-seed and per-item rules unchanged",
            "fixtures": "all eight deterministic stress fixtures and COV must pass",
        },
        "repeat_policy": "replay exactly the saved frozen scenarios with unchanged code; require identical canonical artifact hashes",
        "development_preflight": preflight_record,
        "historical_evidence": verify_historical_evidence(),
        "source_sha256": source_hashes,
        "prior_use_review": {
            "available_git_refs": ["main", "origin/main"],
            "available_git_commit_count": 1,
            "repository_text_exact_seed_identifiers_found": 0,
            "known_result_seed_sets": {
                "original_nw021": [42, 43, 44, 45, 46, 47, 48, 49, 50, 51],
                "nw021a": [52, 53, 54, 55, 56, 57, 58, 59, 60, 61],
                "nw021v": [62, 63, 64, 65, 66, 67, 68, 69, 70, 71],
            },
            "scope_limit": "This establishes no prior use in available repository text, Git refs, or listed artifacts; it cannot rule out external or removed local experiments.",
        },
    }
    body["protocol_configuration_sha256"] = canonical_hash(body)
    return body


def _protocol_document_hash() -> str:
    text = (repository() / "docs/data/EVALUATION.md").read_text("utf-8")
    if EVALUATION_START not in text:
        raise ValueError("NW-021V2 frozen protocol section is missing")
    section = text.split(EVALUATION_START, 1)[1]
    if EVALUATION_RESULTS in section:
        section = section.split(EVALUATION_RESULTS, 1)[0]
    return sha256_bytes((EVALUATION_START + section).encode())


def _source_hashes() -> dict[str, str]:
    repo = repository()
    return {path: sha256_file(repo / path) for path in SOURCE_PATHS}


def freeze() -> str:
    target = output_dir()
    if target.exists():
        raise FileExistsError(
            f"refusing to overwrite NW-021V2 artifact directory: {target}"
        )
    corrected_candidate()
    preflight_record = preflight()
    target.mkdir(parents=True, exist_ok=False)
    (target / "preflight.json").write_text(
        json.dumps(preflight_record, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    sources = _source_hashes()
    config = _protocol_config(preflight_record, sources)
    config_bytes = (json.dumps(config, indent=2, sort_keys=True) + "\n").encode()
    (target / "config.json").write_bytes(config_bytes)
    candidate_path = (
        repository()
        / "data/processed/policy-evaluation/nw021a-v1.1.0-corrected/selected_candidate.json"
    )
    candidate_bytes = candidate_path.read_bytes()
    (target / "selected_candidate.json").write_bytes(candidate_bytes)
    freeze_record: dict[str, object] = {
        "status": "frozen-before-validation-scenario-generation",
        "frozen_at_utc": datetime.now(UTC).isoformat(),
        "protocol_configuration_sha256": config["protocol_configuration_sha256"],
        "config_json_sha256": sha256_bytes(config_bytes),
        "candidate_file_sha256": sha256_bytes(candidate_bytes),
        "source_sha256": sources,
        "protocol_document_section_sha256": _protocol_document_hash(),
        "preflight_sha256": preflight_record["preflight_sha256"],
        "validation_scenarios_created": False,
        "validation_outcomes_created": False,
    }
    freeze_record["freeze_manifest_sha256"] = canonical_hash(freeze_record)
    (target / "freeze_manifest.json").write_text(
        json.dumps(freeze_record, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    verify_freeze()
    return str(freeze_record["freeze_manifest_sha256"])


def verify_freeze() -> str:
    target = output_dir()
    freeze_path = target / "freeze_manifest.json"
    freeze_record = json.loads(freeze_path.read_text("utf-8"))
    claimed_freeze = freeze_record.pop("freeze_manifest_sha256")
    if canonical_hash(freeze_record) != claimed_freeze:
        raise ValueError("NW-021V2 freeze manifest hash mismatch")
    if (
        freeze_record["validation_scenarios_created"] is not False
        or freeze_record["validation_outcomes_created"] is not False
    ):
        raise ValueError("NW-021V2 freeze was not recorded before generation")
    config = json.loads((target / "config.json").read_text("utf-8"))
    claimed_config = config["protocol_configuration_sha256"]
    config_body = {
        key: value
        for key, value in config.items()
        if key != "protocol_configuration_sha256"
    }
    if (
        config.get("candidate_configuration_sha256") != CANDIDATE_SHA256
        or config.get("validation_seeds") != list(VALIDATION_SEEDS)
        or config.get("profile_map")
        != {str(seed): profile for seed, profile in PROFILE_BY_SEED.items()}
    ):
        raise ValueError("NW-021V2 candidate or seed assignment changed after freeze")
    preflight_record = json.loads((target / "preflight.json").read_text("utf-8"))
    claimed_preflight = preflight_record.pop("preflight_sha256")
    if canonical_hash(preflight_record) != claimed_preflight:
        raise ValueError("NW-021V2 preflight artifact hash mismatch")
    if claimed_preflight != freeze_record["preflight_sha256"]:
        raise ValueError("NW-021V2 preflight differs from freeze manifest")
    if canonical_hash(config_body) != claimed_config:
        raise ValueError("NW-021V2 protocol configuration hash mismatch")
    if freeze_record["protocol_configuration_sha256"] != claimed_config:
        raise ValueError("NW-021V2 freeze/config hash mismatch")
    if _source_hashes() != freeze_record["source_sha256"]:
        raise ValueError("NW-021V2 frozen implementation source changed")
    if _protocol_document_hash() != freeze_record["protocol_document_section_sha256"]:
        raise ValueError("NW-021V2 frozen protocol documentation changed")
    if sha256_file(target / "config.json") != freeze_record["config_json_sha256"]:
        raise ValueError("NW-021V2 config file hash mismatch")
    if (
        sha256_file(target / "selected_candidate.json")
        != freeze_record["candidate_file_sha256"]
    ):
        raise ValueError("NW-021V2 candidate file hash mismatch")
    return str(claimed_freeze)


@contextmanager
def _run_context(
    target: Path,
    cases: list[development.DevelopmentCase],
    policy: ExperimentalPolicy,
) -> Iterator[list[dict[str, object]]]:
    """Temporarily configure shared v1.1 result arithmetic for the v2 partition."""
    repo = repository()
    candidate_copy = target / ".candidate-source"
    candidate_dir = candidate_copy / "data/processed/policy-evaluation/nw021a-v1.1.0"
    candidate_dir.mkdir(parents=True, exist_ok=True)
    (candidate_dir / "selected_candidate.json").write_bytes(
        (target / "selected_candidate.json").read_bytes()
    )
    saved = {
        "repository": shared._repository,
        "candidate_policy": shared._candidate_policy,
        "candidate_id": shared.EXPECTED_CANDIDATE_ID,
        "candidate_hash": shared.EXPECTED_CANDIDATE_SHA256,
        "seeds": shared.VALIDATION_SEEDS,
        "normal": shared.NORMAL_VALIDATION_SEEDS,
        "risk": shared.RISK_VALIDATION_SEEDS,
        "profiles": shared.VALIDATION_PROFILE_BY_SEED,
        "simulate": shared.simulate_policy,
    }
    by_scenario = {id(case.scenario): case for case in cases}
    trace: list[dict[str, object]] = []
    original_simulate = shared.simulate_policy

    def isolated_simulate(
        scenario: Any, simulator_policy: Literal["baseline", "nirwaste"], **kwargs: Any
    ) -> Any:
        case = by_scenario[id(scenario)]
        before = scenario_fingerprint(case)
        kwargs["opening_lots_at_evaluation"] = copy.deepcopy(
            kwargs.get("opening_lots_at_evaluation", ())
        )
        kwargs["confirmed_inbound"] = copy.deepcopy(kwargs.get("confirmed_inbound", ()))
        result = original_simulate(scenario, simulator_policy, **kwargs)
        after = scenario_fingerprint(case)
        trace.append(
            {
                "seed": case.seed,
                "policy": simulator_policy,
                "arm": CANDIDATE_ID
                if kwargs.get("experimental") is not None
                else simulator_policy,
                "canonical_input_sha256_before": before,
                "canonical_input_sha256_after": after,
                "opening_lots_isolated": all(
                    isolated is not original
                    for isolated, original in zip(
                        kwargs["opening_lots_at_evaluation"],
                        case.opening_lots,
                        strict=True,
                    )
                ),
                "confirmed_inbound_isolated": all(
                    isolated is not original
                    for isolated, original in zip(
                        kwargs["confirmed_inbound"], case.confirmed_inbound, strict=True
                    )
                ),
            }
        )
        if before != after:
            raise AssertionError(
                f"canonical input changed in {simulator_policy} seed {case.seed}"
            )
        return result

    shared._repository = lambda: candidate_copy
    shared._candidate_policy = lambda _candidate: policy
    shared.EXPECTED_CANDIDATE_ID = CANDIDATE_ID
    shared.EXPECTED_CANDIDATE_SHA256 = CANDIDATE_SHA256
    shared.VALIDATION_SEEDS = VALIDATION_SEEDS
    shared.NORMAL_VALIDATION_SEEDS = NORMAL_SEEDS
    shared.RISK_VALIDATION_SEEDS = RISK_SEEDS
    shared.VALIDATION_PROFILE_BY_SEED = PROFILE_BY_SEED
    shared.simulate_policy = isolated_simulate
    try:
        yield trace
    finally:
        shared._repository = saved["repository"]
        shared._candidate_policy = saved["candidate_policy"]
        shared.EXPECTED_CANDIDATE_ID = saved["candidate_id"]
        shared.EXPECTED_CANDIDATE_SHA256 = saved["candidate_hash"]
        shared.VALIDATION_SEEDS = saved["seeds"]
        shared.NORMAL_VALIDATION_SEEDS = saved["normal"]
        shared.RISK_VALIDATION_SEEDS = saved["risk"]
        shared.VALIDATION_PROFILE_BY_SEED = saved["profiles"]
        shared.simulate_policy = saved["simulate"]
        if candidate_copy.exists():
            import shutil

            shutil.rmtree(candidate_copy)
    del repo


def run_validation() -> dict[str, object]:
    freeze_hash = verify_freeze()
    target = output_dir()
    allowed = {
        "config.json",
        "selected_candidate.json",
        "preflight.json",
        "freeze_manifest.json",
    }
    if {path.name for path in target.iterdir()} != allowed:
        raise FileExistsError(
            "NW-021V2 output changed before validation; refusing to run"
        )
    _, candidate = corrected_candidate()
    cases = [_generate_case(seed) for seed in VALIDATION_SEEDS]
    scenario_manifests = [development._persist_scenario(case, target) for case in cases]
    manifest_hashes: dict[int, str] = {}
    for row in scenario_manifests:
        seed = row.get("seed")
        digest = row.get("dataset_sha256")
        if (
            isinstance(seed, bool)
            or not isinstance(seed, int)
            or not isinstance(digest, str)
        ):
            raise TypeError("generated scenario manifest has invalid identity or hash")
        manifest_hashes[seed] = digest
    trace_start = datetime.now(UTC).isoformat()
    with _run_context(target, cases, candidate) as trace:
        evaluated = shared._evaluate(cases, manifest_hashes)
        primary_trace_count = len(trace)
        try:
            reproducibility = shared._verify_repeated(
                evaluated, manifest_hashes, target
            )
            repeat_error: str | None = None
        except (AssertionError, OSError, TypeError, ValueError) as exc:
            reproducibility = {"status": "FAIL", "error_type": type(exc).__name__}
            repeat_error = f"{type(exc).__name__}: {exc}"
        data_hashes = shared._materialize_data_artifacts(
            evaluated, manifest_hashes, target
        )

    isolation_trace = {
        "started_at_utc": trace_start,
        "record_count_including_replay": len(trace),
        "primary_record_count": primary_trace_count,
        "all_inputs_unchanged": all(
            row["canonical_input_sha256_before"] == row["canonical_input_sha256_after"]
            for row in trace
        ),
        "all_mutable_inputs_isolated": all(
            row["opening_lots_isolated"] and row["confirmed_inbound_isolated"]
            for row in trace
        ),
        "records": trace,
    }
    (target / "input_isolation_trace.json").write_text(
        json.dumps(isolation_trace, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    (target / "scenario_manifests.json").write_text(
        json.dumps(scenario_manifests, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    (target / "reproducibility_check.json").write_text(
        json.dumps(reproducibility, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    complete = (
        len(evaluated["run_status"]) == 30
        and primary_trace_count == 30
        and len(trace) == 60
        and all(row["status"] == "COMPLETED" for row in evaluated["run_status"])
        and isolation_trace["all_inputs_unchanged"] is True
        and isolation_trace["all_mutable_inputs_isolated"] is True
        and reproducibility.get("status") == "PASS"
    )
    summary: dict[str, object] = {
        "protocol": "NW-021V2",
        "protocol_version": PROTOCOL_VERSION,
        "protocol_configuration_sha256": json.loads(
            (target / "config.json").read_text()
        )["protocol_configuration_sha256"],
        "freeze_manifest_sha256": freeze_hash,
        "validation_seeds": list(VALIDATION_SEEDS),
        "normal_seeds": list(NORMAL_SEEDS),
        "expiry_risk_seeds": list(RISK_SEEDS),
        "candidate_id": CANDIDATE_ID,
        "candidate_configuration_sha256": CANDIDATE_SHA256,
        "validation_integrity": "INTACT" if complete else "FAIL",
        "validation_outcome": evaluated["outcome"] if complete else "FAIL",
        "candidate_acceptance": evaluated["acceptance"].get(
            CANDIDATE_ID, {"status": "FAIL"}
        ),
        "completed_simulation_runs": len(evaluated["run_status"]),
        "failed_simulation_runs": sum(
            row["status"] == "FAILED" for row in evaluated["run_status"]
        ),
        "expected_simulation_runs": 30,
        "fixture_count": len(evaluated["fixtures"]),
        "fixtures_passed": sum(
            row["status"] == "PASS" for row in evaluated["fixtures"]
        ),
        "coverage_oracle": evaluated["coverage"],
        "pooled_results": evaluated["pooled"],
        "scenario_manifest_sha256": manifest_hashes,
        "data_output_hashes": data_hashes,
        "repeat_verification": reproducibility,
        "input_isolation": isolation_trace,
        "repeat_error": repeat_error,
        "production_promotion": False,
        "forecast_model_status": "provisional; public benchmark remains required",
    }
    (target / "primary_results.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    files = {
        path.name: sha256_file(path)
        for path in sorted(target.iterdir())
        if path.is_file() and path.name != "artifact_manifest.json"
    }
    files["scenario_manifest_files"] = sha256_bytes(
        json.dumps(manifest_hashes, sort_keys=True, separators=(",", ":")).encode()
    )
    (target / "artifact_manifest.json").write_text(
        json.dumps(files, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    if not complete:
        raise RuntimeError(
            "NW-021V2 validation integrity or reproducibility failed; evidence preserved"
        )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--preflight", action="store_true")
    group.add_argument("--freeze-only", action="store_true")
    group.add_argument("--verify-frozen", action="store_true")
    group.add_argument("--run", action="store_true")
    args = parser.parse_args()
    if args.preflight:
        print(json.dumps(preflight(), indent=2, sort_keys=True))
    elif args.freeze_only:
        print(f"NW-021V2 freeze SHA-256: {freeze()}")
    elif args.verify_frozen:
        print(f"Verified NW-021V2 freeze SHA-256: {verify_freeze()}")
    else:
        print(json.dumps(run_validation(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
