# ADR-0002: Row-Level Locking (`SELECT ... FOR UPDATE`) for Inventory & Returns

## Status
Accepted

## Context
Concurrent checkout operators or duplicate return requests can read the same `InventoryBalance` row simultaneously, leading to negative stock or double-refunded quantities under read-committed isolation.

## Decision
Wrap multi-step commercial mutations (sales posting, purchase returns, sales returns) in a single SQLAlchemy transaction and acquire pessimistic row locks via `with_for_update()` on affected inventory, invoice, and party rows before validating quantities and writing ledger postings.

## Consequences
- **Positive:** Prevents lost updates and concurrent overselling; verified by multi-threaded integration tests in `backend/tests/integration/test_concurrency_and_locking.py`.
- **Trade-off:** Serializes concurrent writes targeting the exact same SKU/warehouse row, trading minor write contention for strict inventory consistency.
