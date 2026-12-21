"""DB-backed integration regression tests for Phase 2 security & correctness fixes."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from backend.arthlens.api.app import create_app
from backend.arthlens.infra.config import get_auth_cookie_name
from backend.arthlens.infra.repositories import PostgresUserRepository
from backend.arthlens.security.password import hash_password
from backend.arthlens.security.roles import Role


def _create_verified_user() -> dict[str, str]:
    repo = PostgresUserRepository()
    email = f"reg_{uuid.uuid4().hex[:10]}@arthlens.org"
    password = "StrongPassword2026!"
    uid = repo.save(
        {
            "email": email,
            "password_hash": hash_password(password),
            "roles": [Role.ENTREPRENEUR.value],
            "quota_counters": {"runs_today": 0},
        }
    )
    return {"id": uid, "email": email, "password": password}


@pytest.mark.integration
def test_logout_revokes_access_token_and_refresh_rotation_revokes_old_refresh_token():
    user = _create_verified_user()
    client = TestClient(create_app())
    cookie_name = get_auth_cookie_name()
    refresh_cookie_name = f"{cookie_name}_refresh"

    # 1. Login and capture access, refresh, and CSRF cookies
    login_res = client.post(
        "/auth/login", json={"email": user["email"], "password": user["password"]}
    )
    assert login_res.status_code == 200
    old_access = login_res.cookies[cookie_name]
    old_refresh = login_res.cookies[refresh_cookie_name]
    csrf = login_res.cookies["arthlens_csrf"]

    # 2. Logout -> old access token must fail with 401 on subsequent GET and POST (proving JWT cache respects revocation)
    logout_res = client.post(
        "/auth/logout",
        cookies={cookie_name: old_access, "arthlens_csrf": csrf},
        headers={"X-CSRF-Token": csrf},
    )
    assert logout_res.status_code == 200

    assert client.get("/auth/me", cookies={cookie_name: old_access}).status_code == 401
    assert (
        client.post(
            "/businesses",
            json={"name": "Revoked Biz", "industry": "Retail"},
            cookies={cookie_name: old_access, "arthlens_csrf": csrf},
            headers={"X-CSRF-Token": csrf},
        ).status_code
        == 401
    )

    # 3. Login again, rotate refresh token, and verify old refresh token cannot be reused
    login2 = client.post("/auth/login", json={"email": user["email"], "password": user["password"]})
    assert login2.status_code == 200
    refresh_token_1 = login2.cookies[refresh_cookie_name]
    csrf2 = login2.cookies["arthlens_csrf"]

    rot = client.post(
        "/auth/refresh",
        cookies={refresh_cookie_name: refresh_token_1, "arthlens_csrf": csrf2},
        headers={"X-CSRF-Token": csrf2},
    )
    assert rot.status_code == 200

    # Clear cookie jar so TestClient doesn't mix rotated arthlens_csrf with old refresh token
    client.cookies.clear()
    replay_refresh = client.post(
        "/auth/refresh",
        cookies={refresh_cookie_name: refresh_token_1, "arthlens_csrf": csrf2},
        headers={"X-CSRF-Token": csrf2},
    )
    assert replay_refresh.status_code == 401

    # Also ensure old_refresh from the logged-out session is rejected
    client.cookies.clear()
    assert (
        client.post(
            "/auth/refresh",
            cookies={refresh_cookie_name: old_refresh, "arthlens_csrf": csrf},
            headers={"X-CSRF-Token": csrf},
        ).status_code
        == 401
    )


@pytest.mark.integration
def test_cookie_post_without_csrf_cookie_returns_403_while_bearer_succeeds():
    user = _create_verified_user()
    client = TestClient(create_app())
    cookie_name = get_auth_cookie_name()

    login_res = client.post(
        "/auth/login", json={"email": user["email"], "password": user["password"]}
    )
    assert login_res.status_code == 200
    access_token = login_res.json()["access_token"]

    # Cookie-authenticated POST without arthlens_csrf cookie -> 403
    fresh_client = TestClient(create_app())
    blocked = fresh_client.post(
        "/businesses",
        json={"name": "No CSRF Cookie Biz", "industry": "Retail"},
        cookies={cookie_name: access_token},
    )
    assert blocked.status_code == 403
    assert "csrf" in blocked.json()["detail"].lower()

    # Bearer-authenticated POST without any cookie -> 201
    allowed = fresh_client.post(
        "/businesses",
        json={"name": "Bearer Biz", "industry": "Retail"},
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert allowed.status_code == 201


@pytest.mark.integration
def test_password_reset_single_use_expiry_and_cross_instance():
    user = _create_verified_user()
    app1_client = TestClient(create_app())
    app2_client = TestClient(create_app())

    # 1. Request reset on app instance 1
    req_res = app1_client.post("/auth/password-reset/request", json={"email": user["email"]})
    assert req_res.status_code == 200
    reset_token = req_res.json()["dev_recovery_token"]

    # 2. Confirm reset on separate app instance 2 (proves Postgres persistence, no in-memory state)
    new_pwd = "UpdatedSecurePassword2026!"
    conf_res = app2_client.post(
        "/auth/password-reset/confirm",
        json={"token": reset_token, "new_password": new_pwd},
    )
    assert conf_res.status_code == 200

    # 3. Single-use: replay must fail with 400
    replay_res = app2_client.post(
        "/auth/password-reset/confirm",
        json={"token": reset_token, "new_password": "AnotherPassword2026!"},
    )
    assert replay_res.status_code == 400

    # 4. Expiry (> 15 minutes): backdate expires_at in repository and verify rejection
    import hashlib

    req_res2 = app1_client.post("/auth/password-reset/request", json={"email": user["email"]})
    assert req_res2.status_code == 200
    expired_token = req_res2.json()["dev_recovery_token"]

    past = datetime.now(timezone.utc) - timedelta(minutes=16)
    expired_hash = hashlib.sha256(expired_token.encode()).hexdigest()
    PostgresUserRepository().set_password_reset_token(user["id"], expired_hash, past)

    exp_res = app2_client.post(
        "/auth/password-reset/confirm",
        json={"token": expired_token, "new_password": "ExpiredAttemptPassword2026!"},
    )
    assert exp_res.status_code == 400


@pytest.mark.integration
@pytest.mark.parametrize("suffix", [".local", ".test", ".example"])
def test_production_never_returns_dev_otp_or_recovery_token_for_local_domains(monkeypatch, suffix):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "prod-test-secret-key-at-least-32-chars-2026")
    monkeypatch.setenv("EXPOSE_DEV_OTP_ON_SCREEN", "true")

    repo = PostgresUserRepository()
    email = f"prod_{uuid.uuid4().hex[:8]}@sandbox{suffix}"
    password = "ProdTestPassword2026!"
    repo.save(
        {
            "email": email,
            "password_hash": hash_password(password),
            "roles": [Role.ENTREPRENEUR.value],
            "quota_counters": {"runs_today": 0},
        }
    )

    client = TestClient(create_app())

    otp_res = client.post("/auth/login/initiate", json={"email": email, "password": password})
    assert otp_res.status_code == 202
    assert "dev_otp_preview" not in otp_res.json()

    reset_res = client.post("/auth/password-reset/request", json={"email": email})
    assert reset_res.status_code == 200
    assert "dev_recovery_token" not in reset_res.json()
    assert "dev_reset_url" not in reset_res.json()
