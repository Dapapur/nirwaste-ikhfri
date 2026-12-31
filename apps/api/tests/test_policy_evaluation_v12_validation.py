"""Preflight and frozen-identity checks for NW-021V2."""

from decimal import Decimal

import pytest

from api import policy_evaluation_v11 as development
from api.policy_evaluation_v12_validation import (
    CANDIDATE_ID,
    CANDIDATE_SHA256,
    NORMAL_SEEDS,
    PROFILE_BY_SEED,
    RISK_SEEDS,
    VALIDATION_SEEDS,
    _generate_case,
    corrected_candidate,
    preflight,
    scenario_fingerprint,
    verify_historical_evidence,
)


def test_v2_holdout_partition_and_preassigned_profiles_are_exact() -> None:
    assert VALIDATION_SEEDS == tuple(range(72, 82))
    assert NORMAL_SEEDS == (72, 73, 74, 75)
    assert RISK_SEEDS == (76, 77, 78, 79, 80, 81)
    assert PROFILE_BY_SEED == {
        76: "demand_spike",
        77: "demand_spike",
        78: "demand_decrease_short_shelf",
        79: "demand_decrease_short_shelf",
        80: "supplier_pack_moq",
        81: "constrained_budget_confirmed_inbound",
    }
    with pytest.raises(ValueError, match="only frozen validation seeds"):
        _generate_case(71)
    with pytest.raises(ValueError, match="only frozen validation seeds"):
        _generate_case(82)


def test_corrected_candidate_full_hash_and_policy_are_frozen() -> None:
    candidate, policy = corrected_candidate()
    assert candidate["arm_id"] == CANDIDATE_ID
    assert candidate["configuration_sha256"] == CANDIDATE_SHA256
    assert policy.forecast_method.value == "daily_seasonal_naive_lag_7"
    assert policy.lead_time_horizon is True
    assert policy.expiry_first_objective is False
    assert policy.terminal_stock_guard is True
    assert policy.shared_budget_allocator is False


def test_all_historical_evidence_and_seed_partitions_verify() -> None:
    evidence = verify_historical_evidence()
    assert evidence["original_nw021_outcome"] == "FAIL"
    assert evidence["nw021v_outcome"] == "FAIL"
    assert evidence["corrected_candidate_sha256"] == CANDIDATE_SHA256
    seeds = evidence["available_result_seed_sets"]
    assert isinstance(seeds, dict)
    assert seeds["results"] == list(range(42, 52))
    assert seeds["nw021a-v1.1.0"] == list(range(52, 62))
    assert seeds["nw021v-v1.1.0"] == list(range(62, 72))
    assert seeds["nw021a-v1.1.0-corrected"] == list(range(52, 62))


def test_development_preflight_isolated_inputs_and_policy_order() -> None:
    result = preflight()
    assert result["status"] == "PASS"
    assert result["development_seeds_used"] == list(range(52, 62))
    assert result["policy_runs"] == 30
    assert result["standalone_paired_and_all_permutations_match"] is True
    assert result["fixtures_passed"] == 8
    coverage = result["coverage_oracle"]
    assert isinstance(coverage, dict)
    assert coverage["status"] == "PASS"
    assert result["holdout_scenarios_generated"] is False
    case = development.generate_development_case(56)
    before = scenario_fingerprint(case)
    case.opening_lots[0].quantity += Decimal("0.001")
    assert scenario_fingerprint(case) != before
