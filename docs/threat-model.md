# ArthLens Threat Model

## 1. Critical Assets
- **Financial Ledger Integrity:** Double-entry `journal_entries`, `sales_invoices`, `purchases`, and party `customers`/`suppliers` balances.
- **Inventory Cost Basis:** `inventory_balances` and `inventory_movements` (`cost_basis` used for COGS and P&L).
- **Authentication & Session Credentials:** Argon2id password hashes, JWT signing keys, HTTP-only auth cookies, and refresh/revocation records.
- **Tenant Isolation:** Multi-business workspace boundaries (`/businesses/{business_id}/...`).
- **LLM API Credentials:** `GEMINI_API_KEY` / `OPENAI_API_KEY` and user financial context sent to providers.

## 2. Trust Boundaries
1. **Browser ↔ FastAPI Gateway:** Untrusted public internet. Protected by CORS allowlist, `RateLimitingMiddleware`, `CSRFProtectionMiddleware`, and `DenyByDefaultMiddleware`.
2. **FastAPI ↔ PostgreSQL:** Internal DB boundary. Protected by parameterized SQLAlchemy queries, `SELECT ... FOR UPDATE` row locks, and `assert_safe_test_database` isolation in tests.
3. **Application ↔ External LLM Provider:** Egress boundary. Protected by `CredentialFirewall` secret redaction, schema-validated structured outputs, and read-only tool execution.

## 3. Mitigations Implemented
- **Broken Access Control / IDOR:** `DenyByDefaultMiddleware` extracts `{business_id}` from paths and verifies workspace ownership or active `BusinessMembership` before any handler runs; un-policied routes fail closed with `403`.
- **CSRF on Cookie Auth:** `CSRFProtectionMiddleware` enforces double-submit `arthlens_csrf` cookie + `X-CSRF-Token` header (fail-closed when `arthlens_csrf` is absent), `Sec-Fetch-Site`, and `Origin` validation for state-changing requests.
- **Credential & Token Exposure:** Passwords hashed with Argon2id; password reset tokens stored as SHA-256 hashes in PostgreSQL; dev OTP/reset token previews blocked when `ENVIRONMENT=production` or `APP_ENV=production`.
- **Brute Force / Abuse:** `PostgresRateLimiter` enforces atomic per-IP and per-user sliding limits across workers via `INSERT ... ON CONFLICT DO UPDATE`.
- **LLM Hallucination / Unauthorized Writes:** Quantitative math runs in deterministic Python (`DecisionIntelligenceEngine`, `FinancialIntelligenceEngine`); mutations require staged `ProposedAction` confirmation.

## 4. Known Gaps & Operational Risks
- **Render Free-Tier Cold Starts:** Initial requests after inactivity can take 30–50s while the container wakes.
- **In-Process Token Revocation Store Default:** Unless backed by a shared DB/Redis revocation table across workers, token revocation on logout/password-reset is process-local when `WEB_CONCURRENCY > 1` (password-reset additionally updates DB password/reset state).
- **Proxy Header Trust:** `X-Forwarded-For` is only trusted for IPs listed in `TRUSTED_PROXIES`; misconfigured proxy lists behind a load balancer will attribute all traffic to the proxy IP.
