# ArthLens System Architecture

## 1. Request & Security Pipeline

Every HTTP request passes through four middleware layers before reaching a FastAPI router:

```mermaid
flowchart LR
    Client["Next.js 14 Client"] -->|HTTPS / JSON| CORS["CORSMiddleware\nExplicit origin allowlist"]
    CORS --> RL["RateLimitingMiddleware\nPostgresRateLimiter (IP + User)\nSingle JWT decode cached on request.state"]
    RL --> CSRF["CSRFProtectionMiddleware\nFail-closed Double-Submit + Origin/Sec-Fetch-Site"]
    CSRF --> DBD["DenyByDefaultMiddleware\nEndpointPolicyRegistry + RBAC + Tenant Scoping"]
    DBD --> Router["FastAPI Router"]
    Router --> Service["Application Services\nACID Unit of Work"]
    Service --> Repo["SQLAlchemy 2 Repositories"]
    Repo --> DB[("PostgreSQL / PostGIS")]
```

## 2. Order-to-Ledger Atomic Transaction

Issuing a credit sale executes all commercial, inventory, and accounting writes inside a single PostgreSQL transaction:

```mermaid
sequenceDiagram
    actor Operator
    participant API as FastAPI /sales
    participant Svc as BusinessService
    participant DB as PostgreSQL (ACID)

    Operator->>API: POST /businesses/{id}/sales (line items)
    API->>Svc: create_sale(business_id, user_id, items)
    Svc->>DB: BEGIN TRANSACTION
    Svc->>DB: SELECT customer, products, inventory_balances FOR UPDATE
    alt Insufficient stock or credit limit exceeded
        Svc->>DB: ROLLBACK
        Svc-->>API: 400 / 409 Domain Error
    else All checks pass
        Svc->>DB: INSERT sales_invoices + sales_invoice_items
        Svc->>DB: UPDATE inventory_balances (deduct qty) + INSERT inventory_movements (with cost_basis)
        Svc->>DB: UPDATE customers (increment current_balance)
        Svc->>DB: INSERT journal_entries + journal_entry_lines (Σ Debits == Σ Credits)
        Svc->>DB: INSERT audit_logs
        Svc->>DB: COMMIT
        Svc-->>API: 201 Created (invoice + COGS + Khata updated)
    end
```

## 3. Human-Governed AI Action-Confirmation Flow

The AI copilot is strictly read-only during investigation and stages mutations as `ProposedAction` records:

```mermaid
sequenceDiagram
    actor Owner
    participant UI as Next.js Copilot UI
    participant Agent as BusinessAgent (Read-Only DAG)
    participant ActionSvc as AgentActionService
    participant DB as PostgreSQL

    Owner->>UI: Ask question / request workspace change
    UI->>Agent: POST /businesses/{id}/agent/investigate
    Agent->>DB: Execute read-only tools (P&L, Cash, Khata, 16 Decision Models)
    Agent->>ActionSvc: stage_action(action_type, payload)
    ActionSvc->>DB: INSERT agent_proposed_actions (status=PENDING_CONFIRMATION)
    Agent-->>UI: Grounded answer + pending action card
    Owner->>UI: Click Confirm (or Reject)
    UI->>ActionSvc: POST /businesses/{id}/agent/actions/{action_id}/confirm
    ActionSvc->>DB: Verify workspace, role, and PENDING_CONFIRMATION state
    ActionSvc->>DB: Execute mutation + mark EXECUTED + record audit log
    ActionSvc-->>UI: 200 OK (resource_id)
```

## 4. Numeric Precision Boundary

- **Persisted Commercial & Ledger Path (`Decimal`):** `Money` (`backend/arthlens/domain/business.py`), invoice totals, GST, inventory balances, and double-entry `JournalEntry` lines use `Decimal` quantized to 2 decimal places (`ROUND_HALF_UP`).
- **Analytical & Simulation Path (`float`):** `backend/arthlens/finance/scenarios.py` (NumPy PCG64 Monte Carlo sampling) and `backend/arthlens/decision/models.py` (NPV/IRR/break-even curves across 16 models) convert `Decimal` inputs to `float` for statistical simulation and JSON serialization, never mutating ledger balances.
