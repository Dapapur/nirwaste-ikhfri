"""Reproducible synthetic operational scenario inputs."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import random
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from io import StringIO
from pathlib import Path

GENERATOR_VERSION = "1.0.0"
DEFAULT_SEED = 42
DEFAULT_START_DATE = date(2026, 1, 1)
HISTORICAL_DAYS = 120
EVALUATION_DAYS = 60
PERIOD_DAYS = HISTORICAL_DAYS + EVALUATION_DAYS
LOCATION_ID = "SIM-LOCATION-001"
QUANTITY_SCALE = Decimal("0.001")
WEEK_PATTERN = tuple(
    Decimal(value) for value in ("0.95", "0.95", "1.00", "1.00", "1.10", "1.20", "0.85")
)


@dataclass(frozen=True, slots=True)
class IngredientSpec:
    item_id: str
    name: str
    mean_daily_demand: Decimal
    noise_sigma: Decimal
    shelf_life_days: int
    lead_days: int
    pack_qty: Decimal
    min_order_qty: Decimal
    unit_cost_idr: Decimal


@dataclass(frozen=True, slots=True)
class SupplierTerm:
    term_id: str
    location_id: str
    item_id: str
    supplier_id: str
    lead_days: int
    pack_qty: Decimal
    min_order_qty: Decimal
    shelf_life_days: int
    unit_cost_idr: Decimal
    currency: str
    active: bool
    source_id: str


@dataclass(frozen=True, slots=True)
class InitialBatch:
    batch_id: str
    location_id: str
    item_id: str
    received_on: date
    expiry_on: date
    opening_qty: Decimal
    unit: str
    eligibility: str
    source_id: str


@dataclass(frozen=True, slots=True)
class DemandPoint:
    record_id: str
    location_id: str
    item_id: str
    day_index: int
    period: date
    quantity: Decimal
    unit: str
    target_kind: str
    availability_flag: None
    source_id: str


@dataclass(frozen=True, slots=True)
class Scenario:
    source_id: str
    seed: int
    start_date: date
    ingredients: tuple[IngredientSpec, ...]
    supplier_terms: tuple[SupplierTerm, ...]
    initial_batches: tuple[InitialBatch, ...]
    historical_demand: tuple[DemandPoint, ...]
    evaluation_demand: tuple[DemandPoint, ...]


INGREDIENTS = (
    IngredientSpec(
        "SYN-RICE",
        "Rice",
        Decimal(10),
        Decimal("1.8"),
        30,
        2,
        Decimal(5),
        Decimal(5),
        Decimal(15000),
    ),
    IngredientSpec(
        "SYN-CHICKEN",
        "Chicken",
        Decimal(8),
        Decimal("2.2"),
        4,
        1,
        Decimal(2),
        Decimal(2),
        Decimal(45000),
    ),
    IngredientSpec(
        "SYN-VEGETABLES",
        "Vegetables",
        Decimal(6),
        Decimal("2.0"),
        3,
        1,
        Decimal(1),
        Decimal(1),
        Decimal(20000),
    ),
    IngredientSpec(
        "SYN-EGGS",
        "Eggs",
        Decimal(4),
        Decimal("1.3"),
        14,
        2,
        Decimal(1),
        Decimal(1),
        Decimal(30000),
    ),
    IngredientSpec(
        "SYN-MILK",
        "Milk",
        Decimal(3),
        Decimal("0.9"),
        7,
        1,
        Decimal(1),
        Decimal(1),
        Decimal(18000),
    ),
)


def _quantity(value: float | Decimal) -> Decimal:
    return Decimal(str(value)).quantize(QUANTITY_SCALE, rounding=ROUND_HALF_UP)


def generate_scenario(
    seed: int = DEFAULT_SEED,
    start_date: date = DEFAULT_START_DATE,
) -> Scenario:
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer")

    rng = random.Random(seed)
    source_id = f"synthetic-scenario-v{GENERATOR_VERSION}-seed-{seed}"
    supplier_terms: list[SupplierTerm] = []
    initial_batches: list[InitialBatch] = []
    historical_demand: list[DemandPoint] = []
    evaluation_demand: list[DemandPoint] = []

    for item_index, ingredient in enumerate(INGREDIENTS, start=1):
        supplier_terms.append(
            SupplierTerm(
                term_id=f"TERM-{seed:02d}-{item_index:03d}",
                location_id=LOCATION_ID,
                item_id=ingredient.item_id,
                supplier_id=f"SYN-SUPPLIER-{item_index:03d}",
                lead_days=ingredient.lead_days,
                pack_qty=ingredient.pack_qty,
                min_order_qty=ingredient.min_order_qty,
                shelf_life_days=ingredient.shelf_life_days,
                unit_cost_idr=ingredient.unit_cost_idr,
                currency="IDR",
                active=True,
                source_id=source_id,
            )
        )

        for batch_index in range(1, 3):
            days_to_expiry = rng.randint(1, ingredient.shelf_life_days)
            expiry_on = start_date + timedelta(days=days_to_expiry)
            initial_batches.append(
                InitialBatch(
                    batch_id=f"BATCH-{seed:02d}-{item_index:03d}-{batch_index:02d}",
                    location_id=LOCATION_ID,
                    item_id=ingredient.item_id,
                    received_on=expiry_on - timedelta(days=ingredient.shelf_life_days),
                    expiry_on=expiry_on,
                    opening_qty=_quantity(
                        ingredient.mean_daily_demand * rng.randint(1, 3)
                    ),
                    unit="kg",
                    eligibility="eligible",
                    source_id=source_id,
                )
            )

        for day_index in range(PERIOD_DAYS):
            period = start_date + timedelta(days=day_index)
            expected = float(
                ingredient.mean_daily_demand * WEEK_PATTERN[period.weekday()]
            )
            realized = max(0.0, rng.gauss(expected, float(ingredient.noise_sigma)))
            point = DemandPoint(
                record_id=f"DEMAND-{seed:02d}-{item_index:03d}-{day_index:03d}",
                location_id=LOCATION_ID,
                item_id=ingredient.item_id,
                day_index=day_index,
                period=period,
                quantity=_quantity(realized),
                unit="kg",
                target_kind="simulated_demand",
                availability_flag=None,
                source_id=source_id,
            )
            if day_index < HISTORICAL_DAYS:
                historical_demand.append(point)
            else:
                evaluation_demand.append(point)

    return Scenario(
        source_id=source_id,
        seed=seed,
        start_date=start_date,
        ingredients=INGREDIENTS,
        supplier_terms=tuple(supplier_terms),
        initial_batches=tuple(initial_batches),
        historical_demand=tuple(historical_demand),
        evaluation_demand=tuple(evaluation_demand),
    )


def _decimal(value: Decimal) -> str:
    return format(value, "f")


def _csv(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> bytes:
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


def _render_files(scenario: Scenario) -> dict[str, bytes]:
    source_id = scenario.source_id
    files = {
        "ingredients.csv": _csv(
            (
                "item_id",
                "name",
                "unit",
                "mean_daily_demand",
                "noise_sigma",
                "weekday_multipliers",
                "source_id",
            ),
            [
                (
                    item.item_id,
                    item.name,
                    "kg",
                    _decimal(item.mean_daily_demand),
                    _decimal(item.noise_sigma),
                    ",".join(_decimal(value) for value in WEEK_PATTERN),
                    source_id,
                )
                for item in scenario.ingredients
            ],
        ),
        "supplier_terms.csv": _csv(
            (
                "term_id",
                "location_id",
                "item_id",
                "supplier_id",
                "lead_days",
                "pack_qty",
                "min_order_qty",
                "shelf_life_days",
                "unit_cost_idr",
                "currency",
                "active",
                "source_id",
            ),
            [
                (
                    term.term_id,
                    term.location_id,
                    term.item_id,
                    term.supplier_id,
                    str(term.lead_days),
                    _decimal(term.pack_qty),
                    _decimal(term.min_order_qty),
                    str(term.shelf_life_days),
                    _decimal(term.unit_cost_idr),
                    term.currency,
                    str(term.active).lower(),
                    term.source_id,
                )
                for term in scenario.supplier_terms
            ],
        ),
        "initial_batches.csv": _csv(
            (
                "batch_id",
                "location_id",
                "item_id",
                "received_on",
                "expiry_on",
                "opening_qty",
                "unit",
                "eligibility",
                "source_id",
            ),
            [
                (
                    batch.batch_id,
                    batch.location_id,
                    batch.item_id,
                    batch.received_on.isoformat(),
                    batch.expiry_on.isoformat(),
                    _decimal(batch.opening_qty),
                    batch.unit,
                    batch.eligibility,
                    batch.source_id,
                )
                for batch in scenario.initial_batches
            ],
        ),
    }

    def demand_rows(points: tuple[DemandPoint, ...]) -> list[tuple[str, ...]]:
        return [
            (
                point.record_id,
                point.location_id,
                point.item_id,
                str(point.day_index),
                point.period.isoformat(),
                _decimal(point.quantity),
                point.unit,
                point.target_kind,
                ""
                if point.availability_flag is None
                else str(point.availability_flag).lower(),
                point.source_id,
            )
            for point in points
        ]

    demand_headers = (
        "record_id",
        "location_id",
        "item_id",
        "day_index",
        "period",
        "quantity",
        "unit",
        "target_kind",
        "availability_flag",
        "source_id",
    )
    files["historical_demand.csv"] = _csv(
        demand_headers, demand_rows(scenario.historical_demand)
    )
    files["evaluation_demand.csv"] = _csv(
        demand_headers, demand_rows(scenario.evaluation_demand)
    )
    return files


def write_scenario(scenario: Scenario, output_dir: Path) -> dict[str, object]:
    files = _render_files(scenario)
    output_dir.mkdir(parents=True, exist_ok=True)
    file_manifest = {
        name: {
            "size_bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        }
        for name, content in sorted(files.items())
    }
    dataset_digest = hashlib.sha256()
    for name, content in sorted(files.items()):
        dataset_digest.update(name.encode("utf-8") + b"\0" + content)

    first_evaluation = scenario.evaluation_demand[0].period
    manifest: dict[str, object] = {
        "source_id": scenario.source_id,
        "provenance": "synthetic",
        "public_dataset_inputs": False,
        "demand_is_latent": True,
        "generator_version": GENERATOR_VERSION,
        "python_version": platform.python_version(),
        "seed": scenario.seed,
        "start_date": scenario.start_date.isoformat(),
        "period_days": PERIOD_DAYS,
        "historical_days": HISTORICAL_DAYS,
        "evaluation_days": EVALUATION_DAYS,
        "historical_end_date": scenario.historical_demand[-1].period.isoformat(),
        "evaluation_start_date": first_evaluation.isoformat(),
        "evaluation_end_date": scenario.evaluation_demand[-1].period.isoformat(),
        "demand_rows": len(scenario.historical_demand)
        + len(scenario.evaluation_demand),
        "initial_batch_rows": len(scenario.initial_batches),
        "supplier_term_rows": len(scenario.supplier_terms),
        "dataset_sha256": dataset_digest.hexdigest(),
        "files": file_manifest,
        "limitations": [
            "All demand, inventory and supplier values are synthetic assumptions, not observed business data.",
            "Demand rows represent latent simulated demand; no fulfillment, availability or policy result is generated.",
            "The fixed calendar is a deterministic simulation anchor, not an observed date range.",
        ],
    }
    for name, content in files.items():
        (output_dir / name).write_bytes(content)
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def _default_output_dir() -> Path:
    return Path(__file__).resolve().parents[4] / "data/processed/synthetic/seed-42-v1"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a synthetic NIRWASTE scenario."
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--output", type=Path, default=_default_output_dir())
    args = parser.parse_args()
    scenario = generate_scenario(args.seed)
    manifest = write_scenario(scenario, args.output)
    summary = {
        "output": str(args.output),
        "manifest": manifest,
        "demand_quantity_kg": {
            "min": _decimal(
                min(
                    point.quantity
                    for point in (
                        *scenario.historical_demand,
                        *scenario.evaluation_demand,
                    )
                )
            ),
            "max": _decimal(
                max(
                    point.quantity
                    for point in (
                        *scenario.historical_demand,
                        *scenario.evaluation_demand,
                    )
                )
            ),
            "zero_rows": sum(
                point.quantity == 0
                for point in (*scenario.historical_demand, *scenario.evaluation_demand)
            ),
        },
    }
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
