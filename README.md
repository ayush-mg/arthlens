# ArthLens (अर्थLens)

**Full-Stack Financial Operating System & Decision Intelligence Platform for Small Businesses**

ArthLens unifies commercial billing, inventory control, double-entry party ledgers (Khata), financial analytics, Monte Carlo scenario simulation, and a human-governed AI copilot in a single multi-tenant workspace. Designed around strict transactional atomicity, deterministic financial math, and role-scoped access control.

[![Live Demo](https://img.shields.io/badge/Live_Demo-Vercel-black?style=for-the-badge)](https://arthlens-two.vercel.app)
[![Backend API](https://img.shields.io/badge/Backend_API-Render-46E3B7?style=for-the-badge)](https://arthlens-n6ah.onrender.com/health)
[![Frontend](https://img.shields.io/badge/Frontend-Next.js_14_%2B_TypeScript-000000?style=for-the-badge)](#architecture)
[![Backend](https://img.shields.io/badge/Backend-FastAPI_%2B_PostgreSQL-009688?style=for-the-badge)](#architecture)

---

## Live Deployment

- **Web Application:** [https://arthlens-two.vercel.app](https://arthlens-two.vercel.app)
- **Backend API:** [https://arthlens-n6ah.onrender.com](https://arthlens-n6ah.onrender.com) *(Render free tier may take ~30–50s on cold start)*

---

## Why I Built This

Small and mid-sized businesses often run billing, stock tracking, customer credit ledgers (Khata), and cash-flow spreadsheets in disconnected tools. That fragmentation causes:
1. **Partial-state corruption** — an invoice is recorded without updating inventory or customer receivables.
2. **Concurrent overselling** — two operators sell the same remaining stock simultaneously.
3. **Opaque unit economics** — dashboards show revenue while hiding cost-basis gaps, overdue credit risk, or cash runway.
4. **Unsafe AI automation** — unconstrained LLM agents mutating financial records without verification.

ArthLens solves this by enforcing **single-transaction commercial posting**, **exact decimal/integer-safe arithmetic**, **row-level concurrency locking**, and **staged human-in-the-loop AI approvals**.

---

## Key Engineering Highlights

- **Atomic Order-to-Ledger Pipeline:** Issuing a credit sale, validating customer credit limits, deducting inventory, computing COGS, and posting balanced double-entry journal vouchers (`Σ Debits = Σ Credits`) execute inside one ACID PostgreSQL transaction with automatic rollback on any line-item failure ([`BusinessService`](backend/arthlens/services/business_service.py)).
- **Concurrency-Safe Inventory & Returns:** Row-level `SELECT ... FOR UPDATE` locking prevents race conditions on concurrent stock deductions and protects purchase/sales returns against duplicate refunds ([`test_concurrency_and_locking.py`](backend/tests/integration/test_concurrency_and_locking.py)).
- **Deterministic Money & Financial Engine:** Immutable `Money` value objects (`Decimal` quantized to 2 decimal places with `ROUND_HALF_UP` and currency mismatch guards) verified with Hypothesis property-based tests ([`domain/business.py`](backend/arthlens/domain/business.py), [`test_money_property_invariants.py`](backend/tests/unit/test_money_property_invariants.py)).
- **Decision Intelligence & Monte Carlo Simulator:** 9 structured financial decision models (equipment purchase, financing comparison, business expansion, inventory procurement, credit risk, cost reduction, cash-flow pressure, viability, location selection) plus seeded, replayable Monte Carlo simulations ([`decision/engine.py`](backend/arthlens/decision/engine.py), [`finance/scenarios.py`](backend/arthlens/finance/scenarios.py)).
- **Human-Governed AI Copilot:** Read-only tool-calling investigation pipeline with `CredentialFirewall` secret redaction and deterministic offline fallback (`LLM_PROVIDER=deterministic`). Proposed workspace mutations (e.g., creating goals) are staged as `ProposedAction` records requiring explicit human confirmation ([`business_agent.py`](backend/arthlens/agent/business_agent.py), [`agent_action_service.py`](backend/arthlens/services/agent_action_service.py)).
- **Multi-Tenant Security & Auditability:** Argon2id password hashing, JWT access/refresh tokens with token revocation, 6-tier workspace RBAC (`owner`, `admin`, `manager`, `accountant`, `analyst`, `viewer`), per-IP/user rate limiting, and an append-only audit log ([`security/`](backend/arthlens/security)).

---

## Architecture

```mermaid
flowchart LR
    UI["Next.js 14 · TypeScript\nTailwind · ECharts · Framer Motion"] -->|HTTPS / JSON| API["FastAPI Gateway\nJWT · RBAC · Rate Limiter"]
    API --> SVC["Application Services\nACID Unit of Work"]
    SVC --> DOM["Domain & Finance Engines\nMoney · Khata · Decisions · Scenarios"]
    SVC --> REPO["SQLAlchemy 2 Repositories\nRow-Level Locking"]
    REPO --> DB[("PostgreSQL / PostGIS\nAlembic Migrations")]
    SVC --> AGENT["AI Agent & Tool Registry\nRead-Only DAG + Staged Actions"]
    AGENT --> LLM["Gemini / OpenAI / Deterministic Provider"]
```

### Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend** | Next.js 14 (App Router), React 18, TypeScript, Tailwind CSS, Apache ECharts, Framer Motion |
| **Backend** | Python 3.14, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic |
| **Database** | PostgreSQL / PostGIS (`psycopg`) |
| **AI & Reporting** | Google GenAI (`google-genai`), OpenAI-compatible & deterministic providers, ReportLab / FPDF2 / OpenPyXL |
| **Security** | Argon2id (`argon2-cffi`), PyJWT, Role-Based Access Control (RBAC), Token Revocation, Audit Trail |
| **Testing & CI** | Pytest, Hypothesis (property-based), Vitest, Playwright (E2E), Ruff, GitHub Actions |

---

## Core Modules

| Module | Capabilities | Code |
|---|---|---|
| **Workspace Operations** | Suppliers, purchases, purchase returns, inventory balances & cost-basis tracking, sales & GST invoicing, customers, party Khata | [`api/business.py`](backend/arthlens/api/business.py) |
| **Financial & Scenario Engine** | P&L, cashflow bridge, liquidity & profitability ratios, seeded Monte Carlo simulations, working-capital goals | [`finance/`](backend/arthlens/finance) |
| **Decision Engine** | 9 quantitative business decision evaluators with constraint validation, sensitivity & alternative rankings | [`decision/`](backend/arthlens/decision) |
| **AI Copilot & Governance** | Multi-turn investigation sessions, read-only tool registry, staged action proposal/confirmation workflow | [`agent/`](backend/arthlens/agent) |
| **Reporting & Exports** | Financial statement generation and PDF/CSV/Excel exports with provenance metadata | [`reporting/`](backend/arthlens/reporting) |
| **Auth & Multi-Tenancy** | Email/OTP/password reset, Google OAuth, JWT rotation, workspace membership & archived read-only mode | [`api/auth.py`](backend/arthlens/api/auth.py) |

---

## Testing & Verification

The repository includes unit, property-based, contract, integration, concurrency, and end-to-end browser tests:

- **Backend Unit & Property Tests:** `Money` algebraic invariants, JWT/Argon2id security, scenario determinism, LLM provider & firewall checks, and workspace governance ([`backend/tests/unit`](backend/tests/unit)).
- **Backend Integration & Contract Tests:** Multi-line sale rollback integrity, concurrent stock deduction locking, RBAC permission matrix, IDOR tenant isolation, and agent session persistence ([`backend/tests/integration`](backend/tests/integration), [`backend/tests/contract`](backend/tests/contract)).
- **Frontend & E2E Tests:** Vitest component/API/money tests ([`frontend/test`](frontend/test)) and Playwright browser journeys ([`frontend/e2e`](frontend/e2e)).

---

## Run Locally

### Prerequisites
- **Python 3.14+** and **Node.js 20+**
- **PostgreSQL** (via Docker or local installation)

### Setup & Launch (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e "./backend[dev]"
npm ci --prefix frontend
.\run-local.ps1 -Wait
```

Open **`http://localhost:3000`** in your browser. Stop local services with `.\stop-local.ps1`.

On Linux/macOS with Docker Compose:
```bash
bash start.sh   # start stack
bash stop.sh    # stop stack
```

### Running Tests

```powershell
# Backend tests (configure test DB in .env / conftest.py)
$env:LLM_PROVIDER = "deterministic"
.\.venv\Scripts\python.exe -m pytest backend/tests -v

# Frontend unit tests, typecheck & production build
cd frontend
npm test -- --run
npx tsc --noEmit
npm run build
```

---

## Project Structure

```
arthlens/
├── backend/
│   ├── arthlens/
│   │   ├── api/            # FastAPI routers (auth, business, admin, health)
│   │   ├── domain/         # Pure domain entities, Money value object, repository interfaces
│   │   ├── services/       # Transactional application services & staged agent actions
│   │   ├── infra/          # SQLAlchemy models, Postgres repositories, config & DB engine
│   │   ├── finance/        # Financial intelligence & Monte Carlo scenario engine
│   │   ├── decision/       # 9 quantitative decision models & constraint evaluator
│   │   ├── agent/          # Read-only AI copilot & tool registry
│   │   ├── reporting/      # PDF/CSV/Excel report generators
│   │   └── security/       # Argon2id, JWT, RBAC, audit logging, rate limiting
│   ├── migrations/         # Alembic database migrations
│   └── tests/              # Unit, contract, integration, agent_eval & e2e suites
├── frontend/
│   ├── app/                # Next.js 14 App Router pages & 18-chapter workspace UI
│   ├── components/         # Reusable UI, charts & motion components
│   ├── test/               # Vitest unit tests
│   └── e2e/                # Playwright end-to-end tests
├── deployment/             # Production preflight & smoke checks
└── .github/workflows/      # CI pipeline
```
