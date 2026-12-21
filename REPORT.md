# ArthLens Engineering Review & Hardening Report

## 1. Summary of Changes by Phase

### Phase 1 — Consistency and Repo Hygiene (`43a74fa`)
- **Decision Model Count Sync:** `DECISION_MODEL_REGISTRY` and `_REQUIRED_DECISION_INPUTS` in `backend/arthlens/decision/engine.py` both contain **16** models. Updated `evaluate_decision_model` in `backend/arthlens/agent/business_tools.py` to derive the count dynamically via `len(DECISION_MODEL_REGISTRY)` instead of the hardcoded `"8"`.
- **Makefile Cleanup:** Removed non-existent `backend/test` from `test-backend` and stale `worker` reference from `make up` help text in `Makefile`.
- **Alembic Config:** Removed hardcoded port `5432` from `backend/alembic.ini` (`sqlalchemy.url = `) and documented that `migrations/env.py` resolves `DATABASE_URL` dynamically from environment variables.
- **`.env.example` Cleanup:** Removed placeholder model names (`gpt-6-luna`, `gpt-5.6-terra`), keeping documented defaults (`gpt-4o-mini`, `gemini-3.1-flash-lite`) matching `backend/arthlens/llm/provider.py`.
- **Duplicate Import Removal:** Removed the duplicate `from backend.arthlens.security.tokens import decode_access_token` in `backend/arthlens/api/app.py`.

### Phase 2 — Correctness and Security Hardening (`17f5a28`)
- **Fail-Closed CSRF Middleware (`backend/arthlens/api/app.py`):** Confirmed that `CSRFProtectionMiddleware` previously skipped token validation when `arthlens_csrf` cookie was absent on cookie-authenticated `POST/PUT/PATCH/DELETE` requests. Changed condition to fail closed (`403`) whenever `arthlens_csrf` or `X-CSRF-Token` is missing or mismatched. Added unit tests in `backend/tests/unit/test_phase2_security_and_tools.py`.
- **Production Dev-Token / OTP Guard (`backend/arthlens/api/auth.py`):** Confirmed that `.local` / `.test` / `.example` email addresses could trigger `dev_otp_preview` and `dev_recovery_token` responses regardless of environment. Guarded both paths with `not is_production_environment()`.
- **Removed In-Memory Reset Token Fallback (`backend/arthlens/api/auth.py`):** Removed `_RESET_TOKENS` and `_RESET_LOCK`; password reset tokens are now persisted and consumed exclusively via `PostgresUserRepository`.
- **Single JWT Decode per Request (`backend/arthlens/api/app.py`):** Cached decoded JWT claims (or decode exception) on `request.state` in `RateLimitingMiddleware` and reused them in `DenyByDefaultMiddleware._check_auth_and_ownership`.
- **Strict Explicit Inputs & `Decimal` Math in `evaluate_investment_and_loan` (`backend/arthlens/agent/business_tools.py`, `backend/arthlens/agent/business_agent.py`):** Removed silent defaults (`principal=2000`, `rate=10`, `expected_return=4000`, etc.) and `float` arithmetic; now requires explicit positive inputs, returns `MISSING_INPUTS` when incomplete, and computes with `Decimal` quantized to `0.01`.
- **Hardened `identify_data_gaps` (`backend/arthlens/agent/business_tools.py`):** Added safe `Decimal` parsing (`_is_missing_or_non_positive`) so non-numeric inputs (`str`, `bool`, `NaN`, `Inf`) return as missing gaps instead of raising `TypeError`.

### Phase 3 — Credibility Features & Docs (`5ef16d0`, `65449b5`)
- Added `docs/ARCHITECTURE.md` (request pipeline, order-to-ledger sequence, AI confirmation sequence, numeric precision boundary), `docs/adr/0001`–`0004`, `docs/threat-model.md`, `docs/DEMO.md`, and `docs/assets/README.md`.
- Added `scripts/seed_demo_workspace.py` (refuses production unless `--force-demo-seed`) and `make demo` in `Makefile`.
- Added `pytest-cov>=5.0.0` to `backend/pyproject.toml` and added `ruff` + `mypy` + `--cov=backend/arthlens` gates to `.github/workflows/ci.yml`.
- Added `TYPE_CHECKING` aliases in `backend/arthlens/domain/interfaces.py` so `ruff check backend --select E9,F63,F7,F82,B023` passes with 0 errors.

