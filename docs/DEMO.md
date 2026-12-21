# ArthLens 5-Step Demo Walkthrough

1. **Sign In & Open Workspace:** Log in at `/login` (or seed local demo accounts with `make demo`) and open the seeded **ArthLens Demo Enterprise** workspace.
2. **Inspect Dashboard & Khata (`/workspaces/{id}` and `/khata`):** View live liquidity, receivables, payables, and the customer/supplier Khata ledger populated by the seeded transactions.
3. **Post a Credit Sale (`/sales`):** Issue a new credit invoice for an inventory-tracked product. Observe inventory deduction, GST calculation, and automatic receivable + double-entry journal posting—and verify that requesting more units than stock on hand rolls back cleanly.
4. **Analyze P&L, Scenarios & Decisions (`/finance`, `/scenarios`, `/decisions`):** Inspect the P&L and ageing metrics, run a seeded Monte Carlo simulation, and evaluate one of the 16 quantitative decision models.
5. **Review a Staged AI Copilot Action (`/agent`):** Ask the copilot a financial question or propose a working-capital goal. Inspect the `PENDING_CONFIRMATION` action card and explicitly confirm or reject it before any workspace state changes.
