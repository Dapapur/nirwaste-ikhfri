"""Replay frozen NW-021A development inputs with isolated opening-lot copies."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROTOCOL_HASH = "824a73b647d4f4b5a253bfd6ebc02d09e6e58473d1cd4a1d2fdb8c87783bcbdd"
HISTORICAL_CANDIDATE_HASH = (
    "fdf5e991adb89a13dc946dbe5b172ead3273b8b2713c1fde71461382f7b8a2cb"
)
HISTORICAL_CANDIDATE_ID = (
    "FACTORIAL:trailing_7_day_mean-lead-review-current-objective-"
    "no-stock-guard-shared-marginal"
)
NW021A_REPORT_MARKER = (
    "\n### NW-021A development evaluation (2026-12-18; complete; development PASS)"
)


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_hash(value: dict[str, object]) -> str:
    return _sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def _repository() -> Path:
    return Path(__file__).resolve().parents[3]


def _wrapper_source(output_path: Path) -> str:
    return f"""from copy import deepcopy
import json
from pathlib import Path
from api import policy_evaluation_v11 as experiment

original = experiment.simulate_policy
def isolated(scenario, policy, **kwargs):
    lots = kwargs.get("opening_lots_at_evaluation", ())
    kwargs["opening_lots_at_evaluation"] = tuple(deepcopy(lot) for lot in lots)
    return original(scenario, policy, **kwargs)

experiment.simulate_policy = isolated
result = experiment.run_experiment(Path({str(output_path)!r}))
print(json.dumps({{
    "selected_candidate": result["selected_candidate"],
    "selected_candidate_configuration_sha256": result.get("selected_candidate_configuration_sha256"),
    "source_fingerprint": result["source_fingerprint"],
    "expected_simulation_runs": result["expected_simulation_runs"],
    "completed_simulation_runs": result["completed_simulation_runs"],
    "failed_simulation_runs": result["failed_simulation_runs"],
    "development_outcome": result["development_outcome"],
    "scenario_manifest_sha256": result["scenario_manifest_sha256"],
}}, sort_keys=True))
"""


def run() -> dict[str, object]:
    repository = _repository()
    target = repository / "data/processed/policy-evaluation/nw021a-v1.1.0-corrected"
    if target.exists():
        raise FileExistsError(f"refusing to overwrite corrected replay: {target}")

    evaluation_text = (repository / "docs/data/EVALUATION.md").read_text("utf-8")
    if NW021A_REPORT_MARKER not in evaluation_text:
        raise ValueError(
            "cannot reconstruct the NW-021A execution-time report snapshot"
        )
    evaluation_snapshot = (
        evaluation_text.split(NW021A_REPORT_MARKER, 1)[0].rstrip() + "\n"
    )

    work_parent = repository / "data/processed/policy-evaluation"
    with tempfile.TemporaryDirectory(
        prefix=".nw021a-isolated-replay-", dir=work_parent
    ) as work:
        root = Path(work)
        api_source = root / "apps/api/src/api"
        api_source.parent.mkdir(parents=True)
        shutil.copytree(
            repository / "apps/api/src/api",
            api_source,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        (root / "apps/api/uv.lock").parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repository / "apps/api/uv.lock", root / "apps/api/uv.lock")
        evaluation_copy = root / "docs/data/EVALUATION.md"
        evaluation_copy.parent.mkdir(parents=True, exist_ok=True)
        evaluation_copy.write_text(evaluation_snapshot, "utf-8")
        historical = repository / "data/processed/policy-evaluation/results"
        shutil.copytree(
            historical,
            root / "data/processed/policy-evaluation/results",
        )
        isolated_output = root / "data/processed/policy-evaluation/nw021a-v1.1.0"
        wrapper = _wrapper_source(isolated_output)
        env = os.environ.copy()
        env["PYTHONPATH"] = str(root / "apps/api/src")
        completed = subprocess.run(
            [sys.executable, "-c", wrapper],
            cwd=root / "apps/api",
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                "corrected NW-021A replay failed with exit "
                f"{completed.returncode}: {completed.stderr.strip()}"
            )
        summary = json.loads(completed.stdout.strip().splitlines()[-1])
        if (
            summary["expected_simulation_runs"] != 560
            or summary["completed_simulation_runs"] != 560
            or summary["failed_simulation_runs"] != 0
        ):
            raise AssertionError(
                "corrected development replay did not complete all 560 runs"
            )
        shutil.copytree(isolated_output, target)

    prior = json.loads(
        (
            repository
            / "data/processed/policy-evaluation/nw021a-v1.1.0/selected_candidate.json"
        ).read_text("utf-8")
    )
    corrected = json.loads((target / "selected_candidate.json").read_text("utf-8"))
    script_hash = _sha256(Path(__file__).read_bytes())
    manifest = {
        "status": "corrected paired development replay; original NW-021A artifacts preserved",
        "protocol_configuration_sha256": PROTOCOL_HASH,
        "historical_candidate_id": prior["arm_id"],
        "historical_candidate_configuration_sha256": prior["configuration_sha256"],
        "corrected_candidate_id": corrected["arm_id"],
        "corrected_candidate_configuration_sha256": corrected["configuration_sha256"],
        "selected_policy_identity_unchanged": corrected["arm_id"] == prior["arm_id"],
        "candidate_configuration_hash_unchanged": (
            corrected["configuration_sha256"] == prior["configuration_sha256"]
        ),
        "expected_historical_candidate_id": HISTORICAL_CANDIDATE_ID,
        "expected_historical_candidate_configuration_sha256": HISTORICAL_CANDIDATE_HASH,
        "execution_wrapper_sha256": script_hash,
        "source_fingerprint": summary["source_fingerprint"],
        "output_directory": str(target.relative_to(repository)),
        "results": summary,
        "original_artifacts_modified": False,
        "validation_seeds_used_for_selection": [],
    }
    manifest["correction_manifest_sha256"] = _canonical_hash(manifest)
    manifest_path = target / "correction_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    artifact_path = target / "artifact_manifest.json"
    artifacts = json.loads(artifact_path.read_text("utf-8"))
    artifacts["correction_manifest.json"] = _sha256(manifest_path.read_bytes())
    artifact_path.write_text(json.dumps(artifacts, indent=2, sort_keys=True) + "\n")
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return manifest


if __name__ == "__main__":
    run()