### Phase 4 — README Overhaul
- Rewrote `README.md` with resume-ready structure, verified links, measured test file/function counts, RBAC matrix, API overview, architecture/sequence diagrams, ADRs, and honest limitations.

---

## 2. Verified & Rejected Suspicions

- **Rejected — In-memory-only rate limiter:** `backend/arthlens/security/rate_limit.py` already defaults to `PostgresRateLimiter` using atomic `INSERT ... ON CONFLICT DO UPDATE` on `rate_limits` across workers (`InMemoryRateLimiter` is for tests).
- **Rejected — Missing `README.md` source links:** `services/business_service.py`, `agent/business_agent.py`, `api/business.py`, and `decision/models.py` all exist in `backend/arthlens/`.
- **Rejected — Unprotected demo seed in production:** `scripts/seed_demo_accounts.py` already raises `SystemExit` when `ENVIRONMENT=production` or `APP_ENV=production` unless `--force-demo-seed` is passed.
- **Confirmed — Float usage in analytical modules:** `finance/scenarios.py` (NumPy PCG64) and `decision/models.py` (NPV/IRR) convert `Decimal` to `float` for simulation/JSON output, while `Money` and ledger postings in `domain/business.py` and `services/business_service.py` remain `Decimal`.

---

## 3. Left Alone & Remaining Risks

- **Legacy SQLAlchemy 1.4 `Column[T]` & `BusinessService` `mypy` Findings:** `mypy` passes with `0` errors on `28` core source files (`domain`, `security`, `decision`, `finance`, `api/app.py`, `api/auth.py`, `services/agent_action_service.py`, `infra/__init__.py`). Running `mypy backend/arthlens` across all `51` source files reports `269` errors in `10` files, primarily due to legacy SQLAlchemy `Column(...)` declarative models (without `Mapped[...]`) and `BusinessService` methods typed with `float` receiving `Decimal` from `api/business.py`. Third-party stub overrides in `backend/pyproject.toml` are restricted to `reportlab.*` and `argon2.*` (`ignore_missing_imports = true`), which lack `py.typed` markers/stubs in the environment.
- **In-Process Token Revocation Store:** `backend/arthlens/security/revocation.py` defaults to an in-memory store (`InMemoryTokenRevocationStore`) in unit/local tests unless PostgreSQL-backed revocation (`PostgresTokenRevocationStore`) is wired; multi-worker deployments (`WEB_CONCURRENCY > 1`) require the shared store for cross-worker logout invalidation.
- **Pre-existing Frontend ESLint Hook Warnings:** Two `react-hooks/exhaustive-deps` warnings in `frontend/app/workspaces/[id]/inventory/page.tsx` and `frontend/app/workspaces/[id]/layout.tsx` were left untouched to avoid altering React effect re-fetch behavior.

---

## 4. Stabilization Fixes Applied (2026-12-21)

