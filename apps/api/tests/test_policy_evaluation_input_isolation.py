"""Mutation and ordering regressions for paired procurement simulations."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from itertools import permutations
from typing import Any, Literal

import pytest

from api import policy_evaluation_v11 as development
from api import policy_evaluation_v11_validation as validation
from api.policy_evaluation import ExperimentalPolicy, ForecastMethod, simulate_policy


def _case_fingerprint(case: development.DevelopmentCase) -> str:
    files = development._scenario_files(case)
    payload: dict[str, object] = {
        "files": {
            name: hashlib.sha256(content).hexdigest()
            for name, content in sorted(files.items())
        },
        "seed": case.seed,
        "profile": case.profile,
        "stratum": case.stratum,
        "daily_budget_idr": case.daily_budget_idr,
        "parameters": case.parameters,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode()
    ).hexdigest()


def _arms() -> dict[
    str, tuple[Literal["baseline", "nirwaste"], ExperimentalPolicy | None]
]:
    candidate = json.loads(
        (
            validation._repository()
            / "data/processed/policy-evaluation/nw021a-v1.1.0-corrected/selected_candidate.json"
        ).read_text("utf-8")
    )
    raw = candidate["experimental_policy"]
    experimental = ExperimentalPolicy(
        forecast_method=ForecastMethod(raw["forecast_method"]),
        lead_time_horizon=raw["lead_time_horizon"],
        expiry_first_objective=raw["expiry_first_objective"],
        terminal_stock_guard=raw["terminal_stock_guard"],
        shared_budget_allocator=raw["shared_budget_allocator"],
    )
    return {
        "baseline-v1.0": ("baseline", None),
        "nirwaste-v1.0": ("nirwaste", None),
        candidate["arm_id"]: ("nirwaste", experimental),
    }


def _run_arm(
    case: development.DevelopmentCase,
    arm: tuple[Literal["baseline", "nirwaste"], ExperimentalPolicy | None],
):
    policy, experimental = arm
    return simulate_policy(
        case.scenario,
        policy,
        daily_budget_idr=case.daily_budget_idr,
        experimental=experimental,
        confirmed_inbound=case.confirmed_inbound,
        opening_lots_at_evaluation=validation._copy_opening_lots(case.opening_lots),
    )


def test_evaluation_harness_isolates_and_preserves_every_policy_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = development.generate_development_case(56)
    assert case.opening_lots
    before = _case_fingerprint(case)
    original_lots = tuple(
        (
            lot.item_id,
            lot.identity,
            lot.received_on,
            lot.expiry_on,
            lot.quantity,
            lot.unit_cost_idr,
            lot.eligibility,
        )
        for lot in case.opening_lots
    )
    real_simulate = validation.simulate_policy
    seen: list[tuple[str, object, str]] = []

    def deliberately_mutating_simulator(
        scenario: Any, policy: Literal["baseline", "nirwaste"], **kwargs: Any
    ) -> Any:
        lots = kwargs["opening_lots_at_evaluation"]
        assert (
            tuple(
                (
                    lot.item_id,
                    lot.identity,
                    lot.received_on,
                    lot.expiry_on,
                    lot.quantity,
                    lot.unit_cost_idr,
                    lot.eligibility,
                )
                for lot in lots
            )
            == original_lots
        )
        assert all(
            lot is not case.opening_lots[index] for index, lot in enumerate(lots)
        )
        assert _case_fingerprint(case) == before
        result = real_simulate(scenario, policy, **kwargs)
        if lots:
            lots[0].quantity = 0
            lots[0].expiry_on = lots[0].expiry_on.replace(day=1)
        after = _case_fingerprint(case)
        seen.append((policy, lots, after))
        return result

    monkeypatch.setattr(validation, "simulate_policy", deliberately_mutating_simulator)
    result = validation._evaluate([case], {case.seed: "regression-input-hash"})

    assert len(seen) == 3
    assert {policy for policy, _, _ in seen} == {arm[0] for arm in _arms().values()}
    assert len({id(container) for _, container, _ in seen}) == 3
    assert all(fingerprint == before for _, _, fingerprint in seen)
    assert _case_fingerprint(case) == before
    assert len(result["run_status"]) == 3
    assert all(row["status"] == "COMPLETED" for row in result["run_status"])


def test_policy_is_alone_paired_permuted_and_repeated_without_result_drift() -> None:
    case = development.generate_development_case(56)
    assert case.opening_lots
    before = _case_fingerprint(case)
    arms = _arms()
    names = tuple(arms)
    outcomes: dict[tuple[str, ...], dict[str, object]] = {}

    for order in (*tuple(permutations(names)), *((name,) for name in names)):
        selected: dict[str, object] = {}
        for name in order:
            daily, summary = _run_arm(case, arms[name])
            development._validate_simulation(case, daily)
            selected[name] = (daily, summary)
            assert _case_fingerprint(case) == before
        outcomes[order] = selected

    for name in names:
        standalone = outcomes[(name,)][name]
        for order, selected in outcomes.items():
            if name in order:
                assert selected[name] == standalone
    assert _case_fingerprint(case) == before


def test_case_fingerprint_covers_all_exogenous_inputs() -> None:
    case = development.generate_development_case(56)
    original = _case_fingerprint(case)
    changed = replace(case, daily_budget_idr=case.daily_budget_idr + 1)
    assert _case_fingerprint(changed) != original
