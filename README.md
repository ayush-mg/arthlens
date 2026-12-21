# ArthLens (अर्थLens)

Full-stack financial operations, double-entry ledger (Khata), and decision intelligence platform for small businesses.

[![CI](https://github.com/ayush-mg/arthlens/actions/workflows/ci.yml/badge.svg)](https://github.com/ayush-mg/arthlens/actions/workflows/ci.yml)
[![Live Demo](https://img.shields.io/badge/Live_Demo-Vercel-000000)](https://arthlens-two.vercel.app)
[![Stack](https://img.shields.io/badge/Stack-Next.js_14_%7C_FastAPI_%7C_PostgreSQL-009688)](#tech-stack)

- **Web App:** [https://arthlens-two.vercel.app](https://arthlens-two.vercel.app)
- **Backend API & Readiness:** [https://arthlens-n6ah.onrender.com/health](https://arthlens-n6ah.onrender.com/health) · [`/health/ready`](https://arthlens-n6ah.onrender.com/health/ready)
- **Note on Cold Starts:** The backend runs on Render's free tier; the first request after inactivity can take 30–50 seconds while the container wakes.
- **Local Read-Only Demo Account** *(created by `make demo` / `scripts/seed_demo_accounts.py` + `scripts/seed_demo_workspace.py`)*:
  - Email: `demo.steward@arthlens.local` · Password: `Steward123!` (assigned `VIEWER` role in `ArthLens Demo Enterprise`)

---

## Problem and Solution

Small businesses frequently track billing, inventory, customer credit ledgers (Khata), and cashflow in disconnected tools. That split produces partial writes (an invoice saved without deducting stock or updating receivables), concurrent overselling, and dashboards that conceal cost-basis gaps. ArthLens binds commercial invoicing, inventory movements, and balanced double-entry journal postings (`Σ Debits = Σ Credits`) inside a single ACID PostgreSQL transaction with row-level locking, while isolating AI copilot investigations behind read-only tools and explicit human confirmation gates.

---

## Screenshots and Demo Assets

Placeholder paths for verified captures (see [docs/DEMO.md](docs/DEMO.md) and [docs/assets/README.md](docs/assets/README.md)):

- Workspace Overview & Cash Position: `docs/assets/overview-dashboard.png`
- Order-to-Ledger & Khata Synchronization: `docs/assets/order-to-ledger-khata.png`
- Monte Carlo Scenario Replay: `docs/assets/monte-carlo-scenarios.png`
- Staged AI Action Confirmation: `docs/assets/staged-ai-approval.png`

---

## Engineering Highlights

- **Atomic Order-to-Ledger Transactions:** Credit sales, purchase returns, inventory deductions, COGS calculations, and double-entry journal entries commit or roll back together in one SQLAlchemy/PostgreSQL session — enforced in [`BusinessService`](backend/arthlens/services/business_service.py) and verified by [`test_business_transaction_integrity.py`](backend/tests/integration/test_business_transaction_integrity.py).
- **Concurrency-Safe Inventory & Return Locks:** Stock deductions and return refunds acquire pessimistic row locks via `SELECT ... FOR UPDATE` (`with_for_update()`) to prevent negative stock and duplicate refunds — enforced in [`BusinessService`](backend/arthlens/services/business_service.py) and [`PostgresInventoryRepository`](backend/arthlens/infra/business_repositories.py), verified by [`test_concurrency_and_locking.py`](backend/tests/integration/test_concurrency_and_locking.py).
- **Decimal `Money` Value Object & Ledger Invariants:** Monetary arithmetic uses an immutable frozen dataclass `Money(amount: Decimal, currency: str)` quantized to 2 decimal places (`ROUND_HALF_UP`), and `JournalEntry` rejects unbalanced debit/credit sets — enforced in [`domain/business.py`](backend/arthlens/domain/business.py) and verified by Hypothesis property tests in [`test_money_property_invariants.py`](backend/tests/unit/test_money_property_invariants.py).
- **Deny-by-Default Authorization & Fail-Closed CSRF:** `DenyByDefaultMiddleware` rejects unregistered or un-policied routes with `403`, verifies JWT claims once per request (cached on `request.state` from `RateLimitingMiddleware`), and enforces 6-role RBAC plus `/businesses/{id}` tenant membership; `CSRFProtectionMiddleware` fails closed when a cookie-authenticated mutation lacks `arthlens_csrf` or `X-CSRF-Token` — enforced in [`api/app.py`](backend/arthlens/api/app.py) and [`security/rbac.py`](backend/arthlens/security/rbac.py), verified by [`test_rbac_matrix.py`](backend/tests/contract/test_rbac_matrix.py) and [`test_phase2_security_and_tools.py`](backend/tests/unit/test_phase2_security_and_tools.py).
- **Human-Governed AI Copilot & Deterministic Tools:** `BusinessToolRegistry` restricts investigation tools to read-only queries, redacts secrets via `CredentialFirewall`, rejects missing/non-numeric inputs (`MISSING_INPUTS`) rather than substituting silent defaults, and stages workspace mutations as `ProposedAction` records requiring explicit confirmation — enforced in [`business_tools.py`](backend/arthlens/agent/business_tools.py) and [`agent_action_service.py`](backend/arthlens/services/agent_action_service.py), verified by [`test_agent_and_reports_api.py`](backend/tests/integration/test_agent_and_reports_api.py) and [`test_phase2_security_and_tools.py`](backend/tests/unit/test_phase2_security_and_tools.py).
- **16 Quantitative Decision Models & Seeded Monte Carlo:** `DECISION_MODEL_REGISTRY` provides 16 deterministic decision evaluators with input contradiction checks, paired with a seeded PCG64 Monte Carlo scenario engine — implemented in [`decision/engine.py`](backend/arthlens/decision/engine.py) and [`finance/scenarios.py`](backend/arthlens/finance/scenarios.py), verified by [`test_decision_models.py`](backend/tests/unit/test_decision_models.py) and [`test_scenario_engine.py`](backend/tests/unit/test_scenario_engine.py).

---

## Architecture

```mermaid
flowchart LR
    UI["Next.js 14 · TypeScript"] -->|HTTPS / JSON| RL["RateLimitingMiddleware\nPostgresRateLimiter"]
    RL --> CSRF["CSRFProtectionMiddleware\nFail-Closed Double-Submit"]
    CSRF --> DBD["DenyByDefaultMiddleware\nRBAC + Tenant Scoping"]
    DBD --> API["FastAPI Routers"]
    API --> SVC["Application Services\nACID Unit of Work"]
    SVC --> DOM["Domain & Finance\nMoney · Decisions · Scenarios"]
    SVC --> REPO["SQLAlchemy 2 Repositories"]
    REPO --> DB[("PostgreSQL / PostGIS")]
    SVC --> AGENT["BusinessAgent\nRead-Only Tools + Staged Actions"]
    AGENT --> LLM["Gemini / OpenAI / Deterministic"]
```

### Order-to-Ledger Transaction Flow

```mermaid
sequenceDiagram
    actor Operator
    participant API as FastAPI /sales
    participant Svc as BusinessService
    participant DB as PostgreSQL (ACID)

    Operator->>API: POST /businesses/{id}/sales
    API->>Svc: create_sales_invoice(...)
    Svc->>DB: BEGIN + SELECT ... FOR UPDATE
    alt Insufficient stock or credit limit exceeded
        Svc->>DB: ROLLBACK
        Svc-->>API: 400 / 409 Error
    else Validated
        Svc->>DB: INSERT invoice + items + inventory_movements + journal_entries (ΣD == ΣC)
        Svc->>DB: COMMIT
        Svc-->>API: 201 Created
    end
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the AI confirmation sequence diagram and numeric precision boundary.

---

## Design Decisions and Trade-Offs

- [ADR-0001: Decimal Money Value Object](docs/adr/0001-decimal-money.md) — Persisted ledger math uses `Decimal`; NumPy PCG64 Monte Carlo and IRR/NPV curves convert to `float` at the analytical boundary.
- [ADR-0002: Row-Level Locking (`SELECT ... FOR UPDATE`)](docs/adr/0002-row-level-locking.md) — Serializes concurrent writes on the same SKU/party row to guarantee stock accuracy.
- [ADR-0003: Deny-by-Default Authorization Middleware](docs/adr/0003-deny-by-default-middleware.md) — Structural fail-closed route registry with cached JWT decode across middlewares.
- [ADR-0004: Staged Human-in-the-Loop Agent Actions](docs/adr/0004-staged-agent-actions.md) — Prevents autonomous LLM ledger writes via `PENDING_CONFIRMATION` staging.
- [Threat Model](docs/threat-model.md) — Assets, trust boundaries, mitigations, and known gaps.

### Known Limitations

- **Token Revocation Scope:** The default `InMemoryTokenRevocationStore` is process-local; across multiple Uvicorn workers (`WEB_CONCURRENCY > 1`), explicit logout revocation does not propagate between workers unless backed by a shared store.
- **Analytical Float Conversion:** `finance/scenarios.py` and `decision/models.py` convert `Decimal` inputs to `float` for NumPy sampling and exponentiation; financial ledger writes remain `Decimal`.
- **Cold-Start Latency:** Free-tier Render hosting sleeps after inactivity, causing 30–50s latency on the first request.

### Roadmap

- Persist JWT revocation entries in PostgreSQL/Redis for multi-worker logout invalidation.
- Add automated screenshot capture to CI for `docs/assets/`.
- Expand unit-test database fixtures so pure unit tests and DB-backed tests are cleanly separated in `pytest` markers.

---

## Tech Stack, API Overview, and RBAC Matrix

### Tech Stack

| Layer | Technologies |
|---|---|
| Frontend | Next.js 14 (App Router), React 18, TypeScript, Tailwind CSS, ECharts, Framer Motion |
| Backend | Python 3.14, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic |
| Database | PostgreSQL 16 + PostGIS 3.4 (`psycopg`) |
| AI & Reports | Google GenAI (`google-genai`), OpenAI-compatible & deterministic providers, ReportLab, FPDF2, OpenPyXL |
| Security | Argon2id (`argon2-cffi`), PyJWT, `PostgresRateLimiter`, `DenyByDefaultMiddleware`, `CSRFProtectionMiddleware` |
| Testing & CI | Pytest, Hypothesis, Vitest, Playwright, Ruff, Mypy, GitHub Actions |

### API Overview

| Method | Path | Minimum Role / Access |
|---|---|---|
| `GET` | `/health`, `/health/live`, `/health/ready` | Public |
| `POST` | `/auth/register`, `/auth/login`, `/auth/refresh`, `/auth/password-reset/request` | Public |
| `GET` | `/businesses/{id}/overview`, `/businesses/{id}/khata`, `/businesses/{id}/reports/pnl` | `VIEWER` |
| `POST` | `/businesses/{id}/sales`, `/businesses/{id}/purchases` | `OWNER`, `MANAGER`, `ACCOUNTANT` |
| `POST` | `/businesses/{id}/sales/{sale_id}/return`, `/businesses/{id}/purchases/{purchase_id}/return` | `OWNER`, `MANAGER` |
| `POST` | `/businesses/{id}/decisions/evaluate`, `/businesses/{id}/scenarios/run` | `OWNER`, `ADMIN`, `MANAGER`, `ANALYST` |
| `POST` | `/businesses/{id}/agent/investigate`, `/businesses/{id}/agent/actions/{action_id}/confirm` | Workspace Member (role-checked per action) |
| `GET` | `/admin/users`, `/admin/audit-logs` | System `ADMIN` |

### RBAC Matrix (6 Workspace Roles)

| Capability | `OWNER` | `ADMIN` | `MANAGER` | `ACCOUNTANT` | `ANALYST` | `VIEWER` |
|---|---|---|---|---|---|---|
| Read dashboards, Khata, reports | Yes | Yes | Yes | Yes | Yes | Yes |
| Manage members & workspace settings | Yes | Yes | No | No | No | No |
| Record sales, purchases, payments | Yes | No | Yes | Yes | No | No |
| Process sales/purchase returns | Yes | No | Yes | No | No | No |
| Run decision models & scenarios | Yes | Yes | Yes | No | Yes | No |
| Invoke read-only AI copilot | Yes | Yes | Yes | Yes | Yes | Yes |

*(Exact route policies are enforced in [`EndpointPolicyRegistry`](backend/arthlens/security/rbac.py) and verified in [`test_rbac_matrix.py`](backend/tests/contract/test_rbac_matrix.py).)*

---

## Quick Start

### Docker (Production-Style Stack)

```bash
cp deployment/env.example deployment/.env
docker compose -f deployment/compose.yaml up -d --build
```

### Local Development (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e "./backend[dev]"
npm ci --prefix frontend
.\run-local.ps1 -Wait
```

Or using `Makefile` (Linux/macOS with PostgreSQL running):

```bash
make demo   # runs alembic upgrade head, seeds demo accounts + workspace, starts backend & frontend
```

### Key Environment Variables

| Variable | Purpose | Default / Example |
|---|---|---|
| `DATABASE_URL` | PostgreSQL connection URI | `postgresql+psycopg://arthlens_dev:arthlens_dev_password@127.0.0.1:5433/arthlens` |
| `ENVIRONMENT` | Runtime mode (`development`, `test`, `production`) | `development` |
| `JWT_SECRET_KEY` | Signing key (>= 32 chars in production) | Required in production |
| `LLM_PROVIDER` | `gemini`, `openai`, or `deterministic` | `deterministic` (offline) |
| `GEMINI_API_KEY` | Google GenAI key (when `LLM_PROVIDER=gemini`) | Empty |
| `ALLOWED_ORIGINS` | Comma-separated CORS origins | `http://localhost:3000,http://127.0.0.1:3000` |

### Running Tests (Offline / Deterministic Mode)

```powershell
# Backend pure unit tests (no DB required with --noconftest)
$env:LLM_PROVIDER = "deterministic"
.\.venv\Scripts\python.exe -m pytest backend/tests/unit --noconftest -v

# Full backend suite (requires PostgreSQL test database arthlens_test)
.\.venv\Scripts\python.exe -m pytest backend/tests --cov=backend/arthlens --cov-report=term-missing -v

# Frontend unit tests, typecheck, and production build
cd frontend
npm test -- --run
npx tsc --noEmit
npm run build
```

---

## Testing and Quality

Verified local test and static analysis results (measured on `2026-12-21` with `LLM_PROVIDER=deterministic` and PostgreSQL 18 + PostGIS):

- **Backend (`pytest` + `pytest-cov`):** **321 passed** (0 failed, 0 skipped) across unit, contract, integration, agent evaluation, and E2E lifecycle suites, with **73% line coverage** (`12,028` statements, `3,297` missed) across `backend/arthlens`.
- **Database Migrations:** All **26 Alembic migrations** (`001_initial_schema` through `026_auth_otp_and_google_oauth`) verified from an empty PostGIS database alongside `seed_demo_accounts.py` and `seed_demo_workspace.py`.
- **Static Checks (`ruff` & `mypy`):** `ruff check` and `ruff format --check` pass with **0 errors** across `134` Python files in `backend/` and `scripts/`; `mypy` passes with **0 errors** on `28` core source files (`domain`, `security`, `decision`, `finance`, `api/app.py`, `api/auth.py`, `services/agent_action_service.py`, `infra/__init__.py`), while full `mypy backend/arthlens` reports `269` errors in `10` legacy SQLAlchemy 1.4 `Column[T]` ORM and `BusinessService` `Decimal`-vs-`float` files.
- **Frontend (`Vitest`, `tsc`, `Next.js`, `Playwright`):** **4 Vitest suites (22 tests passing)**, `tsc --noEmit` (**0 errors**), `next build` (**0 errors**, 2 pre-existing `react-hooks/exhaustive-deps` warnings), and **8 Playwright E2E specs passing** (`auth-journey`, `business-operations`, `intelligence-and-governance`, `workspace-orbit-routes`).
- **CI Pipeline ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)):** Runs PostgreSQL 16 + PostGIS 3.4, Alembic migration head check, production preflight check, `ruff` + `mypy`, contract/unit/integration `pytest` with `--cov=backend/arthlens`, Vitest, `tsc --noEmit`, and `next build`.

---

## Project Structure

```text
arthlens/
├── backend/
│   ├── arthlens/
│   │   ├── agent/          # Read-only AI copilot & 24-tool registry
│   │   ├── api/            # FastAPI routers & security middlewares
│   │   ├── decision/       # 16 quantitative decision models & engine
│   │   ├── domain/         # Pure entities, Money value object, ABCs
│   │   ├── finance/        # Financial intelligence & Monte Carlo scenarios
│   │   ├── infra/          # Config, DB engine, SQLAlchemy models & repos
│   │   ├── llm/            # Gemini, OpenAI, deterministic client & firewall
│   │   ├── reporting/      # PDF / CSV / Excel report generators
│   │   ├── security/       # Argon2id, JWT, RBAC, PostgresRateLimiter, audit
│   │   └── services/       # BusinessService & AgentActionService
│   ├── migrations/         # Alembic schema migrations
│   └── tests/              # unit, contract, integration, agent_eval, e2e
├── deployment/             # compose.yaml, Dockerfile, preflight & smoke checks
├── docs/                   # ARCHITECTURE.md, adr/, threat-model.md, DEMO.md, assets/
├── frontend/               # Next.js 14 App Router, components, Vitest, Playwright
├── scripts/                # seed_demo_accounts.py, seed_demo_workspace.py, preflight
├── Makefile
└── README.md
```

---

## License and Author

MIT License · Built by [Ayush Mishra](https://github.com/ayush-mg).
