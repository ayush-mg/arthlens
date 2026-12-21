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

- **Local DB-backed integration/contract tests:** Local PostgreSQL did not have the `arthlens_test` database provisioned on port 5433, so full DB-backed integration/contract tests and `pytest-cov` percentage measurement are deferred to CI (`.github/workflows/ci.yml`) where PostgreSQL 16 + PostGIS 3.4 is provisioned. Pure unit tests (`110` tests across 14 pure unit modules) ran and passed locally with `--noconftest` and `LLM_PROVIDER=deterministic`.
- **In-Process Token Revocation Store:** `backend/arthlens/security/revocation.py` defaults to an in-memory store; multi-worker deployments (`WEB_CONCURRENCY > 1`) should back token revocation with PostgreSQL or Redis.
- **Pre-existing Frontend ESLint Hook Warnings:** Two `react-hooks/exhaustive-deps` warnings in `frontend/app/workspaces/[id]/inventory/page.tsx` and `frontend/app/workspaces/[id]/layout.tsx` were left untouched to avoid altering React effect re-fetch behavior.
