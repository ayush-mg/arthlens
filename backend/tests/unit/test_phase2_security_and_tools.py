"""Unit tests for Phase 2 security hardening and agent tool input validation."""

from __future__ import annotations

import uuid
from unittest.mock import MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.arthlens.agent.business_tools import BusinessToolRegistry
from backend.arthlens.api.app import CSRFProtectionMiddleware
from backend.arthlens.infra.config import get_auth_cookie_name


def _make_csrf_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(CSRFProtectionMiddleware)

    @app.post("/mutate")
    def mutate() -> dict[str, str]:
        return {"status": "ok"}

    return app


def test_csrf_fails_closed_when_cookie_auth_lacks_csrf_cookie():
    client = TestClient(_make_csrf_app())
    cookie_name = get_auth_cookie_name()
    res = client.post("/mutate", cookies={cookie_name: "fake-jwt"})
    assert res.status_code == 403
    assert "CSRF" in res.json()["detail"]


def test_csrf_allows_matching_csrf_cookie_and_header():
    client = TestClient(_make_csrf_app())
    cookie_name = get_auth_cookie_name()
    res = client.post(
        "/mutate",
        cookies={cookie_name: "fake-jwt", "arthlens_csrf": "csrf-abc"},
        headers={"X-CSRF-Token": "csrf-abc"},
    )
    assert res.status_code == 200


def test_identify_data_gaps_handles_non_numeric_inputs():
    svc = MagicMock()
    svc.verify_access.return_value = None
    registry = BusinessToolRegistry(svc)
    res = registry._tool_identify_data_gaps(
        {
            "business_id": str(uuid.uuid4()),
            "user_id": str(uuid.uuid4()),
            "decision_model": "NEW_PRODUCT_ADDITION",
            "supplied_inputs": {
                "selling_price": "not-a-number",
                "variable_cost": True,
                "expected_monthly_volume": 100,
            },
        }
    )
    assert res["has_data_gaps"] is True
    assert set(res["missing_inputs"]) == {"selling_price", "variable_cost"}


import pytest  # noqa: E402


@pytest.mark.parametrize(
    "omitted_field",
    [
        "principal",
        "interest_rate_pct",
        "loan_tenure_years",
        "expected_return",
        "return_horizon_years",
        "inflation_rate_pct",
    ],
)
def test_evaluate_investment_and_loan_rejects_each_omitted_required_arg(omitted_field):
    svc = MagicMock()
    svc.verify_access.return_value = None
    registry = BusinessToolRegistry(svc)
    args = {
        "business_id": str(uuid.uuid4()),
        "user_id": str(uuid.uuid4()),
        "principal": 10000,
        "interest_rate_pct": 10,
        "loan_tenure_years": 2,
        "expected_return": 20000,
        "return_horizon_years": 2,
        "inflation_rate_pct": 5,
    }
    del args[omitted_field]
    res = registry._tool_evaluate_investment_and_loan(args)
    assert res["status"] == "MISSING_INPUTS"
    assert omitted_field in res["missing_inputs"]


def test_evaluate_investment_and_loan_requires_explicit_inputs():
    svc = MagicMock()
    svc.verify_access.return_value = None
    registry = BusinessToolRegistry(svc)
    res = registry._tool_evaluate_investment_and_loan(
        {
            "business_id": str(uuid.uuid4()),
            "user_id": str(uuid.uuid4()),
        }
    )
    assert res["status"] == "MISSING_INPUTS"
    assert set(res["missing_inputs"]) == {
        "principal",
        "interest_rate_pct",
        "loan_tenure_years",
        "expected_return",
        "return_horizon_years",
        "inflation_rate_pct",
    }


def test_evaluate_investment_and_loan_computes_with_decimal_precision():
    svc = MagicMock()
    svc.verify_access.return_value = None
    svc.get_cash_position.return_value = {"total_liquidity": "50000.00"}
    registry = BusinessToolRegistry(svc)
    res = registry._tool_evaluate_investment_and_loan(
        {
            "business_id": str(uuid.uuid4()),
            "user_id": str(uuid.uuid4()),
            "principal": 10000,
            "interest_rate_pct": 10,
            "loan_tenure_years": 2,
            "expected_return": 20000,
            "return_horizon_years": 2,
            "inflation_rate_pct": 5,
        }
    )
    assert res["status"] == "SUCCESS"
    assert res["total_repayment"] == 12100.0
    assert res["interest_cost"] == 2100.0
    assert res["nominal_net_profit"] == 7900.0
    assert res["liquidity_coverage"] is True
    assert res["verdict"] == "PROCEED"
