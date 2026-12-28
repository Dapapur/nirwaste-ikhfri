# NIRWASTE Codex implementation plan
Version 0.1.0 | Proposed | 2026-12-11

## Entry and milestone gates
Use BACKLOG.md for task dependencies; AGENTS.md and the relevant specifications for behavior. A milestone is verified only when its required task evidence is recorded. No implementation milestone, runtime, dataset or model is verified by this documentation reconciliation.

| Gate | Exit evidence |
|---|---|
| M00 | NW-000 audit and NW-000R cross-document reconciliation approved; NW-001 bootstrap criteria recorded |
| M01 | Enter with NW-000R complete and tooling compatibility verified for the owner-approved stack. Exit with reproducible local build, database migration, authenticated session and CI evidence. Competition compliance is an external gate. |
| M02 | NW-005 remains an explicit blocked public-benchmark gate until rights and profiling are verified; NW-006 independently produces deterministic synthetic inputs without public data. |
| M03 | NW-007R master-data identity and supplier lifecycle decisions are owner-approved. NW-007 establishes authenticated master data with migration, provenance and location-isolation tests; NW-008+ deliver imports, inventory and waste ledger. |
| M04 | Separate synthetic forecast validation from the NW-005-gated public benchmark. Synthetic-path models remain provisional; select the applicable model on the public benchmark, integrate it, and rerun affected downstream evaluations before NW-022. |
| M05 | Tested expiry projection and feasible constrained procurement |
| M06 | Human-only approval and bounded real agent tools; negative cases pass |
| M07 | Real API-backed operator workflow and accessible UI |
| M08 | Reproducible paired evaluation and full acceptance report |
| M09 | Release readiness per P08; explicit owner deployment authorization |

## Execution policy
Execute one task or a tightly coupled set with explicit authorization. Start with repository discovery, git status and baseline. Establish the behavior contract and independent test oracle before implementation. Use official generators, registry-verified compatible stable dependencies and lockfiles. Avoid unrelated changes, destructive commands and premature infrastructure. Keep secrets in environment; never commit dataset contents whose terms prohibit redistribution. A failed or unavailable check remains failed or NOT RUN. Do not auto-advance past blocked dependencies. Owner decides material product/security changes; update source contract before dependent implementation. Preserve user changes; do not commit, push or deploy without authorization.

## First Codex prompt (NW-000; read-only)

```text
You are the implementation engineer for NIRWASTE. Read AGENTS.md and all existing Markdown specifications under docs/, including docs/planning/BACKLOG.md and IMPLEMENTATION_PLAN.md.
Execute NW-000 only. Do not write application code, install dependencies, scaffold projects, download datasets, alter files, commit, push or deploy.
Inspect the working tree, existing instructions and document inventory. Compare PRD functional requirements and business invariants against data/AI/evaluation, system/API, UI and engineering contracts. Identify exact source paths and sections for missing requirements, incompatible assumptions, endpoints, permissions, units, data provenance and evaluation gates. Verify the original competition brief if present; otherwise report it missing. Distinguish confirmed facts from draft decisions.
Return: document inventory, conflicts with evidence and severity, minimal proposed resolutions, owner decisions required, blocked task IDs and independently executable tasks, and readiness recommendation for NW-001. Do not invent missing evidence or claim tests ran. Stop after the audit report.
```

NW-000R follows the read-only NW-000 audit. It may update only the specifications needed to reconcile their contracts. Record owner-approved choices, keep competition compliance and dataset permissions as external gates, then proceed to NW-001 when technical prerequisites are verified.

## Subsequent task prompt template

```text
Execute task [ID] from docs/planning/BACKLOG.md only. Read AGENTS.md and the relevant source specifications. Verify dependencies with actual evidence. Preserve user changes and unrelated behavior. State scope, invariants, negative cases and acceptance checks. If contracts conflict, stop affected work and report source references. Implement the smallest coherent change, using independent tests. Run applicable checks and inspect git diff --check. Report changed files, requirements, commands/results, blockers, risks and next eligible task. Do not commit, push or deploy without authorization.
```

## Evidence report format
- Task ID / outcome: VERIFIED, BLOCKED, or NOT VERIFIED.
- Scope and requirement IDs; changed paths; behavior changed/preserved.
- Baseline and final commands with actual exit status and relevant output.
- Acceptance criteria individually mapped to evidence; test changes and rationale.
- Findings with file/line or document section, risks, unresolved decisions and next eligible task.

## Handoff
Extract this archive at repository root. Preserve P01-P06 documents. Run NW-000 before bootstrap; do not treat its output as approval for all subsequent tasks. P08 will specify operational release and demo requirements.
