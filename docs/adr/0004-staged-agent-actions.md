# ADR-0004: Staged Human-in-the-Loop Agent Actions

## Status
Accepted

## Context
Allowing an LLM copilot to directly invoke write APIs or mutate financial tables creates unacceptable risk from prompt injection, parameter hallucination, or misinterpretation of user intent.

## Decision
Restrict `BusinessToolRegistry` investigation tools to read-only queries and deterministic calculations (`backend/arthlens/agent/business_tools.py`). Any workspace mutation requested via the copilot (such as creating a financial goal) is staged as a `ProposedAction` in `PENDING_CONFIRMATION` state (`backend/arthlens/services/agent_action_service.py`) and only executes after an authorized workspace member explicitly confirms it.

## Consequences
- **Positive:** Zero autonomous ledger or workspace mutations; every executed action records actor identity, parameters, and resource ID in the audit trail.
- **Trade-off:** Adds an extra confirmation round-trip for AI-assisted mutations, which is an intentional safety control.
