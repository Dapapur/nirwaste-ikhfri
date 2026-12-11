# NIRWASTE - System Design
Version 0.1.0 | Proposed | 2026-12-11

## Decision and scope
Read PRD.md and P03 specifications before implementation. Single-location competition MVP, not a production-scale claim. Propose a modular Python backend with FastAPI, PostgreSQL, a Next.js TypeScript frontend, and offline Python model training. Use direct LLM tool calling behind a server adapter; no multi-agent framework required. Alternatives: a single Python web application reduces tooling but limits the desired interactive UI; SQLite simplifies local demos but PostgreSQL offers concurrent transactional stock and approval operations. Separate ML microservices add deployment and network complexity without an established workload. Validate these choices in a thin vertical slice; resolve stable supported versions through official tooling at implementation. No dependencies installed yet.

## Runtime boundaries
```mermaid
flowchart LR
  U[Operator] --> W[Web UI]
  W --> A[Backend API]
  A --> D[Domain services]
  D --> P[(PostgreSQL)]
  D --> F[Forecast inference]
  D --> R[FEFO and procurement]
  A --> G[Agent orchestrator]
  G --> D
  G --> L[LLM provider]
  T[Offline training and replay] --> M[Versioned model artifacts]
  M --> F
```
Frontend renders structured API outputs; no business calculations or secrets in browser. Backend owns authorization, validation, transactions and domain invariants. Forecast, risk and procurement are independently testable modules. Offline training and policy replay are separate commands, not request-path workloads. Model artifacts are trusted local build outputs with manifest, checksum and version; never deserialize user-uploaded executable models. No Redis, queue, Kubernetes or vector database by default. If measured request latency requires durable jobs, introduce job execution separately with bounded concurrency and polling; do not claim asynchronous work before it exists.

## Logical persistence model
Use DATA_SPECIFICATION.md as the field and unit authority. UUID identifiers; exact numeric quantities and integer IDR; business dates Asia/Jakarta and audit timestamps UTC. Every operational record belongs to an authorized location or isolated scenario. Benchmark datasets remain offline, never mixed with live inventory.

| Table | Key relationships and constraints |
|---|---|
| users, locations, memberships | user/location membership with operator or viewer role; single location in MVP |
| data_sources, import_runs | source metadata, provenance parents, hash, schema version, row counts and idempotency |
| items | location, canonical unit, optional verified mass conversion, source |
| demand_history | item/location/source series and period uniqueness; target kind and granularity explicit |
| inventory_batches | item, receipt and expiry dates, eligibility, source; expiry is first unusable date |
| inventory_movements | batch FK, positive quantity, event kind, event ID unique; append-only ledger |
| supplier_terms | item and supplier reference, lead time, pack, minimum order, shelf life, cost |
| inbound | item, confirmed arrival, quantity, expiry, status |
| waste_records | unique discard movement FK; measured/estimated/simulated distinction |
| analysis_snapshots | immutable input state revision, cutoff, location, provenance |
| forecast_runs, forecast_points | snapshot/model version, item/date/quantity, status and limitations |
| risk_reports | snapshot and forecast references, structured batch results |
| procurement_plans | snapshot and forecast refs, constraints, line results and residual risk |
| proposals, proposal_decisions | plan reference, version, status; unique final decision per proposal version, actor and time |
| agent_runs | scoped actor, tool evidence IDs, bounded execution status; redact secrets |
```
location -> items -> batches -> movements -> waste record
location -> snapshots -> forecasts -> risk reports / procurement plans
procurement plan -> proposal -> decision
```
Recipe mapping only if menu inputs are supported. Physical migrations follow actual data profiling. Use FK and CHECK constraints for local invariants; transactionally lock the relevant batch before appending movements and reject negative resulting balance. Ledger is authoritative; receipt must not be double-counted as initial stock. Use a location revision incremented transactionally for decision-relevant mutations, including demand, stock, supplier terms and inbound. Lock location revision before batch locks consistently. Analysis captures consistent inputs and revision; expensive computation occurs outside write transactions. Approval rechecks current revision, proposal version and expiry atomically. Approval never creates inbound orders or inventory movements. Duplicate retry returns original result only when actor, scope and payload match.

## Security and reliability
Server-derived identity and location authorization for every record and tool; use established authentication library, secure HttpOnly same-site cookies, CSRF protection for cookie-authenticated mutations, TLS in deployment. No public self-registration needed for competition demo; provision controlled operator/viewer accounts. Parameterized queries; strict CSV size/row limits, schema validation, no execution of uploads. Secrets only in server environment; no raw prompts or credentials in logs. Rate-limit agent, validate tool input/output, cap 8 tool calls and 30 seconds per run initially, enforce cancellation and bounded provider retries with jitter. Agent can create pending proposals only. Separate human approval route. No arbitrary shell, network or SQL tools. Provider failure must leave non-LLM engines usable. Explicit unavailable states, never fake predictions. Structured logs with request IDs, latency, failures and audit events; readiness checks database, liveness checks process. Backup and restore test before public demo. No deploy or real purchase without authorization.

## Verification gates
Thin slice: import -> batch ledger -> forecast -> risk -> plan -> pending proposal -> human decision. Test invalid units, expired batch, concurrent depletion, duplicate import, stale approval, cross-location access, provider outage and bounded agent execution. Replay isolated from live ledger. Measure actual CPU/RAM/latency on target hardware before adding infrastructure. No scale or performance claims before testing. Open: competition rubric, licenses, raw data, provider choice, exact versions and deployment capacity. Rollback through reversible migrations and backups; do not destructively reset operator records.
