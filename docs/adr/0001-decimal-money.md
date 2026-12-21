# ADR-0001: Decimal Money Value Object for Ledger Arithmetic

## Status
Accepted

## Context
Standard IEEE 754 `float` types introduce binary representation rounding errors (e.g., `0.1 + 0.2 != 0.3`). Across thousands of invoices, GST calculations, and double-entry journal lines, fractional drift breaks trial balance equality (`Σ Debits == Σ Credits`).

## Decision
Represent all monetary values in the domain and ledger layers using an immutable frozen dataclass `Money(amount: Decimal, currency: str)` (`backend/arthlens/domain/business.py`), quantized to 2 decimal places with `ROUND_HALF_UP` and guarded against currency mismatches (`CurrencyMismatchError`).

## Consequences
- **Positive:** Eliminates binary floating-point drift; `JournalEntry` invariants hold deterministically under Hypothesis property-based testing.
- **Trade-off:** Analytical modules (`finance/scenarios.py` using NumPy PCG64 and `decision/models.py` for NPV/IRR) convert `Decimal` inputs to `float` for vectorized sampling and JSON output, keeping a strict boundary so analytical floats never feed back into ledger writes.
