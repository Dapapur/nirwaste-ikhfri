# NIRWASTE

![NIRWASTE logo](apps/web/public/logo/nirwaste-lockup-green.svg)

**Intelligent Food Procurement & Waste Prevention Agent**

Small food-service teams must decide what to buy before they know exactly what they will use. NIRWASTE brings stock, expiry dates, demand history, supplier terms, and budgets into one location-scoped workspace. It forecasts demand, projects expiry risk, and prepares procurement recommendations for a human decision. Approval records the operator's decision without placing an order or making a payment.

**Status:** proposed research prototype release candidate `v0.1.0`. See [development status](#development-status) for outstanding acceptance work.

## Key features

- **Inventory and suppliers.** Track physical and usable stock by batch, record ledger movements and receipts, and manage suppliers and their terms.
- **Demand and expiry risk.** Import historical demand from CSV, generate forecasts from saved snapshots, and project batch expiry using first-expired, first-out (FEFO) for eligible stock.
- **Procurement and approval.** Generate recommendations within an explicit budget, priorities, order bounds, and supplier constraints. Review the evidence before approving or rejecting a proposal.
- **AI assistant.** Gemini uses native function calling to run approved tools and can create pending proposals. Only an authorized operator can decide a proposal.
- **Waste and analytics.** Record batch-level disposal and track dashboard metrics with separate provenance for recorded waste, projections, and simulations.
- **Access control.** Operator and viewer memberships are scoped to a location and enforced by the backend.

## Prerequisites

| Software | Version or capability | Official installation guide |
| --- | --- | --- |
| Git | Required for a checkout | [Git](https://git-scm.com/install/) |
| Node.js | 24.x per the frontend manifest | [Node.js](https://nodejs.org/en/download) |
| Bun | 1.4.5 per the package manager pin | [Bun](https://bun.com/docs/installation) |
| Python | 3.14.x per the backend manifest | [Python](https://www.python.org/downloads/) |
| uv | 0.13.14 used for the documented setup. The build uses `uv_build==0.13.14`. | [uv](https://docs.astral.sh/uv/getting-started/installation/) |
| Docker | Running Docker Engine | [Docker Engine](https://docs.docker.com/engine/install/) |
| Docker Compose | `docker compose` with `up --wait` support | [Docker Compose](https://docs.docker.com/compose/install/) |

## Getting started

Clone from your authorized Git remote or use an existing checkout. From the parent directory, replace the placeholder with the remote URL:

```sh
git clone '<repository-url>' nirwaste
cd nirwaste
```

1. **Repository root** — install dependencies and copy the environment templates on a fresh checkout.

   ```sh
   (cd apps/web && bun install --frozen-lockfile)
   (cd apps/api && uv sync --locked)
   cp -n apps/api/.env.example apps/api/.env
   cp -n apps/web/.env.example apps/web/.env.local
   ```

2. **Repository root** — create a private `.env` with `POSTGRES_PASSWORD` set to a strong local password. Set the matching `DATABASE_URL` in `apps/api/.env`. Percent-encode special characters in the URL password. Keep all three local configuration files out of Git. Start PostgreSQL and verify connectivity.

   ```sh
   docker compose up -d --wait postgres
   docker compose exec -T postgres psql -U nirwaste -d nirwaste -c 'SELECT current_database();'
   ```

3. **`apps/api`** — confirm `DATABASE_URL` points to the intended local development database and review pending revisions before migrating. Provision the first operator and location. Enter a password interactively.

   ```sh
   uv run --locked alembic upgrade head
   uv run --locked alembic current
   uv run --locked python -m api.provision --email operator@example.test --location "Main location" --role operator
   ```

4. **`apps/api`, backend terminal** — start FastAPI.

   ```sh
   uv run --locked uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload
   ```

5. **`apps/web`, frontend terminal** — start Next.js.

   ```sh
   bun run dev --hostname 127.0.0.1 --port 3000
   ```

6. Open [http://127.0.0.1:3000](http://127.0.0.1:3000) and sign in with the account you provisioned. Check [API liveness](http://127.0.0.1:8000/health/live) and [database readiness](http://127.0.0.1:8000/health/ready) if sign-in fails.

## Environment variables

| Variable | Where | Required | Purpose and safe example |
| --- | --- | --- | --- |
| `POSTGRES_PASSWORD` | Root `.env` | Yes for Compose | Local database password, e.g. a private value in place of `<local-password>`. |
| `DATABASE_URL` | `apps/api/.env` | Yes for API and migrations | `postgresql+psycopg://nirwaste:<encoded-password>@127.0.0.1:55432/nirwaste` |
| `DB_CONNECT_TIMEOUT_SECONDS` | `apps/api/.env` | Optional | PostgreSQL connection timeout. Default `2`, valid range `1–10` seconds. |
| `UVICORN_HOST`, `UVICORN_PORT` | Backend process environment | Optional | `127.0.0.1`, `8000`. The commands above set these explicitly. |
| `PORT` | Frontend process environment | Optional | `3000`. The commands above set the port explicitly. |
| `API_INTERNAL_URL` | `apps/web/.env.local` | Optional locally | Server-side proxy target. Default `http://127.0.0.1:8000`. |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | `apps/api/.env` | Required together for live Gemini | Leave blank to disable provider use. Replace `<api-key>` and `<model-id>` with authorized values. |
| `TEST_DATABASE_URL` | Shell | Required for integration tests, demo preparation and isolated password reset | PostgreSQL URL for a provisioned isolated target such as `nirwaste_nw016r_quality`. |
| `NW016R_DEVELOPMENT_DATABASE_URL` | Shell | Set explicitly for guarded demo and reset operations | Development URL used for the live database identity comparison. Match `apps/api/.env` without printing it. |
| `BUN_BIN`, `UV_BIN` | Shell | Optional for the quality gate | Executable paths when `bun` or `uv` is outside `PATH`. |
| `SMOKE_WEB_URL` | Shell | Optional for standalone frontend smoke tests | Frontend base URL. Default `http://127.0.0.1:3000`. |

Compose sets the PostgreSQL user and initial database to `nirwaste`, binds port `55432` on loopback, and persists data in the `postgres_data` volume. The API reads `apps/api/.env` when started from `apps/api`, with shell values taking precedence for database configuration. Merely listing `TEST_DATABASE_URL` in the API template does not export it to the shell.

For Gemini, create or obtain an authorized API key and choose a model available to that key that supports native function calling. Set both values in the backend environment, then restart FastAPI. Keep the API key out of frontend configuration, Git, and diagnostic output. [Gemini API key setup](https://ai.google.dev/gemini-api/docs/api-key)

## Authentication

The operator command in [Getting started](#getting-started) creates the location if needed. Use the same location name to grant a new viewer read access.

From **`apps/api`**:

```sh
uv run --locked python -m api.provision --email viewer@example.test --location "Main location" --role viewer
```

Operators can run permitted writes and decide eligible proposals. Viewers can read authorized location data. Sign-in uses the provisioned email and password. Sessions use server-side revocation, with a 30-minute idle timeout and a 12-hour absolute lifetime.

The reset CLI supports **existing operators in a guarded isolated database only**. Export the isolated `TEST_DATABASE_URL` and the distinct `NW016R_DEVELOPMENT_DATABASE_URL`. Supply a temporary regular file with mode `0600` containing a password of at least 12 characters. Retire the file after use.

From **`apps/api`**, replacing the file path with your actual private path:

```sh
uv run --locked python -m api.provision --reset-existing \
  --email operator@example.test --location "Main location" \
  --password-file /tmp/nirwaste-demo-reset.password
```

## Demo data

1. **`apps/api`** — on a fresh checkout, generate the seed-42 reference bundle if it is absent. The generator writes a manifest and scenario files under the ignored `data/processed/synthetic/seed-42-v1/` directory. Preserve any existing verified bundle.

   ```sh
   uv run --locked python -m api.synthetic --seed 42
   ```

2. **Repository root** — create a fresh isolated demo database on the local Compose instance.

   ```sh
   docker compose exec -T postgres createdb -U nirwaste nirwaste_demo
   ```

3. **`apps/api`** — in a dedicated shell, export `TEST_DATABASE_URL` for `nirwaste_demo` and `NW016R_DEVELOPMENT_DATABASE_URL` for the distinct local development database. Keep the normal development settings in `.env`. Verify the live identity and engine target before applying migrations and provisioning the demo accounts.

   ```sh
   uv run --locked python tests/verify_database.py &&
     DATABASE_URL="$TEST_DATABASE_URL" uv run --locked alembic upgrade head &&
     uv run --locked python -m api.provision --ensure-local-demo \
       --email demo@nirwaste.com --location "NIRWASTE Demo Kitchen" --role operator &&
     uv run --locked python -m api.provision --ensure-local-demo \
       --email viewer@nirwaste.com --location "NIRWASTE Demo Kitchen" --role viewer
   ```

4. From **`apps/api`**, pass the location UUID printed by provisioning and enter the operator password when prompted.

   ```sh
   uv run --locked python -m api.demo_data \
     --location-id '<public-location-uuid>' --email demo@nirwaste.com
   ```

   The CLI verifies the seed-42 bundle and prepares 120 days of synthetic demand, current Jakarta-dated batches, expiry risk inputs, and confirmed inbound. Evaluation observations stay out of forecast inputs. Matching same-day reruns preserve existing accounts and operational data. A different operational date requires a fresh isolated rehearsal rather than reseeding over prior data.

5. In the same **`apps/api`** shell, start the demo API. Use separate ports to keep development and the quality gate independent.

   ```sh
   DATABASE_URL="$TEST_DATABASE_URL" uv run --locked uvicorn api.main:app \
     --host 127.0.0.1 --port 8001
   ```

6. From **`apps/web`**, start the demo frontend. To show the account disclosure, add `NIRWASTE_LOCAL_DEMO=1` and both demo password values to the ignored `.env.local` using the names in [the frontend template](apps/web/.env.example). The disclosure is disabled by default and available only under `next dev`.

   ```sh
   API_INTERNAL_URL=http://127.0.0.1:8001 bun run dev --hostname 127.0.0.1 --port 3001
   ```

   Open [http://127.0.0.1:3001](http://127.0.0.1:3001). These **public local-demo credentials** belong only in the isolated demo.

   | Account | Email | Password | Access |
   | --- | --- | --- | --- |
   | Demo Operator | `demo@nirwaste.com` | `NirwasteDemo2026!` | Manage data and decide proposals |
   | Demo Viewer | `viewer@nirwaste.com` | `NirwasteViewer2026!` | Read the shared location |

Remove the three demo variables and restart Next.js to hide the disclosure. See the [demo guide](docs/operations/DEMO_AND_RELEASE.md#reusable-local-demo) to rehearse and retire the accounts.

## System architecture

```mermaid
flowchart LR
    Operator["Operator or viewer"] --> Web["Next.js App Router"]
    Web --> Proxy["Same-origin API proxy"]
    Proxy --> API["FastAPI · sessions and location authorization"]
    API --> DB[("PostgreSQL")]
    API --> Gemini["Gemini API · native function calling"]
    Gemini --> API
    API --> Forecast["Forecast engine"]
    Forecast --> Risk["FEFO risk engine"]
    Risk --> Planning["Constrained procurement engine"]
    Planning --> Proposal["Pending proposal and evidence"]
    Proposal --> Review["Operator review in Next.js"]
    Review -->|Explicit approval or rejection| Proxy
```

FastAPI owns authorization and persistence. Forecasts, risk reports, plans, proposals, and decisions use saved evidence so users can review the basis of a recommendation. See the [system design](docs/architecture/SYSTEM_DESIGN.md).

## Technology stack

| Category | Technology | Purpose |
| --- | --- | --- |
| Frontend | Next.js 16.5.1, React 19.3.1, TypeScript 6.0.3, Tailwind CSS 4.3.5, Phosphor Icons 2.1.10 | App Router, same-origin proxy, UI, styling and icons |
| Backend | FastAPI 0.167.0, Uvicorn 0.56.0, Pydantic 2.14.4 | HTTP API, serving and request validation |
| Database | PostgreSQL 17.7, SQLAlchemy 2.1.10, Psycopg 3.3.10, Alembic 1.20.1 | Durable state, transactions and migrations |
| Artificial intelligence | Gemini API via `google-genai` 3.9.0 | Native tool calling with a deployment-configured model |
| Forecasting and analytical engines | In-repo Python baselines, FEFO simulation and deterministic procurement logic. DuckDB 2.0.1 for research tooling. | Demand projection, expiry risk, constrained planning and benchmark processing |
| Authentication and security | `pwdlib[argon2]` 0.3.0, Argon2id, revocable HTTP-only cookie sessions | Password hashing, session management, CSRF and Origin checks, and role enforcement |
| Testing and development | pytest 9.2.0, Ruff 0.17.7, Pyright 1.1.414, ESLint 10.16.0, Prettier 3.10.2, Node.js test runner, Bun and uv | Integration tests, smoke tests, static checks and reproducible installs |

## Application routes

| Route | Workspace |
| --- | --- |
| `/` | Operational overview and sign-in entry |
| `/inventory` | Batch inventory, movement ledger, confirmed inbound, items and supplier master data |
| `/demand` | Historical demand and CSV import |
| `/forecast` | Forecast and expiry-risk analysis |
| `/procurement` | Procurement recommendations, evidence and human decisions |
| `/waste` | Recorded disposal and waste summary |
| `/agent` | Operator assistant, procurement constraints and tool evidence |

## API documentation

- Direct local API at [http://127.0.0.1:8000](http://127.0.0.1:8000). Swagger UI at [`/docs`](http://127.0.0.1:8000/docs) and schema at [`/openapi.json`](http://127.0.0.1:8000/openapi.json).
- `GET /health/live` checks the API process. `GET /health/ready` checks database connectivity and returns HTTP 503 when PostgreSQL is unavailable.
- The frontend uses same-origin `/api/session` and `/api/v1/locations/{location_id}/…`. The backend serves sessions at `/session`. Protected requests require a valid session and location membership. Protected writes also require operator permission and the applicable CSRF and Origin checks. See the [API contract](docs/architecture/API_CONTRACT.md).

## Testing and quality assurance

Use a separately provisioned local PostgreSQL test database. From the **repository root**, create it once with `docker compose exec -T postgres createdb -U nirwaste nirwaste_nw016r_quality`. Export `TEST_DATABASE_URL` with the same URL format as the development URL, substituting the test database name and its credentials. Keep the `nirwaste_nw016r_` prefix for the full gate, as the migration safety test requires it. Keep the development reference in `apps/api/.env` or set `NW016R_DEVELOPMENT_DATABASE_URL` explicitly. If `DATABASE_URL` is exported when running the full gate, it must identify **development**, because the script uses it as the comparison target. Never use development, production or the demo database for integration tests.

From the **repository root**, free ports 3000 and 8000, then run the full gate. It checks the database identity before migration or tests, starts both smoke servers, and runs the checks below.

```sh
./scripts/verify.sh
```

For focused backend checks, run from **`apps/api`** after the isolated database is migrated. The test configuration verifies the live target and application engine.

```sh
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pyright src tests
uv run --locked pytest -q
uv build
```

For focused frontend checks, run from **`apps/web`**:

```sh
bun run lint
bun run format:check
bun run typecheck
bun run build
```

Start the isolated API and built frontend (`bun run start --hostname 127.0.0.1 --port 3000` from **`apps/web`**). In another terminal in **`apps/web`**, run `bun run test:smoke`.

## Repository structure

```text
.
├── AGENTS.md
├── apps/
│   ├── api/
│   │   ├── alembic/       # Migration environment and revisions
│   │   ├── src/api/       # API, domain engines and CLI modules
│   │   └── tests/         # Unit and PostgreSQL integration tests
│   └── web/
│       ├── app/           # Next.js routes and API proxy
│       ├── components/    # Shared layout and controls
│       ├── features/     # Operational workspaces
│       ├── public/       # Static assets
│       └── tests/        # Frontend smoke tests
├── compose.yaml
├── docs/                 # Product, design, engineering and research evidence
└── scripts/verify.sh
```

## Research and evaluation

FreshRetailNet-50K benchmarks normalized retail sales. The public forecasting benchmark selected `trailing_7_day_mean` (`baseline-v1`). The approved **provisional operational default** remains `last_observation_naive` (`baseline-v1`). Retail benchmark accuracy does not establish restaurant ingredient-demand accuracy.

Synthetic operational scenarios support controlled policy comparisons. The original NW-021 experiment and NW-021V2 numeric policy acceptance both recorded **FAIL**. Experimental procurement policy promotion was deferred. These results do not establish real-world waste reduction. See [dataset provenance](docs/research/DATASET_VALIDATION.md) and [evaluation evidence](docs/data/EVALUATION.md).

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| PostgreSQL connection refused | In the repository root, run `docker compose ps postgres` and check that the service is healthy. Confirm port `55432` and the intended database in `DATABASE_URL`. |
| Port conflict | Free ports 3000 and 8000 before running the quality gate. For manual runs, update `API_INTERNAL_URL` if the backend port changes, and `SMOKE_WEB_URL` if the frontend port changes. |
| Missing configuration | Check that the root and app environment files are in the right directories. Export `TEST_DATABASE_URL` in the same shell that runs isolated commands. |
| Migration failure | From `apps/api`, verify the target database and run `uv run --locked alembic current`. Investigate the failed revision before retrying. Avoid stamping or resetting the database to bypass an error. |
| Gemini unavailable | Check that both backend settings are present and that the model is accessible, supports native function calling, and has available quota. Review sanitized diagnostics without logging the key. |
| Can't sign in or session expired | Use the account provisioned in the database the API currently serves. Use one consistent browser origin and sign in again after session expiry. |
| Frontend proxy connection error | Open the API liveness and readiness URLs directly. Confirm `API_INTERNAL_URL` points to that API and restart Next.js after changing it. |
| Isolation guard fails | Confirm that both database URLs resolve to their intended live databases, the isolated database exists, and the comparison URL points to development. Fix the target before retrying. |

## Development status

| Review dimension | Status |
| --- | --- |
| Functional synthetic demonstration | Verified |
| Browser and accessibility review | Partial |
| Screenshot documentation | Incomplete at the research prototype review gate |
| Public forecasting benchmark | Complete for FreshRetailNet-50K retail sales |
| Procurement policy efficacy | Fail |
| Production readiness | Not ready. NW-022 acceptance and NW-023 release remain open. |

## Further documentation

- [Product requirements](docs/product/PRD.md) and [backlog](docs/planning/BACKLOG.md)
- [Architecture](docs/architecture/SYSTEM_DESIGN.md) and [API contract](docs/architecture/API_CONTRACT.md)
- [Data specification](docs/data/DATA_SPECIFICATION.md) and [AI specification](docs/data/AI_SPECIFICATION.md)
- [Testing strategy](docs/engineering/TESTING_STRATEGY.md) and [demo and release review](docs/operations/DEMO_AND_RELEASE.md)

## License

A software license has not yet been specified for this repository.