- **DB-Backed Auth & OTP Hardening (`5089f8c`):** Updated `backend/arthlens/api/auth.py` and `backend/arthlens/security/email_service.py` so `dev_otp_preview` requires `not is_production_environment()` and `development-console` delivery; replaced hardcoded `2026-11-xx` dates in `test_flagship_demonstration_journey.py` with relative dates; updated 5 pre-existing integration/contract tests to include `arthlens_csrf` + `X-CSRF-Token` when injecting session cookies manually.
- **Regression Suite (`f4832cd`):** Added `backend/tests/integration/test_phase2_regressions.py` and `test_evaluate_investment_and_loan_rejects_each_omitted_required_arg` in `backend/tests/unit/test_phase2_security_and_tools.py` covering logout/refresh token revocation with `request.state` JWT caching, fail-closed cookie CSRF (`403` vs Bearer `201`), single-use 15-minute cross-instance password reset, production `.local/.test/.example` dev-token blocking, and `MISSING_INPUTS` enforcement.
- **Lint & Core Typing (`c2c1595`):** Fixed `F601` duplicate dict key in `business_service.py`, `F811` duplicate imports, `I001`/`F841`/`E741`/`E402` across `backend/` and `scripts/`, `ruff format` across all 134 Python files, and core `mypy` annotations in `revocation.py`, `rbac.py`, `audit.py`, `app.py`, `auth.py`, `config.py`, `scenarios.py`, `intelligence.py`, `decision/engine.py`, `llm/provider.py`, and `agent_action_service.py`.
- **Cold-Start Seeding & Dev Rate Limits (`fe38b5a`, `c97ac62`, `6e0f7c0`):** Fixed `BusinessService.add_member(..., user_id=...)` parameter name and `ExpenseCategory.OPERATING` in `scripts/seed_demo_workspace.py`, and raised `.env.example` local development rate limits from `60`/`120` to `1000`/`2000` per minute to prevent `429` throttling during local multi-page demo navigation.

---

## 5. Verification Evidence (2026-12-21)

| Check | Command | Result |
|---|---|---|
| Alembic Migrations (Fresh DB) | `alembic -c backend/alembic.ini upgrade head` (against empty `arthlens_fresh` PostGIS DB) | **Passed** — all 26 migrations (`001` → `026`) applied cleanly |
| Cold-Start Demo Seeding | `python scripts/seed_demo_accounts.py` && `python scripts/seed_demo_workspace.py` | **Passed** — 6 demo accounts + `ArthLens Demo Enterprise` seeded (`EXIT=0`) |
| Full Backend Suite + Coverage | `LLM_PROVIDER=deterministic pytest backend/tests -v --cov=backend/arthlens --cov-report=term-missing` | **321 passed in 50.59s** · **73% coverage** (`12028 stmts, 3297 miss`) |
| Ruff Lint & Format | `ruff check backend scripts --config backend/pyproject.toml` && `ruff format --check backend scripts --config backend/pyproject.toml` | **Passed** — `0` lint errors, `134` files formatted |
| Mypy Core Modules | `mypy backend/arthlens/domain backend/arthlens/security backend/arthlens/api/app.py backend/arthlens/api/auth.py backend/arthlens/decision backend/arthlens/finance backend/arthlens/services/agent_action_service.py backend/arthlens/infra/__init__.py --config-file backend/pyproject.toml --follow-imports=silent` | **Passed** — `0` errors in `28` source files (`269` errors in `10` legacy ORM/service files when running `mypy backend/arthlens`) |
| Frontend Unit, Types & Build | `cd frontend && npm test -- --run && npx tsc --noEmit && npm run build` | **Passed** — Vitest `4` files / `22` tests passed, `tsc` `0` errors, `next build` `0` errors |
| Playwright E2E Suite | `cd frontend && npx playwright test` | **Passed** — `8 passed (19.0s)` |
| Fresh-Clone Readiness & UI | `GET http://127.0.0.1:8000/health/ready` + browser login (`demo.entrepreneur@arthlens.local`) | **Passed** — `/health/ready` returned `{"status":"ready","service":"arthlens-backend"}`; Overview, Finance/GL (`8` balanced JEs), P&L, Ageing, and Khata verified populated |

---

## 6. Still Unverified

- **Live Render / Vercel End-to-End Smoke Test:** On `2026-12-21`, `https://arthlens-two.vercel.app` returned `HTTP 200`, while `https://arthlens-n6ah.onrender.com/health` and `/health/ready` returned `HTTP 429 Too Many Requests` (`Server: cloudflare`) from the Render/Cloudflare edge before reaching the backend. Live production login, Google OAuth, and workspace screens should be manually smoke-tested once Render edge throttling clears and the latest commits are deployed.
