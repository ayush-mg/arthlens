"""
Seed an idempotent demo business workspace with realistic transactions so the
dashboard, P&L, ageing, inventory, and Khata screens are populated on first login.

Refuses to run when ENVIRONMENT=production or APP_ENV=production unless
--force-demo-seed is explicitly supplied.
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.arthlens.domain.business import (
    BusinessRole,
    ExpenseCategory,
    PaymentMethod,
)
from backend.arthlens.infra.repositories import PostgresUserRepository
from backend.arthlens.services.business_service import BusinessService

DEMO_OWNER_EMAIL = "demo.entrepreneur@arthlens.local"
DEMO_VIEWER_EMAIL = "demo.steward@arthlens.local"
DEMO_WORKSPACE_NAME = "ArthLens Demo Enterprise"


def seed_demo_workspace(force_demo_seed: bool = False) -> int:
    environments = {
        os.environ.get("APP_ENV", "").strip().lower(),
        os.environ.get("ENVIRONMENT", "").strip().lower(),
    }
    if "production" in environments and not force_demo_seed:
        raise SystemExit(
            "Refusing to seed demo workspace in production. Pass --force-demo-seed to override explicitly."
        )

    user_repo = PostgresUserRepository()
    owner = user_repo.get_by_email(DEMO_OWNER_EMAIL)
    if not owner:
        print(
            f"[SEED-WS] Owner account {DEMO_OWNER_EMAIL} not found. Run seed_demo_accounts.py first."
        )
        return 1

    owner_id = uuid.UUID(str(owner["id"]))
    svc = BusinessService()

    existing_businesses = svc.list_user_businesses(owner_id)
    for biz in existing_businesses:
        if biz.name == DEMO_WORKSPACE_NAME:
            print(
                f"[SEED-WS] Demo workspace '{DEMO_WORKSPACE_NAME}' already exists (ID: {biz.id})."
            )
            return 0

    biz = svc.create_business(
        owner_id=owner_id,
        name=DEMO_WORKSPACE_NAME,
        industry="Manufacturing & Trading",
        address="Plot 14, Industrial Area, Prayagraj",
        currency="INR",
        preferences={"opening_cash_balance": 150000.0, "opening_bank_balance": 450000.0},
    )
    b_id = biz.id
    print(f"[SEED-WS] Created workspace '{biz.name}' (ID: {b_id})")

    viewer = user_repo.get_by_email(DEMO_VIEWER_EMAIL)
    if viewer:
        try:
            svc.add_member(
                business_id=b_id,
                user_id=owner_id,
                target_user_id=uuid.UUID(str(viewer["id"])),
                role=BusinessRole.VIEWER,
            )
        except (ValueError, RuntimeError) as exc:
            print(f"[SEED-WS] Skipping viewer membership: {exc}")

    # Suppliers
    sup_1 = svc.create_supplier(b_id, owner_id, name="Bharat Steel & Alloys", phone="9811001122")
    sup_2 = svc.create_supplier(b_id, owner_id, name="Apex Packaging Corp", phone="9822003344")

    # Products
    prod_1 = svc.create_product(
        b_id,
        owner_id,
        sku="VLV-200",
        name="Industrial Valve 2-Inch",
        category="Valves",
        unit="pcs",
        purchase_price=750.00,
        selling_price=1200.00,
        min_stock_alert=20.0,
    )
    prod_2 = svc.create_product(
        b_id,
        owner_id,
        sku="GSK-105",
        name="Precision Gasket Kit",
        category="Spares",
        unit="box",
        purchase_price=260.00,
        selling_price=450.00,
        min_stock_alert=30.0,
    )

    today = date.today()
    # Purchases (populate stock + payables)
    svc.create_purchase(
        business_id=b_id,
        user_id=owner_id,
        supplier_id=sup_1.id,
        bill_number="PUR-DEMO-001",
        purchase_date=today - timedelta(days=15),
        due_date=today + timedelta(days=15),
        items=[
            {
                "product_id": prod_1.id,
                "description": prod_1.name,
                "quantity": 100.0,
                "unit_price": 750.00,
            },
        ],
        tax_amount=13500.00,
        is_cash_purchase=False,
    )
    svc.create_purchase(
        business_id=b_id,
        user_id=owner_id,
        supplier_id=sup_2.id,
        bill_number="PUR-DEMO-002",
        purchase_date=today - timedelta(days=10),
        due_date=today + timedelta(days=20),
        items=[
            {
                "product_id": prod_2.id,
                "description": prod_2.name,
                "quantity": 150.0,
                "unit_price": 260.00,
            },
        ],
        tax_amount=4680.00,
        is_cash_purchase=True,
    )

    # Customers
    cust_1 = svc.create_customer(
        b_id, owner_id, name="Metro Engineering Works", phone="9900112233", credit_limit=250000.00
    )
    cust_2 = svc.create_customer(
        b_id, owner_id, name="Surya Distributors", phone="9911223344", credit_limit=150000.00
    )

    # Credit sales (one overdue for ageing, one recent)
    inv_1 = svc.create_sales_invoice(
        business_id=b_id,
        user_id=owner_id,
        customer_id=cust_1.id,
        invoice_number="INV-DEMO-001",
        invoice_date=today - timedelta(days=25),
        due_date=today - timedelta(days=5),
        items=[
            {
                "product_id": prod_1.id,
                "description": prod_1.name,
                "quantity": 35.0,
                "unit_price": 1200.00,
            },
        ],
        tax_amount=7560.00,
        is_cash_sale=False,
    )
    svc.create_sales_invoice(
        business_id=b_id,
        user_id=owner_id,
        customer_id=cust_2.id,
        invoice_number="INV-DEMO-002",
        invoice_date=today - timedelta(days=3),
        due_date=today + timedelta(days=27),
        items=[
            {
                "product_id": prod_2.id,
                "description": prod_2.name,
                "quantity": 40.0,
                "unit_price": 450.00,
            },
        ],
        tax_amount=2160.00,
        is_cash_sale=False,
    )

    # Partial customer receipt against inv_1
    svc.record_invoice_payment(
        business_id=b_id,
        invoice_id=inv_1.id,
        user_id=owner_id,
        amount=20000.00,
        payment_date=today - timedelta(days=2),
        payment_method=PaymentMethod.BANK_TRANSFER,
        notes="Partial NEFT settlement",
    )

    # Operating expense
    svc.create_expense(
        business_id=b_id,
        user_id=owner_id,
        category=ExpenseCategory.OPERATING,
        amount=25000.00,
        record_date=today - timedelta(days=7),
        description="Monthly warehouse lease",
        payment_method=PaymentMethod.BANK_TRANSFER,
    )

    print(
        f"[SEED-WS] Seeded suppliers, products, purchases, sales, payment, and expense for '{DEMO_WORKSPACE_NAME}'."
    )
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed local ArthLens demo workspace dataset.")
    parser.add_argument(
        "--force-demo-seed",
        action="store_true",
        help="Explicitly allow demo seeding in production.",
    )
    args = parser.parse_args()
    raise SystemExit(seed_demo_workspace(force_demo_seed=args.force_demo_seed))
