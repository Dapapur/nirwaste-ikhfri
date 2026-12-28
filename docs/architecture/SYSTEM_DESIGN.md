# NIRWASTE - System Design
Version 0.1.0 | Proposed | 2026-12-11

## Decision and scope
NIRWASTE is a single-location decision-support MVP, not an autonomous purchasing system or production-scale claim. The owner-approved stack is Next.js and TypeScript; FastAPI and Python; PostgreSQL with SQLAlchemy and Alembic; offline Python model training; and direct Gemini tool calling through the locked `google-genai` SDK. Gemini credentials and model identity are server-only configuration. The backend disables provider automatic function execution and remains the sole validator and executor of the six allowlisted tools. No multi-agent framework is used. The LLM only orchestrates deterministic services and may create a pending proposal; human approval remains separate. Competition eligibility remains an external owner gate.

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

NW-007R approved identity contract: keep users.id and locations.id as internal integer primary keys, add unique non-null public UUIDs to users and locations, and serialize only public UUIDs. Membership and session foreign keys remain unchanged. Resolve a route's public location UUID to its internal location row in the same server-side membership query before any master-data access.

| Table | Key relationships and constraints |
|---|---|
| users, locations, memberships, sessions | preserve internal integer user/location keys and current FKs; add public user/location UUIDs; user/location UUIDs are serialized by the API; server-side role checks remain based on current memberships |
| data_sources, source_parents, import_runs | location-scoped source UUIDs; unique `(location, kind, generator_run_id)` synthetic identity or `(location, kind, origin, version, content_hash)` observed/derived identity; same-location parent lineage and transformation version; schema version, row counts and idempotency |
| items | location UUID scope resolved internally; UUID item ID, canonical unit, optional verified mass conversion, source |
| suppliers | UUID supplier ID, internal location FK, immutable location-unique business code, name, active status, created timestamp; deactivate without deletion and atomically deactivate active terms |
| supplier_terms | same-location item, supplier and source FKs; lead time, pack, minimum, shelf life, integer IDR cost, active/version; unique active item/location partial index; reactivation of a supplier does not reactivate terms |
| item_external_ids, supplier_external_ids | unique location/source/entity external identifier mappings with FKs to the canonical entity; reused transactionally on repeated imports |
| idempotency_records | actor, internal location, route, key and request digest scoped together; identical retries return the stored result, mismatched payloads conflict |
| demand_imports, demand_observations | unique location/source/content hash import identity; transactional import manifest and row set; same-location item/source FKs; source-local record ID; unique location/item/period/granularity; decimal quantity, target kind and nullable availability retained |
| inventory_batches | item, receipt and expiry dates, eligibility, source; expiry is first unusable date |
| inventory_movements | batch FK, positive quantity, event kind, event ID unique; append-only ledger |
| inbound | same-location item and optional supplier, arrival, positive quantity/unit, optional expiry, source, pending/confirmed/received status, version and unique received-batch reference; receipt is transactional |
| waste_records | positive quantity, reason, occurrence time and source; same-location batch and uniquely linked discard movement; measured/estimated/simulated distinction |
| analysis_snapshots and snapshot_* | immutable same-location copies of item/source, ledger-derived batch balances, pre-cutoff demand, confirmed inbound and active supplier terms at a locked location revision |
| forecast_runs, forecast_points, forecast_run_sources | snapshot/model version, provisional status, per-item outcome, item/date/quantity, source provenance and limitations |
| risk_reports, risk_report_forecasts, risk_item_results, risk_day_results, risk_batch_results | immutable snapshot/forecast/model/source references, location revision, algorithm version, item/day/batch projections, limitations and status; same-location constraints and decimal quantities |
| procurement_plans, procurement_plan_forecasts, procurement_plan_lines | same-location snapshot/risk/forecast refs, copied model/source and supplier-term evidence, location revision, cutoff, algorithm version, budget and remaining budget, ordered priority, bounds, per-item order/cost/expiry/unmet/waste/safety deficit and limitations; immutable after creation |
| proposals, proposal_decisions | plan reference, version, status; unique final decision per proposal version, actor and time |
| agent_runs | authenticated actor/location audit, provider/model, sanitized tool outcomes, scoped evidence IDs, bounded status; no prompts, credentials or hidden reasoning |
```
location -> items -> batches -> movements -> waste record
location -> confirmed inbound -> receipt batch -> receipt movement
location -> snapshots -> forecasts -> risk reports / procurement plans
procurement plan -> proposal -> decision
```
Recipe mapping only if menu inputs are supported. Physical migrations follow actual data profiling. Use FK and CHECK constraints for local invariants; transactionally lock the relevant batch before appending movements and reject negative resulting balance. Ledger is authoritative; receipt must not be double-counted as initial stock. Increment the location revision transactionally for decision-relevant mutations, including demand, items, stock, supplier terms and inbound. Every writer locks the location row before batch or supplier-term locks. Snapshot capture holds that same location lock while it copies the revision, demand before cutoff, ledger-derived physical/usable batches, confirmed inbound and active supplier terms; forecast computation uses only copied snapshot rows. This makes the capture linearizable without holding a write transaction during forecast computation. Proposal expiry is the earlier of creation plus 24 hours and midnight after the plan cutoff in Asia/Jakarta, stored in UTC; expiration is evaluated lazily and never creates a decision. Decision checks revision, version and expiry after location and proposal locks. Terminal decisions remain terminal; exact idempotent retries replay their response after expiration. Approval never creates inbound orders or inventory movements.

