"""Owner-frozen NW-021A development-only synthetic policy evaluation."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import random
import subprocess
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from importlib.metadata import version
from io import StringIO
from itertools import product
from pathlib import Path
from typing import Any, Literal

from api.forecasting import FORECASTER_VERSION, ForecastMethod, Observation, forecast
from api.policy_evaluation import (
    ITEM_PRIORITY,
    ExperimentalPolicy,
    PendingOrder,
    StockLot,
    _baseline_order,
    _candidate_lots,
    _fulfill,
    _identity,
    _receive_and_expire,
    _State,
    simulate_policy,
)
from api.risk_engine import ForecastItemInput, ForecastPointInput, project_risk
from api.synthetic import (
    EVALUATION_DAYS,
    GENERATOR_VERSION,
    HISTORICAL_DAYS,
    PERIOD_DAYS,
    QUANTITY_SCALE,
    WEEK_PATTERN,
    Scenario,
    SupplierTerm,
    _render_files,
    generate_scenario,
)

PROTOCOL_VERSION = "1.1.0"
DEVELOPMENT_SEEDS = tuple(range(52, 62))
NORMAL_SEEDS = tuple(range(52, 56))
RISK_SEEDS = tuple(range(56, 62))
VALIDATION_SEEDS = tuple(range(62, 72))
START_DATE = date(2026, 1, 1)
SCORE_START = START_DATE + timedelta(days=HISTORICAL_DAYS)
ZERO = Decimal(0)
PERSISTED_CONFIG_SHA256 = (
    "824a73b647d4f4b5a253bfd6ebc02d09e6e58473d1cd4a1d2fdb8c87783bcbdd"
)
PERISHABLE_ITEMS = ("SYN-CHICKEN", "SYN-VEGETABLES", "SYN-EGGS", "SYN-MILK")
SHELF_LIFE_RANGES = {
    "SYN-RICE": (14, 30),
    "SYN-CHICKEN": (3, 7),
    "SYN-VEGETABLES": (2, 5),
    "SYN-EGGS": (7, 14),
    "SYN-MILK": (4, 9),
}
PROFILE_BY_SEED = {
    56: "demand_spike",
    57: "demand_spike",
    58: "demand_decrease_short_shelf",
    59: "demand_decrease_short_shelf",
    60: "supplier_pack_moq",
    61: "constrained_budget_confirmed_inbound",
}


@dataclass(frozen=True, slots=True)
class DevelopmentCase:
    seed: int
    profile: str
    stratum: str
    scenario: Scenario
    daily_budget_idr: int
    opening_lots: tuple[StockLot, ...]
    confirmed_inbound: tuple[PendingOrder, ...]
    parameters: dict[str, object]


def _configuration() -> dict[str, object]:
    return {
        "protocol": "NW-021P",
        "protocol_version": PROTOCOL_VERSION,
        "status": "owner-approved-frozen-development-only",
        "generator_version": GENERATOR_VERSION,
        "forecast_version": FORECASTER_VERSION,
        "development_seeds": list(DEVELOPMENT_SEEDS),
        "normal_seeds": list(NORMAL_SEEDS),
        "risk_seeds": list(RISK_SEEDS),
        "validation_seeds": list(VALIDATION_SEEDS),
        "validation_access": "forbidden-in-NW-021A",
        "profile_map": {str(seed): PROFILE_BY_SEED[seed] for seed in RISK_SEEDS},
        "period": {
            "start_date": START_DATE.isoformat(),
            "historical_days": HISTORICAL_DAYS,
            "scored_days": EVALUATION_DAYS,
            "quantity_precision_kg": "0.001",
            "target_kind": "simulated_demand",
            "provenance": "synthetic",
        },
        "random_stream": {
            "derivation": "first_8_bytes_big_endian_sha256",
            "template": "nirwaste-policy-eval-1.1.0:development:<seed>:<stream-name>",
            "sampling": "uniform inclusive integer bounds; continuous values use 0.01 increments",
            "stream_draw_order": {
                "profile": "one target item; all five items for spike/supplier/budget, four perishables for decrease",
                "demand_noise": "one hundredth-grid multiplier for spike/decrease only",
                "demand_event": "start offset, duration, multiplier in that order",
                "supplier_terms": "shelf life in canonical item order; supplier profiles then draw lead, pack multiple, MOQ packs per item",
                "opening_stock": "perishable target if selected, otherwise perishable item; factor then expiry offset",
                "confirmed_inbound": "item, arrival offset, pack count",
            },
            "streams": [
                "profile",
                "demand_noise",
                "demand_event",
                "supplier_terms",
                "opening_stock",
                "confirmed_inbound",
            ],
        },
        "scenario_parameters": {
            "normal": "generator 1.0.0 settings unchanged",
            "spike": {
                "start_offset": [7, 40],
                "multiplier": ["1.50", "2.00"],
                "duration_days": [1, 3],
            },
            "decrease": {
                "start_offset": [5, 35],
                "multiplier": ["0.40", "0.60"],
                "duration_days": [5, 10],
            },
            "noise_sigma_multiplier": {
                "range": ["1.00", "1.50"],
                "application": "scale each selected-item generated residual from weekday mean across history and evaluation; truncate at zero; quantize to 0.001 kg",
            },
            "shelf_life_days": {
                key: list(value) for key, value in SHELF_LIFE_RANGES.items()
            },
            "supplier_lead_days": "supplier profile: integer 1..min(4,shelf_life_days-1)",
            "pack_multiple": [1, 2],
            "minimum_order_whole_packs": [1, 3],
            "price": "generator 1.0.0 unit prices unchanged; integer IDR",
            "daily_budget_idr": {"normal": 500000, "seed_61": 250000},
            "budget_carryover": False,
            "scored_opening_stock": {
                "item_scope": "one perishable item per risk scenario",
                "factor_of_mean_times_lead_plus_review": ["0.50", "2.00"],
                "expiry_offset_scored_days": [1, 7],
                "availability": "added once as scenario opening stock at score start, after 120-day warmup; not a procurement receipt or production mutation",
            },
            "confirmed_inbound": {
                "seed_61_records": [1, 1],
                "arrival_offset_days": [1, 4],
                "quantity_packs": [1, 3],
                "expiry": "arrival date plus valid supplier shelf life",
                "physical_stock_before_arrival": False,
            },
            "priority": list(ITEM_PRIORITY),
            "event_order": [
                "expire",
                "receive_due_inbound",
                "procurement_decision",
                "fulfill_fefo",
                "record_latent_demand",
            ],
        },
        "policy_arms": {
            "controls": ["baseline-v1.0-unchanged", "nirwaste-v1.0-unchanged"],
            "isolated": ["F1", "F2", "H1", "O1", "S1", "B1"],
            "factorial": {
                "forecast": [method.value for method in ForecastMethod],
                "horizon": ["seven-day", "lead-days-plus-one-day-review"],
                "objective": ["approved", "expiry-first"],
                "terminal_stock_guard": [False, True],
                "allocator": ["operator-priority", "shared-marginal-unmet-per-IDR"],
                "count": 48,
            },
            "B1_tie_break": "operator priority then item ID",
            "B1_first_increment": "MOQ as indivisible whole-pack increment; later increments one pack",
            "S1_target": "one-day trailing mean; zero-order always remains available",
            "all_alternatives_research_only": True,
        },
        "metrics": {
            "fulfillment": "100 * pooled fulfilled kg / pooled simulated_demand kg; undefined if denominator zero",
            "fulfillment_tolerance_percentage_points": "-1.00",
            "expiry_waste": "scored-period expiry kg; terminal stock and post-horizon inbound excluded",
            "strict_waste_gate": "candidate pooled risk-stratum waste < baseline pooled risk-stratum waste",
            "zero_baseline": "relative reduction UNDEFINED; both-zero risk-stratum gate NOT EVALUABLE and cannot pass",
            "critical_invariants": 0,
            "report_pools": [
                "risk-six",
                "normal-four",
                "all-ten",
                "each-seed",
                "each-item",
            ],
            "paired_reporting": "per-seed deltas, median, range, negative outcomes; no omissions or reweighting",
            "selection": [
                "lowest pooled risk waste",
                "highest pooled risk fulfillment",
                "lowest terminal usable stock",
                "lowest commitment cost",
                "lexical configuration ID",
            ],
        },
        "deterministic_fixtures": [
            {
                "id": "demand_spike_future_leakage",
                "input": {
                    "demand_kg_per_day": 2,
                    "spike_kg_per_day": 8,
                    "base_days": 3,
                    "spike_days": 2,
                },
                "oracle": "future perturbation cannot change prior forecast/order; later cutoff can observe the occurred spike",
            },
            {
                "id": "demand_decrease_expiry_boundary",
                "input": {
                    "opening_kg": 8,
                    "expiry_offset_day": 4,
                    "demand_kg_by_day": [4, 1, 1, 1],
                },
                "oracle": {"fulfilled_kg": 7, "unmet_kg": 0, "expired_kg": 1},
            },
            {
                "id": "short_shelf_life_confirmed_inbound",
                "input": {
                    "opening_kg": 4,
                    "opening_expiry_day": 3,
                    "inbound_kg": 6,
                    "inbound_arrival_day": 1,
                    "inbound_expiry_day": 4,
                    "demand_kg_per_day": 2,
                    "days": 5,
                },
                "oracle": {
                    "fulfilled_kg": 8,
                    "unmet_kg": 2,
                    "expired_kg": 2,
                    "ending_kg": 0,
                },
            },
            {
                "id": "constrained_shared_budget",
                "input": {
                    "rice_kg_cap": 5,
                    "rice_pack_kg": 5,
                    "rice_moq_kg": 5,
                    "rice_idr_per_kg": 15000,
                    "chicken_kg_cap": 2,
                    "chicken_pack_kg": 2,
                    "chicken_moq_kg": 2,
                    "chicken_idr_per_kg": 45000,
                    "daily_budget_idr": 100000,
                    "priority": ["SYN-RICE", "SYN-CHICKEN"],
                },
                "oracle": {
                    "rice_order_kg": 5,
                    "chicken_order_kg": 0,
                    "commitment_idr": 75000,
                },
            },
            {
                "id": "supplier_lead_time",
                "input": {
                    "lead_days": 3,
                    "shelf_life_days": 7,
                    "opening_kg": 0,
                    "order_kg": 8,
                    "demand_kg_per_day": 2,
                    "days": 4,
                },
                "oracle": {"fulfilled_before_arrival_kg": 0, "arrival_offset_day": 3},
            },
            {
                "id": "minimum_order_infeasible",
                "input": {
                    "pack_kg": 1,
                    "moq_kg": 3,
                    "cap_kg": 2,
                    "forecast_shortage_kg": 2,
                },
                "oracle": {"order_kg": 0, "residual_shortage_kg": 2},
            },
            {
                "id": "confirmed_inbound_once",
                "input": {
                    "physical_opening_kg": 0,
                    "inbound_kg": 4,
                    "arrival_day": 2,
                    "demand_kg_by_day": [3, 3, 3],
                },
                "oracle": {
                    "received_kg": 4,
                    "arrival_day_fulfilled_kg": 3,
                    "ending_kg": 1,
                    "receipt_count": 1,
                },
            },
            {
                "id": "forecast_unavailable_is_not_zero",
                "input": {"forecast_status": "unavailable", "eligible_stock_kg": 4},
                "oracle": {"forecast_quantity": None, "recommendation_kg": None},
            },
        ],
        "acceptance": {
            "risk_waste": "candidate pooled expiry-risk waste strictly less than baseline; zero baseline never passes",
            "fulfillment_degradation_percentage_points_max": "1.00",
            "fulfillment_pools": ["risk-six", "normal-four", "all-ten"],
            "critical_invariant_violations": 0,
            "fixtures": "all eight frozen oracles and coverage oracle pass",
            "service_constraints": "budget, unit, caps, MOQ, pack, supplier lead and shelf-life invariants hold for every run",
        },
        "selection_gate": "at most one configuration; development gates only; no validation generation or final model selection",
        "public_benchmark_gate": "NW-005/NW-011 remain mandatory",
    }


def _canonical_hash(value: dict[str, object]) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def _stream(seed: int, name: str) -> random.Random:
    material = f"nirwaste-policy-eval-1.1.0:development:{seed}:{name}".encode()
    seed_value = int.from_bytes(hashlib.sha256(material).digest()[:8], "big")
    return random.Random(seed_value)


def _sample_hundredth(rng: random.Random, low: str, high: str) -> Decimal:
    low_tick = int(Decimal(low) * 100)
    high_tick = int(Decimal(high) * 100)
    return Decimal(rng.randint(low_tick, high_tick)) / Decimal(100)


def _quantity(value: Decimal) -> Decimal:
    return value.quantize(QUANTITY_SCALE, rounding=ROUND_HALF_UP)


def generate_development_case(seed: int) -> DevelopmentCase:
    if seed not in DEVELOPMENT_SEEDS:
        raise ValueError("NW-021A may generate only development seeds 52 through 61")
    scenario = generate_scenario(seed, START_DATE)
    if seed in NORMAL_SEEDS:
        return DevelopmentCase(
            seed, "normal_control", "normal", scenario, 500000, (), (), {}
        )

    profile = PROFILE_BY_SEED[seed]
    profile_rng = _stream(seed, "profile")
    terms_rng = _stream(seed, "supplier_terms")
    stock_rng = _stream(seed, "opening_stock")
    demand_rng = _stream(seed, "demand_noise")
    event_rng = _stream(seed, "demand_event")
    inbound_rng = _stream(seed, "confirmed_inbound")
    if profile in {"demand_spike", "demand_decrease_short_shelf"}:
        target_item = (
            profile_rng.choice(PERISHABLE_ITEMS)
            if profile == "demand_decrease_short_shelf"
            else profile_rng.choice(ITEM_PRIORITY)
        )
    else:
        target_item = profile_rng.choice(ITEM_PRIORITY)

    noise_multiplier = (
        _sample_hundredth(demand_rng, "1.00", "1.50")
        if profile in {"demand_spike", "demand_decrease_short_shelf"}
        else Decimal(1)
    )
    ingredient_specs = tuple(
        replace(row, noise_sigma=_quantity(row.noise_sigma * noise_multiplier))
        if row.item_id == target_item and noise_multiplier != Decimal(1)
        else row
        for row in scenario.ingredients
    )
    by_item = {row.item_id: row for row in ingredient_specs}

    historical = []
    evaluation = []
    event_start: int | None = None
    event_duration: int | None = None
    event_multiplier: Decimal | None = None
    if profile == "demand_spike":
        event_start = event_rng.randint(7, 40)
        event_duration = event_rng.randint(1, 3)
        event_multiplier = _sample_hundredth(event_rng, "1.50", "2.00")
    elif profile == "demand_decrease_short_shelf":
        event_start = event_rng.randint(5, 35)
        event_duration = event_rng.randint(5, 10)
        event_multiplier = _sample_hundredth(event_rng, "0.40", "0.60")

    for point in scenario.historical_demand:
        current = point
        if point.item_id == target_item and noise_multiplier != Decimal(1):
            spec = by_item[point.item_id]
            center = spec.mean_daily_demand * WEEK_PATTERN[point.period.weekday()]
            adjusted = max(ZERO, center + (point.quantity - center) * noise_multiplier)
            current = replace(point, quantity=_quantity(adjusted))
        historical.append(current)
    for point in scenario.evaluation_demand:
        current = point
        if point.item_id == target_item and noise_multiplier != Decimal(1):
            spec = by_item[point.item_id]
            center = spec.mean_daily_demand * WEEK_PATTERN[point.period.weekday()]
            adjusted = max(ZERO, center + (point.quantity - center) * noise_multiplier)
            current = replace(point, quantity=_quantity(adjusted))
        offset = (point.period - SCORE_START).days
        if (
            point.item_id == target_item
            and event_start is not None
            and event_duration is not None
            and event_multiplier is not None
            and event_start <= offset < event_start + event_duration
        ):
            current = replace(
                current, quantity=_quantity(current.quantity * event_multiplier)
            )
        evaluation.append(current)

    shelf_lives = {
        item: terms_rng.randint(*bounds) for item, bounds in SHELF_LIFE_RANGES.items()
    }
    new_terms: list[SupplierTerm] = []
    for term in scenario.supplier_terms:
        shelf = shelf_lives[term.item_id]
        lead = term.lead_days
        pack = term.pack_qty
        minimum = term.min_order_qty
        if profile == "supplier_pack_moq":
            lead = terms_rng.randint(1, min(4, shelf - 1))
            pack = term.pack_qty * terms_rng.randint(1, 2)
            minimum = pack * terms_rng.randint(1, 3)
        new_terms.append(
            replace(
                term,
                lead_days=lead,
                shelf_life_days=shelf,
                pack_qty=pack,
                min_order_qty=minimum,
            )
        )
    terms_by_item = {row.item_id: row for row in new_terms}
    ingredient_specs = tuple(
        replace(row, shelf_life_days=shelf_lives[row.item_id])
        for row in ingredient_specs
    )

    stock_item = (
        target_item
        if target_item in PERISHABLE_ITEMS
        else stock_rng.choice(PERISHABLE_ITEMS)
    )
    stock_factor = _sample_hundredth(stock_rng, "0.50", "2.00")
    expiry_offset = stock_rng.randint(1, 7)
    stock_term = terms_by_item[stock_item]
    stock_spec = by_item[stock_item]
    stock_quantity = _quantity(
        stock_spec.mean_daily_demand * Decimal(stock_term.lead_days + 1) * stock_factor
    )
    expiry = SCORE_START + timedelta(days=expiry_offset)
    near_expiry_batch = StockLot(
        stock_item,
        _identity(f"nw021a:{seed}:opening:{stock_item}"),
        expiry - timedelta(days=stock_term.shelf_life_days),
        expiry,
        stock_quantity,
        stock_term.unit_cost_idr,
    )
    opening_lots = (near_expiry_batch,)

    inbound: tuple[PendingOrder, ...] = ()
    inbound_details: dict[str, object] = {}
    if profile == "constrained_budget_confirmed_inbound":
        inbound_item = inbound_rng.choice(ITEM_PRIORITY)
        inbound_term = terms_by_item[inbound_item]
        arrival_offset = inbound_rng.randint(1, 4)
        pack_count = inbound_rng.randint(1, 3)
        arrival = SCORE_START + timedelta(days=arrival_offset)
        inbound_quantity = inbound_term.pack_qty * pack_count
        inbound = (
            PendingOrder(
                inbound_item,
                _identity(f"nw021a:{seed}:confirmed-inbound:{inbound_item}"),
                SCORE_START,
                arrival,
                arrival + timedelta(days=inbound_term.shelf_life_days),
                inbound_quantity,
                inbound_term.unit_cost_idr,
            ),
        )
        inbound_details = {
            "item_id": inbound_item,
            "arrival_on": arrival.isoformat(),
            "quantity_kg": str(inbound_quantity),
            "pack_count": pack_count,
        }

    revised = replace(
        scenario,
        ingredients=ingredient_specs,
        supplier_terms=tuple(new_terms),
        historical_demand=tuple(historical),
        evaluation_demand=tuple(evaluation),
    )
    if profile == "demand_decrease_short_shelf" and stock_item != target_item:
        raise AssertionError("decrease profile stock and demand target must be paired")
    if any(term.shelf_life_days <= term.lead_days for term in new_terms):
        raise ValueError("synthetic supplier term shelf life must exceed lead time")
    parameters: dict[str, object] = {
        "target_item_id": target_item,
        "noise_sigma_multiplier": str(noise_multiplier),
        "event_start_scored_offset": event_start,
        "event_duration_days": event_duration,
        "event_multiplier": str(event_multiplier)
        if event_multiplier is not None
        else None,
        "shelf_life_days": shelf_lives,
        "supplier_terms": {
            row.item_id: {
                "lead_days": row.lead_days,
                "shelf_life_days": row.shelf_life_days,
                "pack_qty": str(row.pack_qty),
                "min_order_qty": str(row.min_order_qty),
                "unit_cost_idr": str(row.unit_cost_idr),
            }
            for row in new_terms
        },
        "evaluation_opening_stock": {
            "item_id": stock_item,
            "quantity_kg": str(stock_quantity),
            "expiry_on": expiry.isoformat(),
            "factor": str(stock_factor),
            "expiry_offset_days": expiry_offset,
        },
        "confirmed_inbound": inbound_details,
    }
    return DevelopmentCase(
        seed,
        profile,
        "expiry_risk",
        revised,
        250000 if seed == 61 else 500000,
        opening_lots,
        inbound,
        parameters,
    )


def _factorial_arms() -> tuple[tuple[str, ExperimentalPolicy], ...]:
    arms: list[tuple[str, ExperimentalPolicy]] = []
    for method, lead_horizon, expiry_first, stock_guard, shared_budget in product(
        tuple(ForecastMethod),
        (False, True),
        (False, True),
        (False, True),
        (False, True),
    ):
        config = ExperimentalPolicy(
            method,
            lead_horizon,
            expiry_first,
            stock_guard,
            shared_budget,
        )
        arms.append((f"FACTORIAL:{config.configuration_id}", config))
    if len(arms) != 48 or len({name for name, _ in arms}) != 48:
        raise AssertionError("frozen factorial must contain 48 unique arms")
    return tuple(arms)


def _isolated_arms() -> tuple[tuple[str, ExperimentalPolicy], ...]:
    return (
        (
            "ISOLATED:F1",
            ExperimentalPolicy(forecast_method=ForecastMethod.SEASONAL_NAIVE),
        ),
        (
            "ISOLATED:F2",
            ExperimentalPolicy(forecast_method=ForecastMethod.TRAILING_MEAN),
        ),
        ("ISOLATED:H1", ExperimentalPolicy(lead_time_horizon=True)),
        ("ISOLATED:O1", ExperimentalPolicy(expiry_first_objective=True)),
        ("ISOLATED:S1", ExperimentalPolicy(terminal_stock_guard=True)),
        ("ISOLATED:B1", ExperimentalPolicy(shared_budget_allocator=True)),
    )


def _csv_bytes(headers: tuple[str, ...], rows: list[tuple[object, ...]]) -> bytes:
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


def _scenario_files(case: DevelopmentCase) -> dict[str, bytes]:
    files = _render_files(case.scenario)
    files["evaluation_opening_batches.csv"] = _csv_bytes(
        (
            "batch_id",
            "item_id",
            "received_on",
            "expiry_on",
            "quantity_kg",
            "unit",
            "eligibility",
            "provenance",
        ),
        [
            (
                str(row.identity),
                row.item_id,
                row.received_on.isoformat(),
                row.expiry_on.isoformat(),
                str(row.quantity),
                "kg",
                row.eligibility,
                "synthetic",
            )
            for row in case.opening_lots
        ],
    )
    files["confirmed_inbound.csv"] = _csv_bytes(
        (
            "inbound_id",
            "item_id",
            "ordered_on",
            "arrival_on",
            "expiry_on",
            "quantity_kg",
            "unit_cost_idr",
            "status",
            "provenance",
        ),
        [
            (
                str(row.identity),
                row.item_id,
                row.ordered_on.isoformat(),
                row.arrival_on.isoformat(),
                row.expiry_on.isoformat(),
                str(row.quantity),
                str(row.unit_cost_idr),
                "confirmed",
                "synthetic",
            )
            for row in case.confirmed_inbound
        ],
    )
    return files


def _persist_scenario(case: DevelopmentCase, root: Path) -> dict[str, object]:
    files = _scenario_files(case)
    manifest_files = {
        name: {
            "size_bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        }
        for name, content in sorted(files.items())
    }
    aggregate = hashlib.sha256()
    for name, content in sorted(files.items()):
        aggregate.update(name.encode() + b"\0" + content)
    manifest: dict[str, object] = {
        "protocol": "NW-021P",
        "protocol_version": PROTOCOL_VERSION,
        "seed": case.seed,
        "profile": case.profile,
        "stratum": case.stratum,
        "source_id": case.scenario.source_id,
        "generator_version": GENERATOR_VERSION,
        "provenance": "synthetic",
        "target_kind": "simulated_demand",
        "public_dataset_inputs": False,
        "historical_days": HISTORICAL_DAYS,
        "evaluation_days": EVALUATION_DAYS,
        "daily_budget_idr": case.daily_budget_idr,
        "parameters": case.parameters,
        "files": manifest_files,
        "dataset_sha256": aggregate.hexdigest(),
    }
    files["manifest.json"] = (
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    ).encode()
    destination = root / "scenarios" / f"seed-{case.seed:02d}-v1.1.0"
    if destination.exists():
        for name, content in files.items():
            path = destination / name
            if not path.is_file() or path.read_bytes() != content:
                raise FileExistsError(
                    f"refusing to replace a different frozen scenario: {path}"
                )
    else:
        destination.mkdir(parents=True, exist_ok=False)
        for name, content in files.items():
            (destination / name).write_bytes(content)
    loaded_manifest = json.loads((destination / "manifest.json").read_text("utf-8"))
    aggregate_check = hashlib.sha256()
    for name, expected in sorted(loaded_manifest["files"].items()):
        raw = (destination / name).read_bytes()
        if (
            len(raw) != expected["size_bytes"]
            or hashlib.sha256(raw).hexdigest() != expected["sha256"]
        ):
            raise ValueError(
                f"persisted development input failed checksum: seed={case.seed} file={name}"
            )
        aggregate_check.update(name.encode() + b"\0" + raw)
    if aggregate_check.hexdigest() != loaded_manifest["dataset_sha256"]:
        raise ValueError(
            f"persisted development input aggregate checksum failed: seed={case.seed}"
        )
    return manifest


def _fixture_result(
    name: str, expected: dict[str, object], observed: dict[str, object]
) -> dict[str, object]:
    if expected != observed:
        raise AssertionError(
            f"fixture {name} failed: expected {expected}, observed {observed}"
        )
    return {
        "fixture": name,
        "status": "PASS",
        "expected": expected,
        "observed": observed,
    }


def run_fixtures() -> list[dict[str, object]]:
    """Execute the eight frozen mechanics fixtures against domain services."""
    rows: list[dict[str, object]] = []
    start = date(2026, 5, 1)
    observations = [
        Observation(start + timedelta(days=i), Decimal(2)) for i in range(14)
    ]
    changed = [
        Observation(
            row.period,
            Decimal(8) if row.period == start + timedelta(days=8) else row.quantity,
        )
        for row in observations
    ]
    first_a = forecast(
        ForecastMethod.LAST_OBSERVATION, observations, start + timedelta(days=7), 1
    )
    first_b = forecast(
        ForecastMethod.LAST_OBSERVATION, changed, start + timedelta(days=7), 1
    )
    later_a = forecast(
        ForecastMethod.LAST_OBSERVATION, observations, start + timedelta(days=9), 1
    )
    later_b = forecast(
        ForecastMethod.LAST_OBSERVATION, changed, start + timedelta(days=9), 1
    )
    rows.append(
        _fixture_result(
            "demand_spike_future_leakage",
            {"prior_unchanged": True, "later_observes_spike": True},
            {
                "prior_unchanged": first_a == first_b,
                "later_observes_spike": later_a != later_b,
            },
        )
    )

    item = "SYN-CHICKEN"
    state = _State(
        [
            StockLot(
                item,
                _identity("fixture-decrease"),
                start,
                start + timedelta(days=4),
                Decimal(8),
                Decimal(1),
            )
        ],
        [],
    )
    fulfilled = unmet = ZERO
    for offset, demand in enumerate((Decimal(4), Decimal(1), Decimal(1), Decimal(1))):
        day = start + timedelta(days=offset)
        _receive_and_expire(state, item, day)
        got, short = _fulfill(state, item, day, demand)
        fulfilled += got
        unmet += short
    expired, *_ = _receive_and_expire(state, item, start + timedelta(days=4))
    rows.append(
        _fixture_result(
            "demand_decrease_expiry_boundary",
            {"fulfilled_kg": "7", "unmet_kg": "0", "expired_kg": "1"},
            {
                "fulfilled_kg": str(fulfilled),
                "unmet_kg": str(unmet),
                "expired_kg": str(expired),
            },
        )
    )

    stock = _State(
        [
            StockLot(
                item,
                _identity("fixture-short-opening"),
                start,
                start + timedelta(days=3),
                Decimal(4),
                Decimal(1),
            )
        ],
        [
            PendingOrder(
                item,
                _identity("fixture-short-inbound"),
                start,
                start + timedelta(days=1),
                start + timedelta(days=4),
                Decimal(6),
                Decimal(1),
            )
        ],
    )
    fulfilled = unmet = expired_total = received_total = ZERO
    for offset in range(5):
        day = start + timedelta(days=offset)
        expired_day, received_day, *_ = _receive_and_expire(stock, item, day)
        expired_total += expired_day
        received_total += received_day
        got, short = _fulfill(stock, item, day, Decimal(2))
        fulfilled += got
        unmet += short
    rows.append(
        _fixture_result(
            "short_shelf_life_confirmed_inbound",
            {
                "fulfilled_kg": "8",
                "unmet_kg": "2",
                "expired_kg": "2",
                "received_kg": "6",
                "ending_kg": "0",
            },
            {
                "fulfilled_kg": str(fulfilled),
                "unmet_kg": str(unmet),
                "expired_kg": str(expired_total),
                "received_kg": str(received_total),
                "ending_kg": str(sum((lot.quantity for lot in stock.lots), ZERO)),
            },
        )
    )

    scenario = generate_scenario(52)
    rice = _baseline_order(
        item_id="SYN-RICE",
        period=start,
        mean=Decimal(1),
        state=_State([], []),
        scenario=scenario,
        cap=Decimal(5),
        budget_left=100000,
    )
    chicken = _baseline_order(
        item_id="SYN-CHICKEN",
        period=start,
        mean=Decimal(1),
        state=_State([], []),
        scenario=scenario,
        cap=Decimal(2),
        budget_left=100000 - int(rice * Decimal(15000)),
    )
    total_cost = int(rice * Decimal(15000) + chicken * Decimal(45000))
    rows.append(
        _fixture_result(
            "constrained_shared_budget",
            {"rice_order_kg": "5", "chicken_order_kg": "0", "total_cost_idr": 75000},
            {
                "rice_order_kg": str(rice),
                "chicken_order_kg": str(chicken),
                "total_cost_idr": total_cost,
            },
        )
    )

    delayed = _State(
        [],
        [
            PendingOrder(
                item,
                _identity("fixture-lead"),
                start,
                start + timedelta(days=3),
                start + timedelta(days=10),
                Decimal(8),
                Decimal(1),
            )
        ],
    )
    early_fulfilled = ZERO
    received_on = None
    for offset in range(4):
        day = start + timedelta(days=offset)
        _, received, *_ = _receive_and_expire(delayed, item, day)
        if received:
            received_on = offset
        got, _ = _fulfill(delayed, item, day, Decimal(2))
        if offset < 3:
            early_fulfilled += got
    rows.append(
        _fixture_result(
            "supplier_lead_time",
            {
                "fulfilled_before_arrival_kg": "0",
                "arrival_offset": 3,
                "received_on_arrival_kg": "8",
            },
            {
                "fulfilled_before_arrival_kg": str(early_fulfilled),
                "arrival_offset": received_on,
                "received_on_arrival_kg": str(
                    sum((lot.quantity for lot in delayed.lots), ZERO) + Decimal(2)
                ),
            },
        )
    )

    chicken_term = next(
        row for row in scenario.supplier_terms if row.item_id == "SYN-CHICKEN"
    )
    altered_term = replace(chicken_term, pack_qty=Decimal(1), min_order_qty=Decimal(3))
    altered = replace(
        scenario,
        supplier_terms=tuple(
            altered_term if row.item_id == altered_term.item_id else row
            for row in scenario.supplier_terms
        ),
    )
    infeasible = _baseline_order(
        item_id="SYN-CHICKEN",
        period=start,
        mean=Decimal(1),
        state=_State([], []),
        scenario=altered,
        cap=Decimal(2),
        budget_left=500000,
    )
    rows.append(
        _fixture_result(
            "minimum_order_infeasible",
            {"order_kg": "0", "residual_shortage_kg": "2"},
            {
                "order_kg": str(infeasible),
                "residual_shortage_kg": str(Decimal(2) - infeasible),
            },
        )
    )

    arrival = start + timedelta(days=2)
    once = _State(
        [],
        [
            PendingOrder(
                item,
                _identity("fixture-inbound-once"),
                start,
                arrival,
                arrival + timedelta(days=7),
                Decimal(4),
                Decimal(1),
            )
        ],
    )
    physical_before = sum((lot.quantity for lot in once.lots), ZERO)
    received_total = fulfilled = ending = arrival_fulfilled = ZERO
    for offset in range(3):
        day = start + timedelta(days=offset)
        _, received, *_ = _receive_and_expire(once, item, day)
        received_total += received
        got, _ = _fulfill(once, item, day, Decimal(3))
        fulfilled += got
        if offset == 2:
            arrival_fulfilled = got
        ending = sum((lot.quantity for lot in once.lots), ZERO)
    rows.append(
        _fixture_result(
            "confirmed_inbound_once",
            {
                "physical_before_arrival_kg": "0",
                "received_kg": "4",
                "fulfilled_on_arrival_day_kg": "3",
                "ending_kg": "1",
                "receipt_count": 1,
            },
            {
                "physical_before_arrival_kg": str(physical_before),
                "received_kg": str(received_total),
                "fulfilled_on_arrival_day_kg": str(arrival_fulfilled),
                "ending_kg": str(ending),
                "receipt_count": int(received_total == Decimal(4)),
            },
        )
    )

    unavailable = None
    try:
        forecast(ForecastMethod.SEASONAL_NAIVE, (), start, 7)
    except ValueError:
        unavailable = True
    rows.append(
        _fixture_result(
            "forecast_unavailable_is_not_zero",
            {"status": "unavailable", "recommendation_kg": None},
            {
                "status": "unavailable" if unavailable else "available",
                "recommendation_kg": None,
            },
        )
    )
    if len(rows) != 8:
        raise AssertionError("all eight frozen deterministic fixtures must run")
    return rows


def run_coverage_oracle() -> dict[str, object]:
    cutoff = date(2026, 5, 1)
    item_id = "SYN-RICE"
    state = _State(
        [
            StockLot(
                item_id,
                _identity("cov-on-hand"),
                cutoff,
                cutoff + timedelta(days=10),
                Decimal(2),
                Decimal(1),
            )
        ],
        [
            PendingOrder(
                item_id,
                _identity("cov-inbound"),
                cutoff,
                cutoff + timedelta(days=2),
                cutoff + timedelta(days=12),
                Decimal(3),
                Decimal(1),
            )
        ],
    )
    item_uuid = _identity(item_id)
    forecast_input = ForecastItemInput(
        item_uuid,
        "available",
        "kg",
        "simulated_demand",
        "day",
        tuple(
            ForecastPointInput(
                cutoff + timedelta(days=offset),
                Decimal(2),
                "kg",
                "simulated_demand",
                "day",
            )
            for offset in range(4)
        ),
    )
    lots = _candidate_lots(item_id, state, cutoff)
    projection = project_risk(
        cutoff=cutoff, horizon_days=4, forecasts=(forecast_input,), lots=lots
    )
    item = projection.items[0]
    observed = {
        "starting_physical_kg": str(item.starting_physical_qty),
        "confirmed_inbound_kg": str(item.projected_inbound_qty),
        "fulfilled_kg": str(item.fulfilled_qty),
        "unmet_kg": str(item.unmet_qty),
        "ending_physical_kg": str(item.ending_physical_qty),
        "input_lot_count": len(lots),
        "inbound_entity_count": sum(row.entity_kind == "inbound" for row in lots),
    }
    expected = {
        "starting_physical_kg": "2",
        "confirmed_inbound_kg": "3",
        "fulfilled_kg": "5",
        "unmet_kg": "3",
        "ending_physical_kg": "0",
        "input_lot_count": 2,
        "inbound_entity_count": 1,
    }
    if observed != expected:
        raise AssertionError(
            f"coverage oracle failed: expected {expected}, observed {observed}"
        )
    return {"status": "PASS", "expected": expected, "observed": observed}


def _write_csv(path: Path, records: list[dict[str, object]]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=list(records[0]) if records else ["metrics_status"]
        )
        writer.writeheader()
        writer.writerows(records)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_daily(
    path: Path,
    rows: list[tuple[str, str, Any]],
    cases: dict[int, DevelopmentCase],
    manifest_hashes: dict[int, str],
    arm_configurations: dict[str, ExperimentalPolicy | None],
) -> str:
    from api.policy_evaluation import DailyOutcome

    sample = (
        asdict(rows[0][2]) if rows else dict.fromkeys(DailyOutcome.__dataclass_fields__)
    )
    fields = [
        "arm_id",
        "stratum",
        "provenance",
        "target_kind",
        "source_id",
        "input_manifest_sha256",
        "forecast_method",
        "forecast_version",
        "forecast_horizon_days",
        "daily_budget_idr",
        "budget_remaining_after_item_idr",
        "constraint_status",
        *sample,
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    budget_spent: dict[tuple[str, int, date], int] = {}
    for arm_id, _, outcome in rows:
        key = (arm_id, outcome.seed, outcome.period)
        budget_spent[key] = budget_spent.get(key, 0) + outcome.commitment_idr
    remaining_before: dict[tuple[str, int, date, str], int] = {}
    grouped: dict[tuple[str, int, date], list[Any]] = {}
    for arm_id, _, outcome in rows:
        grouped.setdefault((arm_id, outcome.seed, outcome.period), []).append(outcome)
    for key, outcomes in grouped.items():
        arm_id, seed, _ = key
        remaining = cases[seed].daily_budget_idr
        for outcome in sorted(
            outcomes, key=lambda row: ITEM_PRIORITY.index(row.item_id)
        ):
            remaining_before[(arm_id, seed, outcome.period, outcome.item_id)] = (
                remaining
            )
            remaining -= outcome.commitment_idr
        if remaining < 0:
            raise AssertionError(f"daily budget overrun for {arm_id}/{seed}/{key[2]}")
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for arm_id, stratum, outcome in rows:
            case = cases[outcome.seed]
            term = next(
                row
                for row in case.scenario.supplier_terms
                if row.item_id == outcome.item_id
            )
            available_budget = remaining_before[
                (arm_id, outcome.seed, outcome.period, outcome.item_id)
            ]
            if outcome.order_qty_kg > ZERO:
                constraint = (
                    "at_max_order_cap"
                    if outcome.order_qty_kg == outcome.max_order_qty_kg
                    else "at_or_above_moq"
                )
            elif outcome.max_order_qty_kg < term.min_order_qty:
                constraint = "order_cap_below_moq"
            elif term.min_order_qty * term.unit_cost_idr > available_budget:
                constraint = "remaining_budget_below_moq"
            else:
                constraint = "no_positive_order_selected"
            variant = arm_configurations[arm_id]
            method = (
                "trailing_7_day_mean_order_up_to"
                if arm_id == "baseline-v1.0"
                else variant.forecast_method.value
                if variant is not None
                else ForecastMethod.LAST_OBSERVATION.value
            )
            horizon = (
                min(30, term.lead_days + 1)
                if variant is not None and variant.lead_time_horizon
                else 7
            )
            writer.writerow(
                {
                    "arm_id": arm_id,
                    "stratum": stratum,
                    "provenance": "synthetic",
                    "target_kind": "simulated_demand",
                    "source_id": case.scenario.source_id,
                    "input_manifest_sha256": manifest_hashes[case.seed],
                    "forecast_method": method,
                    "forecast_version": FORECASTER_VERSION,
                    "forecast_horizon_days": horizon,
                    "daily_budget_idr": case.daily_budget_idr,
                    "budget_remaining_after_item_idr": available_budget
                    - outcome.commitment_idr,
                    "constraint_status": constraint,
                    **asdict(outcome),
                }
            )
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _number(value: Decimal | int | None) -> str | int | None:
    return str(value) if isinstance(value, Decimal) else value


def _integer(row: dict[str, object], key: str) -> int:
    value = row[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"expected integer metric: {key}")
    return value


def _median(values: list[Decimal]) -> Decimal | None:
    ordered = sorted(values)
    if not ordered:
        return None
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def _policy_row(
    seed: int,
    profile: str,
    stratum: str,
    arm_id: str,
    summary: Any,
    baseline: Any,
    nirwaste: Any,
) -> dict[str, object]:
    rate_delta = (
        summary.fulfillment_rate_percent - baseline.fulfillment_rate_percent
        if summary.fulfillment_rate_percent is not None
        and baseline.fulfillment_rate_percent is not None
        else None
    )
    nirwaste_rate_delta = (
        summary.fulfillment_rate_percent - nirwaste.fulfillment_rate_percent
        if summary.fulfillment_rate_percent is not None
        and nirwaste.fulfillment_rate_percent is not None
        else None
    )
    return {
        "seed": seed,
        "profile": profile,
        "stratum": stratum,
        "arm_id": arm_id,
        "demand_kg": str(summary.demand_kg),
        "fulfilled_kg": str(summary.fulfilled_kg),
        "unmet_kg": str(summary.unmet_kg),
        "fulfillment_percent": _number(summary.fulfillment_rate_percent),
        "fulfillment_delta_vs_baseline_pp": _number(rate_delta),
        "fulfillment_delta_vs_nirwaste_pp": _number(nirwaste_rate_delta),
        "stockout_item_days": summary.stockout_item_days,
        "expiry_waste_kg": str(summary.expired_kg),
        "waste_delta_vs_baseline_kg": str(summary.expired_kg - baseline.expired_kg),
        "waste_delta_vs_nirwaste_kg": str(summary.expired_kg - nirwaste.expired_kg),
        "waste_reduction_vs_baseline_percent": (
            str((baseline.expired_kg - summary.expired_kg) * 100 / baseline.expired_kg)
            if baseline.expired_kg > ZERO
            else "UNDEFINED"
        ),
        "commitment_cost_idr": summary.commitment_cost_idr,
        "received_cost_idr": summary.received_cost_idr,
        "waste_cost_idr": str(summary.waste_cost_idr),
        "terminal_physical_kg": str(summary.terminal_inventory_kg),
        "terminal_usable_kg": str(summary.terminal_inventory_kg),
        "terminal_expiry_distribution": json.dumps(
            summary.terminal_batches, separators=(",", ":")
        ),
        "post_score_expiry_schedule_only_not_observed_waste": json.dumps(
            summary.terminal_batches, separators=(",", ":")
        ),
        "outstanding_inbound_kg": str(summary.outstanding_inbound_kg),
        "critical_invariant_violations": summary.critical_invariant_violations,
    }


def _pooled_metrics(
    seed_rows: list[dict[str, object]],
    baseline_rows: list[dict[str, object]],
    nirwaste_rows: list[dict[str, object]],
    arm_id: str,
    stratum: str,
) -> dict[str, object]:
    def total(rows: list[dict[str, object]], key: str) -> Decimal:
        return sum((Decimal(str(row[key])) for row in rows), ZERO)

    demand = total(seed_rows, "demand_kg")
    fulfilled = total(seed_rows, "fulfilled_kg")
    base_demand = total(baseline_rows, "demand_kg")
    base_fulfilled = total(baseline_rows, "fulfilled_kg")
    control_demand = total(nirwaste_rows, "demand_kg")
    control_fulfilled = total(nirwaste_rows, "fulfilled_kg")
    rate = fulfilled * 100 / demand if demand else None
    base_rate = base_fulfilled * 100 / base_demand if base_demand else None
    control_rate = control_fulfilled * 100 / control_demand if control_demand else None
    waste = total(seed_rows, "expiry_waste_kg")
    base_waste = total(baseline_rows, "expiry_waste_kg")
    control_waste = total(nirwaste_rows, "expiry_waste_kg")
    reductions = [
        Decimal(str(row["fulfillment_delta_vs_baseline_pp"]))
        for row in seed_rows
        if row["fulfillment_delta_vs_baseline_pp"] is not None
    ]
    waste_deltas = [
        Decimal(str(row["waste_delta_vs_baseline_kg"])) for row in seed_rows
    ]
    return {
        "arm_id": arm_id,
        "stratum": stratum,
        "seed_count": len(seed_rows),
        "demand_kg": str(demand),
        "fulfilled_kg": str(fulfilled),
        "unmet_kg": str(total(seed_rows, "unmet_kg")),
        "fulfillment_percent": str(rate) if rate is not None else "UNDEFINED",
        "baseline_fulfillment_percent": str(base_rate)
        if base_rate is not None
        else "UNDEFINED",
        "fulfillment_delta_vs_baseline_pp": str(rate - base_rate)
        if rate is not None and base_rate is not None
        else "UNDEFINED",
        "fulfillment_delta_vs_nirwaste_pp": str(rate - control_rate)
        if rate is not None and control_rate is not None
        else "UNDEFINED",
        "expiry_waste_kg": str(waste),
        "baseline_expiry_waste_kg": str(base_waste),
        "nirwaste_expiry_waste_kg": str(control_waste),
        "waste_delta_vs_baseline_kg": str(waste - base_waste),
        "waste_reduction_vs_baseline_percent": str(
            (base_waste - waste) * 100 / base_waste
        )
        if base_waste
        else "UNDEFINED",
        "paired_fulfillment_delta_median_pp": _number(_median(reductions)),
        "paired_fulfillment_delta_min_pp": _number(min(reductions))
        if reductions
        else None,
        "paired_fulfillment_delta_max_pp": _number(max(reductions))
        if reductions
        else None,
        "paired_waste_delta_median_kg": _number(_median(waste_deltas)),
        "paired_waste_delta_min_kg": _number(min(waste_deltas))
        if waste_deltas
        else None,
        "paired_waste_delta_max_kg": _number(max(waste_deltas))
        if waste_deltas
        else None,
        "negative_waste_outcomes": sum(value > ZERO for value in waste_deltas),
        "commitment_cost_idr": sum(
            _integer(row, "commitment_cost_idr") for row in seed_rows
        ),
        "received_cost_idr": sum(
            _integer(row, "received_cost_idr") for row in seed_rows
        ),
        "waste_cost_idr": str(total(seed_rows, "waste_cost_idr")),
        "terminal_physical_kg": str(total(seed_rows, "terminal_physical_kg")),
        "terminal_usable_kg": str(total(seed_rows, "terminal_usable_kg")),
        "outstanding_inbound_kg": str(total(seed_rows, "outstanding_inbound_kg")),
        "critical_invariant_violations": sum(
            _integer(row, "critical_invariant_violations") for row in seed_rows
        ),
    }


def _gates(
    risk: dict[str, object],
    normal: dict[str, object],
    all_ten: dict[str, object],
    fixtures_pass: bool,
    complete_runs: bool = True,
) -> dict[str, object]:
    base_risk_waste = Decimal(str(risk["baseline_expiry_waste_kg"]))
    candidate_risk_waste = Decimal(str(risk["expiry_waste_kg"]))
    if base_risk_waste == ZERO and candidate_risk_waste == ZERO:
        waste_gate: str | bool = "NOT EVALUABLE"
    elif base_risk_waste == ZERO:
        waste_gate = False
    else:
        waste_gate = candidate_risk_waste < base_risk_waste
    fulfillment_gates = []
    for group in (risk, normal, all_ten):
        delta = group["fulfillment_delta_vs_baseline_pp"]
        fulfillment_gates.append(
            delta != "UNDEFINED" and Decimal(str(delta)) >= Decimal("-1.00")
        )
    invariant_gate = all_ten["critical_invariant_violations"] == 0
    waste_pass = waste_gate is True
    passed = (
        waste_pass
        and all(fulfillment_gates)
        and invariant_gate
        and fixtures_pass
        and complete_runs
    )
    if waste_gate == "NOT EVALUABLE":
        status = "NOT EVALUABLE"
    else:
        status = "PASS" if passed else "FAIL"
    return {
        "status": status,
        "risk_waste_strictly_lower": waste_gate,
        "risk_fulfillment_within_1pp": fulfillment_gates[0],
        "normal_fulfillment_within_1pp": fulfillment_gates[1],
        "all_ten_fulfillment_within_1pp": fulfillment_gates[2],
        "zero_critical_invariants": invariant_gate,
        "all_deterministic_fixtures_pass": fixtures_pass,
        "all_seed_runs_completed": complete_runs,
    }


def _original_artifact_hashes(root: Path) -> dict[str, str]:
    original = root / "results"
    manifest = json.loads((original / "artifact_manifest.json").read_text("utf-8"))
    hashes: dict[str, str] = {}
    for name, expected in manifest.items():
        path = original / name
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"original NW-021 artifact checksum changed: {name}")
        hashes[name] = actual
    if (
        hashes.get("primary_results.json")
        != "880fe969309392a22a1cceea6d3d46c0638ecc9514fdb03a69fae968afe1e71b"
    ):
        raise ValueError(
            "original NW-021 primary result fingerprint differs from recorded evidence"
        )
    config_data = json.loads((original / "config.json").read_text("utf-8"))
    recorded_config_hash = config_data.get("configuration_sha256")
    config_data.pop("configuration_sha256", None)
    if (
        recorded_config_hash
        != "70b79b14ecef72aecc92a264fa4f12c13a54f641c38af70e3e6f864778f02dd9"
        or _canonical_hash(config_data) != recorded_config_hash
    ):
        raise ValueError("original NW-021 canonical configuration hash changed")
    return hashes


def _source_fingerprint(root: Path) -> dict[str, str]:
    repository = root.parents[3]
    paths = (
        repository / "apps/api/src/api/policy_evaluation.py",
        repository / "apps/api/src/api/policy_evaluation_v11.py",
        repository / "apps/api/src/api/forecasting.py",
        repository / "apps/api/src/api/procurement.py",
        repository / "apps/api/src/api/risk_engine.py",
        repository / "apps/api/src/api/synthetic.py",
        repository / "apps/api/uv.lock",
        repository / "docs/data/EVALUATION.md",
    )
    digest = hashlib.sha256()
    for path in paths:
        content = path.read_bytes()
        digest.update(
            str(path.relative_to(repository)).encode()
            + b"\0"
            + hashlib.sha256(content).digest()
        )
    return {
        "source_manifest_sha256": digest.hexdigest(),
        "uv_lock_sha256": hashlib.sha256(
            (repository / "apps/api/uv.lock").read_bytes()
        ).hexdigest(),
    }


def freeze_protocol(output: Path) -> str:
    config = _configuration()
    digest = _canonical_hash(config)
    payload = {**config, "configuration_sha256": digest}
    output.mkdir(parents=True, exist_ok=True)
    path = output / "config.json"
    encoded = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode()
    if path.exists() and path.read_bytes() != encoded:
        raise FileExistsError(
            "refusing to overwrite a different frozen NW-021A configuration"
        )
    if not path.exists():
        path.write_bytes(encoded)
    return digest


def _scenario_summary_rows(
    case: DevelopmentCase,
    arm_id: str,
    outcomes: tuple[Any, ...],
    summary: Any,
    input_manifest_sha256: str,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    baseline_item_rows: list[dict[str, object]] = []
    eval_rows = [row for row in outcomes if row.is_evaluation_day]
    for item_id in ITEM_PRIORITY:
        item_rows = [row for row in eval_rows if row.item_id == item_id]
        if not item_rows:
            raise AssertionError(
                f"missing item-day rows for {arm_id}/{case.seed}/{item_id}"
            )
        baseline_item_rows.append(
            {
                "seed": case.seed,
                "profile": case.profile,
                "stratum": case.stratum,
                "arm_id": arm_id,
                "item_id": item_id,
                "unit": "kg",
                "demand_kg": str(
                    sum((row.actual_demand_kg for row in item_rows), ZERO)
                ),
                "fulfilled_kg": str(sum((row.fulfilled_kg for row in item_rows), ZERO)),
                "unmet_kg": str(sum((row.unmet_kg for row in item_rows), ZERO)),
                "stockout_item_days": sum(row.unmet_kg > ZERO for row in item_rows),
                "expiry_waste_kg": str(
                    sum((row.expired_kg for row in item_rows), ZERO)
                ),
                "commitment_cost_idr": sum(row.commitment_idr for row in item_rows),
                "received_cost_idr": sum(row.received_cost_idr for row in item_rows),
                "waste_cost_idr": str(
                    sum((row.waste_cost_idr for row in item_rows), ZERO)
                ),
                "terminal_physical_kg": str(item_rows[-1].closing_physical_kg),
                "terminal_usable_kg": str(item_rows[-1].closing_physical_kg),
                "terminal_expiry_distribution": json.dumps(
                    [
                        batch
                        for batch in summary.terminal_batches
                        if batch[0] == item_id
                    ],
                    separators=(",", ":"),
                ),
                "post_score_expiry_schedule_only_not_observed_waste": json.dumps(
                    [
                        batch
                        for batch in summary.terminal_batches
                        if batch[0] == item_id
                    ],
                    separators=(",", ":"),
                ),
                "outstanding_inbound_kg": str(item_rows[-1].outstanding_inbound_kg),
                "critical_invariant_violations": summary.critical_invariant_violations,
            }
        )
    summary_record = {
        "seed": case.seed,
        "profile": case.profile,
        "stratum": case.stratum,
        "arm_id": arm_id,
        "demand_kg": summary.demand_kg,
        "fulfilled_kg": summary.fulfilled_kg,
        "unmet_kg": summary.unmet_kg,
        "fulfillment_rate_percent": summary.fulfillment_rate_percent,
        "stockout_item_days": summary.stockout_item_days,
        "expired_kg": summary.expired_kg,
        "commitment_cost_idr": summary.commitment_cost_idr,
        "received_cost_idr": summary.received_cost_idr,
        "waste_cost_idr": summary.waste_cost_idr,
        "terminal_inventory_kg": summary.terminal_inventory_kg,
        "outstanding_inbound_kg": summary.outstanding_inbound_kg,
        "warmup_closing_inventory_kg": summary.warmup_closing_inventory_kg,
        "critical_invariant_violations": summary.critical_invariant_violations,
        "daily_budget_idr": case.daily_budget_idr,
        "input_manifest_sha256": input_manifest_sha256,
    }
    return summary_record, baseline_item_rows


def _validate_simulation(case: DevelopmentCase, outcomes: tuple[Any, ...]) -> None:
    expected_count = PERIOD_DAYS * len(ITEM_PRIORITY)
    if len(outcomes) != expected_count:
        raise AssertionError(
            f"simulation row count differs for seed {case.seed}: {len(outcomes)}"
        )
    expected_demand = {
        (row.period, row.item_id): row.quantity
        for row in (*case.scenario.historical_demand, *case.scenario.evaluation_demand)
    }
    daily_commitments: dict[date, int] = {}
    for row in outcomes:
        if row.actual_demand_kg != expected_demand[(row.period, row.item_id)]:
            raise AssertionError("paired policy input demand changed during simulation")
        if row.opening_physical_kg + row.received_kg != (
            row.fulfilled_kg + row.expired_kg + row.closing_physical_kg
        ):
            raise AssertionError(
                f"independent mass balance failed for seed {case.seed}/{row.policy}/{row.period}/{row.item_id}"
            )
        if row.order_qty_kg < ZERO or row.closing_physical_kg < ZERO:
            raise AssertionError("negative order or physical inventory")
        term = next(
            term for term in case.scenario.supplier_terms if term.item_id == row.item_id
        )
        if row.order_qty_kg > ZERO and (
            row.order_qty_kg > row.max_order_qty_kg
            or row.order_qty_kg % term.pack_qty != ZERO
            or row.order_qty_kg < term.min_order_qty
            or row.commitment_idr != int(row.order_qty_kg * term.unit_cost_idr)
        ):
            raise AssertionError("supplier, cap, pack, MOQ or cost constraint failed")
        daily_commitments[row.period] = (
            daily_commitments.get(row.period, 0) + row.commitment_idr
        )
    if any(total > case.daily_budget_idr for total in daily_commitments.values()):
        raise AssertionError(f"daily budget conservation failed for seed {case.seed}")


def run_experiment(output: Path) -> dict[str, object]:
    output = output.resolve()
    repository = Path(__file__).resolve().parents[4]
    expected_output = (
        repository / "data/processed/policy-evaluation/nw021a-v1.1.0"
    ).resolve()
    if output != expected_output:
        raise ValueError("NW-021A output must use its isolated versioned artifact path")
    expected_hash = PERSISTED_CONFIG_SHA256
    if expected_hash == "TO_BE_FROZEN":
        raise RuntimeError(
            "set the reviewed frozen protocol hash before executing experiments"
        )
    observed_hash = freeze_protocol(output)
    if observed_hash != expected_hash:
        raise ValueError(
            "canonical configuration hash differs from the owner-frozen hash"
        )
    forbidden = output / "validation"
    if forbidden.exists():
        raise RuntimeError("validation outcomes are not permitted in NW-021A")
    result_names = (
        "daily_outcomes.csv",
        "per_seed_policy_results.csv",
        "per_seed_item_results.csv",
        "pooled_item_results.csv",
        "pooled_policy_results.csv",
        "run_status.csv",
        "fixture_results.json",
        "primary_results.json",
        "artifact_manifest.json",
    )
    if any((output / name).exists() for name in result_names):
        raise FileExistsError(
            "NW-021A results already exist; selective reruns are forbidden"
        )

    original_hashes_before = _original_artifact_hashes(output.parent)
    execution_started_at = datetime.now(UTC).isoformat()
    fixtures = run_fixtures()
    fixture_pass = all(row["status"] == "PASS" for row in fixtures)
    coverage = run_coverage_oracle()
    fixture_pass = fixture_pass and coverage["status"] == "PASS"
    cases = [generate_development_case(seed) for seed in DEVELOPMENT_SEEDS]
    scenario_manifests = [_persist_scenario(case, output) for case in cases]
    manifest_hashes = {
        _integer(row, "seed"): str(row["dataset_sha256"]) for row in scenario_manifests
    }

    arms: tuple[
        tuple[str, None, Literal["baseline"]] | tuple[str, None, Literal["nirwaste"]],
        ...,
    ] = (("baseline-v1.0", None, "baseline"), ("nirwaste-v1.0", None, "nirwaste"))
    experimental_arms: tuple[
        tuple[str, ExperimentalPolicy, Literal["nirwaste"]], ...
    ] = tuple(
        (name, config, "nirwaste")
        for name, config in (*_isolated_arms(), *_factorial_arms())
    )
    all_arms = (*arms, *experimental_arms)
    daily_rows: list[tuple[str, str, Any]] = []
    summaries: list[Any] = []
    item_rows: list[dict[str, object]] = []
    run_status: list[dict[str, object]] = []
    for case in cases:
        for arm_id, experimental, policy in all_arms:
            try:
                daily, summary = simulate_policy(
                    case.scenario,
                    policy,
                    daily_budget_idr=case.daily_budget_idr,
                    experimental=experimental,
                    confirmed_inbound=case.confirmed_inbound,
                    opening_lots_at_evaluation=case.opening_lots,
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
            labeled_summary = replace(summary, policy=arm_id)
            summaries.append(labeled_summary)
            daily_rows.extend((arm_id, case.stratum, row) for row in daily)
            seed_item_rows = _scenario_summary_rows(
                case, arm_id, daily, summary, manifest_hashes[case.seed]
            )[1]
            item_rows.extend(seed_item_rows)

    baseline_by_seed = {
        row.seed: row for row in summaries if row.policy == "baseline-v1.0"
    }
    nirwaste_by_seed = {
        row.seed: row for row in summaries if row.policy == "nirwaste-v1.0"
    }
    cases_by_seed = {case.seed: case for case in cases}
    per_seed: list[dict[str, object]] = []
    for summary in summaries:
        case = cases_by_seed[summary.seed]
        baseline_summary = baseline_by_seed.get(summary.seed)
        nirwaste_summary = nirwaste_by_seed.get(summary.seed)
        if baseline_summary is None or nirwaste_summary is None:
            continue
        per_seed.append(
            _policy_row(
                summary.seed,
                case.profile,
                case.stratum,
                summary.policy,
                summary,
                baseline_summary,
                nirwaste_summary,
            )
        )

    arm_ids = [name for name, _, _ in all_arms]
    item_index = {
        (row["seed"], row["item_id"], row["arm_id"]): row for row in item_rows
    }
    for row in item_rows:
        base = item_index.get((row["seed"], row["item_id"], "baseline-v1.0"))
        current = item_index.get((row["seed"], row["item_id"], "nirwaste-v1.0"))
        if base is None or current is None:
            row["comparison_status"] = "UNAVAILABLE: missing control run"
            continue
        demand = Decimal(str(row["demand_kg"]))
        fulfilled = Decimal(str(row["fulfilled_kg"]))
        baseline_demand = Decimal(str(base["demand_kg"]))
        baseline_fulfilled = Decimal(str(base["fulfilled_kg"]))
        current_demand = Decimal(str(current["demand_kg"]))
        current_fulfilled = Decimal(str(current["fulfilled_kg"]))
        rate = fulfilled * 100 / demand if demand else None
        baseline_rate = (
            baseline_fulfilled * 100 / baseline_demand if baseline_demand else None
        )
        control_rate = (
            current_fulfilled * 100 / current_demand if current_demand else None
        )
        base_waste = Decimal(str(base["expiry_waste_kg"]))
        waste = Decimal(str(row["expiry_waste_kg"]))
        control_waste = Decimal(str(current["expiry_waste_kg"]))
        row.update(
            {
                "comparison_status": "AVAILABLE",
                "fulfillment_percent": str(rate) if rate is not None else "UNDEFINED",
                "fulfillment_delta_vs_baseline_pp": str(rate - baseline_rate)
                if rate is not None and baseline_rate is not None
                else "UNDEFINED",
                "fulfillment_delta_vs_nirwaste_pp": str(rate - control_rate)
                if rate is not None and control_rate is not None
                else "UNDEFINED",
                "baseline_expiry_waste_kg": str(base_waste),
                "nirwaste_expiry_waste_kg": str(control_waste),
                "waste_delta_vs_baseline_kg": str(waste - base_waste),
                "waste_reduction_vs_baseline_percent": str(
                    (base_waste - waste) * 100 / base_waste
                )
                if base_waste
                else "UNDEFINED",
            }
        )

    pooled_item_rows: list[dict[str, object]] = []
    for arm_id in arm_ids:
        for item_id in ITEM_PRIORITY:
            for stratum_name, selected in (
                ("risk_six", RISK_SEEDS),
                ("normal_four", NORMAL_SEEDS),
                ("all_ten", DEVELOPMENT_SEEDS),
            ):
                rows = [
                    row
                    for row in item_rows
                    if row["arm_id"] == arm_id
                    and row["item_id"] == item_id
                    and row["seed"] in selected
                    and row.get("comparison_status") == "AVAILABLE"
                ]
                base_rows = [
                    row
                    for row in item_rows
                    if row["arm_id"] == "baseline-v1.0"
                    and row["item_id"] == item_id
                    and row["seed"] in selected
                ]
                current_rows = [
                    row
                    for row in item_rows
                    if row["arm_id"] == "nirwaste-v1.0"
                    and row["item_id"] == item_id
                    and row["seed"] in selected
                ]
                if (
                    len(rows) != len(selected)
                    or len(base_rows) != len(selected)
                    or len(current_rows) != len(selected)
                ):
                    pooled_item_rows.append(
                        {
                            "arm_id": arm_id,
                            "item_id": item_id,
                            "stratum": stratum_name,
                            "metrics_status": "INCOMPLETE; no imputation",
                            "seed_count": len(rows),
                        }
                    )
                    continue
                metric = _pooled_metrics(
                    rows, base_rows, current_rows, arm_id, stratum_name
                )
                pooled_item_rows.append({"item_id": item_id, **metric})

    pooled: list[dict[str, object]] = []
    acceptance: dict[str, dict[str, object]] = {}
    for arm_id in arm_ids:
        arm_complete = sum(
            row["status"] == "COMPLETED" and row["arm_id"] == arm_id
            for row in run_status
        ) == len(DEVELOPMENT_SEEDS)
        controls_complete = all(
            sum(
                row["status"] == "COMPLETED" and row["arm_id"] == control
                for row in run_status
            )
            == len(DEVELOPMENT_SEEDS)
            for control in ("baseline-v1.0", "nirwaste-v1.0")
        )
        rows_for_arm = [row for row in per_seed if row["arm_id"] == arm_id]
        rows_for_baseline = [
            row for row in per_seed if row["arm_id"] == "baseline-v1.0"
        ]
        rows_for_nirwaste = [
            row for row in per_seed if row["arm_id"] == "nirwaste-v1.0"
        ]
        if not (arm_complete and controls_complete):
            acceptance[arm_id] = {
                "status": "FAIL",
                "reason": "incomplete simulation coverage; no imputed metrics",
                "completed_seed_runs": sum(
                    row["status"] == "COMPLETED" and row["arm_id"] == arm_id
                    for row in run_status
                ),
                "expected_seed_runs": len(DEVELOPMENT_SEEDS),
            }
            for pool_name in ("risk_six", "normal_four", "all_ten"):
                pooled.append(
                    {
                        "arm_id": arm_id,
                        "stratum": pool_name,
                        "metrics_status": "INCOMPLETE; no imputation",
                        "seed_count": len(rows_for_arm),
                    }
                )
            continue
        groups = {
            "risk_six": (
                [row for row in rows_for_arm if row["stratum"] == "expiry_risk"],
                [row for row in rows_for_baseline if row["stratum"] == "expiry_risk"],
                [row for row in rows_for_nirwaste if row["stratum"] == "expiry_risk"],
            ),
            "normal_four": (
                [row for row in rows_for_arm if row["stratum"] == "normal"],
                [row for row in rows_for_baseline if row["stratum"] == "normal"],
                [row for row in rows_for_nirwaste if row["stratum"] == "normal"],
            ),
            "all_ten": (rows_for_arm, rows_for_baseline, rows_for_nirwaste),
        }
        metrics = {
            name: _pooled_metrics(
                values, baseline_values, nirwaste_values, arm_id, name
            )
            for name, (values, baseline_values, nirwaste_values) in groups.items()
        }
        pooled.extend(metrics.values())
        acceptance[arm_id] = _gates(
            metrics["risk_six"],
            metrics["normal_four"],
            metrics["all_ten"],
            fixture_pass,
            arm_complete and controls_complete,
        )

    candidate_ids = [
        name
        for name, _, _ in experimental_arms
        if name
        != "FACTORIAL:last_observation_naive-seven-day-current-objective-no-stock-guard-priority-budget"
    ]
    eligible = [
        arm_id for arm_id in candidate_ids if acceptance[arm_id]["status"] == "PASS"
    ]
    eligible.sort(
        key=lambda arm_id: (
            Decimal(
                str(
                    next(
                        row
                        for row in pooled
                        if row["arm_id"] == arm_id and row["stratum"] == "risk_six"
                    )["expiry_waste_kg"]
                )
            ),
            -Decimal(
                str(
                    next(
                        row
                        for row in pooled
                        if row["arm_id"] == arm_id and row["stratum"] == "risk_six"
                    )["fulfillment_percent"]
                )
            ),
            Decimal(
                str(
                    next(
                        row
                        for row in pooled
                        if row["arm_id"] == arm_id and row["stratum"] == "risk_six"
                    )["terminal_usable_kg"]
                )
            ),
            _integer(
                next(
                    row
                    for row in pooled
                    if row["arm_id"] == arm_id and row["stratum"] == "risk_six"
                ),
                "commitment_cost_idr",
            ),
            arm_id,
        )
    )
    selected_arm = eligible[0] if eligible else None
    overall = "PASS" if selected_arm is not None else "FAIL"
    result: dict[str, object] = {
        "protocol_version": PROTOCOL_VERSION,
        "configuration_sha256": expected_hash,
        "execution_started_at_utc": execution_started_at,
        "reproduction_command": "cd apps/api && /home/fahri/.local/bin/uv run --locked python -m api.policy_evaluation_v11",
        "development_seeds": list(DEVELOPMENT_SEEDS),
        "validation_seeds_generated_or_inspected": False,
        "strata": {"normal": list(NORMAL_SEEDS), "expiry_risk": list(RISK_SEEDS)},
        "scenario_manifest_sha256": manifest_hashes,
        "deterministic_fixture_count": len(fixtures),
        "deterministic_fixtures_passed": sum(
            row["status"] == "PASS" for row in fixtures
        ),
        "coverage_oracle": coverage,
        "arm_count_including_controls": len(all_arms),
        "isolated_ablation_count": len(_isolated_arms()),
        "factorial_arm_count": len(_factorial_arms()),
        "expected_simulation_runs": len(all_arms) * len(DEVELOPMENT_SEEDS),
        "completed_simulation_runs": sum(
            row["status"] == "COMPLETED" for row in run_status
        ),
        "failed_simulation_runs": sum(row["status"] == "FAILED" for row in run_status),
        "pooled_results": pooled,
        "pooled_item_results": pooled_item_rows,
        "acceptance_by_arm": acceptance,
        "selected_candidate": selected_arm,
        "development_outcome": overall,
        "selection_rule": _configuration()["metrics"],
        "source_fingerprint": _source_fingerprint(output),
        "runtime": {
            "python": platform.python_version(),
            "uv": subprocess.run(
                ["/home/fahri/.local/bin/uv", "--version"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip(),
            "sqlalchemy": version("sqlalchemy"),
            "psycopg": version("psycopg"),
        },
        "original_nw021_artifact_sha256_before": original_hashes_before,
    }
    if selected_arm is not None:
        arm_config = next(
            config for name, config, _ in experimental_arms if name == selected_arm
        )
        candidate = {
            "protocol_version": PROTOCOL_VERSION,
            "protocol_configuration_sha256": expected_hash,
            "source_fingerprint": _source_fingerprint(output),
            "development_input_manifest_sha256": hashlib.sha256(
                json.dumps(
                    manifest_hashes, sort_keys=True, separators=(",", ":")
                ).encode()
            ).hexdigest(),
            "arm_id": selected_arm,
            "experimental_policy": asdict(arm_config),
        }
        candidate_hash = _canonical_hash(candidate)
        candidate["configuration_sha256"] = candidate_hash
        candidate_path = output / "selected_candidate.json"
        candidate_path.write_text(
            json.dumps(candidate, indent=2, sort_keys=True) + "\n", "utf-8"
        )
        result["selected_candidate_configuration_sha256"] = candidate_hash

    daily_hash = _write_daily(
        output / "daily_outcomes.csv",
        daily_rows,
        cases_by_seed,
        manifest_hashes,
        {name: config for name, config, _ in all_arms},
    )
    per_seed_hash = _write_csv(output / "per_seed_policy_results.csv", per_seed)
    per_item_hash = _write_csv(output / "per_seed_item_results.csv", item_rows)
    pooled_item_hash = _write_csv(output / "pooled_item_results.csv", pooled_item_rows)
    pooled_hash = _write_csv(output / "pooled_policy_results.csv", pooled)
    run_status_hash = _write_csv(output / "run_status.csv", run_status)
    fixture_file = output / "fixture_results.json"
    fixture_file.write_text(
        json.dumps(fixtures, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    manifest_file = output / "scenario_manifests.json"
    manifest_file.write_text(
        json.dumps(scenario_manifests, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    result["artifact_sha256"] = {
        "daily_outcomes.csv": daily_hash,
        "per_seed_policy_results.csv": per_seed_hash,
        "per_seed_item_results.csv": per_item_hash,
        "pooled_item_results.csv": pooled_item_hash,
        "pooled_policy_results.csv": pooled_hash,
        "run_status.csv": run_status_hash,
        "fixture_results.json": hashlib.sha256(fixture_file.read_bytes()).hexdigest(),
        "scenario_manifests.json": hashlib.sha256(
            manifest_file.read_bytes()
        ).hexdigest(),
    }
    if _original_artifact_hashes(output.parent) != original_hashes_before:
        raise AssertionError("original NW-021 artifacts changed during NW-021A")
    result_path = output / "primary_results.json"
    result_path.write_text(
        json.dumps(result, indent=2, sort_keys=True, default=str) + "\n", "utf-8"
    )
    artifact_manifest = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(output.iterdir())
        if path.is_file() and path.name != "artifact_manifest.json"
    }
    (output / "artifact_manifest.json").write_text(
        json.dumps(artifact_manifest, indent=2, sort_keys=True) + "\n", "utf-8"
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("../../data/processed/policy-evaluation/nw021a-v1.1.0"),
    )
    parser.add_argument("--freeze-only", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    if args.freeze_only:
        print(freeze_protocol(output))
        return
    result = run_experiment(output)
    print(json.dumps(result, indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
