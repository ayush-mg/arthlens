# ADR-0003: Deny-by-Default Authorization Middleware

## Status
Accepted

## Context
Relying solely on per-endpoint `Depends(...)` decorators risks accidentally exposing a newly added route without authentication, role checks, or tenant scoping.

## Decision
Implement `DenyByDefaultMiddleware` (`backend/arthlens/api/app.py`) backed by `EndpointPolicyRegistry` (`backend/arthlens/security/rbac.py`). Every registered route must have an explicit `EndpointPolicy`; any route lacking a policy returns `403 Forbidden`, and every non-public route enforces JWT verification, active-user DB lookup, role membership, and `/businesses/{id}` tenant ownership/membership before reaching the handler.

## Consequences
- **Positive:** Structural fail-closed security; missing a policy fails fast in tests and production rather than leaking data.
- **Trade-off:** Every new endpoint must be registered in `EndpointPolicyRegistry`, and middleware performs a database user/membership lookup per authenticated request (mitigated by caching the decoded JWT claims across `RateLimitingMiddleware` and `DenyByDefaultMiddleware` on `request.state`).