The NW-007 migration is additive: backfill new public UUID columns for existing users and locations, then enforce uniqueness and non-nullability without changing internal keys, memberships, sessions or existing rows. Active supplier-term uniqueness is enforced by a PostgreSQL partial unique index so concurrent writes cannot create two active terms. Each location-scoped read/write predicates on the resolved internal location ID; composite foreign keys prevent cross-location item, supplier and source references. Source-scoped item and supplier external-ID mappings have unique keys and same-location foreign keys; only master-data mapping required by current routes is persisted.

The NW-017 metrics route is a deterministic read-only service over existing records, not an analytics store or model call. It runs under a repeatable-read transaction, rechecks membership, derives inventory only from the movement ledger, and reads persisted demand, waste, forecast, risk, procurement and proposal evidence. API and agent `get_metrics` use the same service and filters. Returned values preserve per-item canonical units, source/target/measurement/model provenance, effective proposal state and unavailable evidence; estimates remain distinct from observations and actual expenditure.

NW-010 keeps inventory balance exclusively in the signed movement ledger. Waste locks its batch, checks physical ledger balance, then inserts a `discard` movement and linked waste record atomically; expired stock can be disposed while physical quantity remains. Confirmed inbound is not stock until its row-locked receipt action inserts one batch and one `receipt` movement and transitions the inbound to received in the same transaction. Expected version and idempotency protect replay and concurrent receipt; no supplier order or payment is performed.

## Security and reliability
Security contract: server-side sessions use secure HttpOnly same-site cookies, are revocable, and require CSRF protection for cookie-authenticated mutations. The server enforces current location membership and operator/viewer role at every record and tool boundary. Accounts and memberships are provisioned through the administrative CLI; public self-registration is unavailable. Passwords use Argon2id. Queries are parameterized, imports validated, and uploaded content is never executed. Secrets remain in API server environment; prompts and credentials are not logged. Gemini calls use native function declarations with provider-side auto-execution disabled. Server-side argument validation, location-scoped services and evidence checks gate every call. A run allows at most eight tool calls and 30 seconds. Gemini request timeouts are millisecond-valued, capped by the remaining deadline, and use one provider attempt; requests are skipped below the observed 10-second provider minimum and report `execution_deadline_exceeded`. The same-origin agent proxy permits 35 seconds, leaving five seconds beyond the backend orchestration limit for audit persistence and response delivery. No external-provider request occurs while a database transaction or location lock is held. If response delivery is uncertain, the browser retains the exact body and idempotency key for explicit same-key replay; it does not start a replacement mutation. The agent can create pending proposals only; approval is a separate human operation. No arbitrary shell, filesystem, SQL, network, order or payment tools exist. Provider failure leaves non-LLM services usable and is returned as an explicit status. Agent audit rows preserve tool outcomes and evidence references without prompts, secrets or hidden reasoning.

## Verification gates
Thin slice: import -> batch ledger -> forecast -> risk -> plan -> pending proposal -> human decision. Test invalid units, expired batch, concurrent depletion, duplicate import, stale approval, cross-location access, provider outage and bounded agent execution. Replay isolated from live ledger. Measure actual CPU/RAM/latency on target hardware before adding infrastructure. No scale or performance claims before testing. Open: competition rubric, licenses, raw data, provider choice, exact versions and deployment capacity. Rollback through reversible migrations and backups; do not destructively reset operator records.
