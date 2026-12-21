"""
Configuration and Environment Management for ArthLens.

Authoritative Reference: ArthLens Build Handbook v1.0 (Section 3.2, Part 9).
Phase: P1-5 (Database Persistence, Repositories and Integration Tests).
"""

import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal


def _load_env_file() -> None:
    """Load key-value pairs from .env if present in root or backend without overriding existing env."""
    search_paths = [
        Path(__file__).resolve().parents[3] / ".env",  # c:\arthlens\.env
        Path(__file__).resolve().parents[2] / ".env",  # c:\arthlens\backend\.env
        Path(".env"),
    ]
    for env_path in search_paths:
        if env_path.is_file():
            try:
                with open(env_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            key, val = line.split("=", 1)
                            key = key.strip()
                            val = val.strip().strip("'\"")
                            os.environ.setdefault(key, val)
                break
            except Exception:
                pass


_load_env_file()


def is_test_environment() -> bool:
    """Check if currently executing within automated test environment."""
    return (
        os.environ.get("ENVIRONMENT") == "test"
        or "PYTEST_CURRENT_TEST" in os.environ
        or "pytest" in sys.modules
    )


def _normalize_pg_url(url: str, sync: bool = True) -> str:
    url = url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://") and not url.startswith("postgresql+"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    if not sync:
        url = url.replace("postgresql+psycopg://", "postgresql+psycopg_async://")
    return url


def get_database_url(sync: bool = True) -> str:
    """
    Construct or retrieve the PostgreSQL connection URL.

    Guarantees test isolation: When executing in a test environment, automatically routes
    to a dedicated test database ('arthlens_test') to protect the persistent development
    database from destructive test cleanups (e.g., TRUNCATE).
    """
    if is_test_environment():
        test_url = os.environ.get("TEST_DATABASE_URL")
        if test_url:
            return _normalize_pg_url(test_url, sync)

    raw_url = os.environ.get("DATABASE_URL")
    if raw_url:
        if is_test_environment() and not os.environ.get("ALLOW_DANGEROUS_TEST_ON_PROD"):
            # Redirect any dev database URL to test database in test mode
            parsed_db = raw_url.rsplit("/", 1)[-1].split("?")[0]
            if "test" not in parsed_db.lower():
                base = raw_url.rsplit("/", 1)[0]
                return _normalize_pg_url(f"{base}/arthlens_test", sync)
        return _normalize_pg_url(raw_url, sync)

    user = os.environ.get("POSTGRES_USER", "arthlens_dev")
    password = os.environ.get("POSTGRES_PASSWORD", "arthlens_dev_password")
    host = os.environ.get("POSTGRES_HOST", "127.0.0.1")
    port = os.environ.get("POSTGRES_PORT", "5432")

    if is_test_environment():
        db = os.environ.get("POSTGRES_TEST_DB", "arthlens_test")
    else:
        db = os.environ.get("POSTGRES_DB", "arthlens")

    driver = "postgresql+psycopg" if sync else "postgresql+psycopg_async"
    return f"{driver}://{user}:{password}@{host}:{port}/{db}"


def get_configured_test_database_name() -> str:
    """Return explicit configured test database name."""
    test_url = os.environ.get("TEST_DATABASE_URL")
    if test_url:
        return test_url.rsplit("/", 1)[-1].split("?")[0].strip()
    return os.environ.get("POSTGRES_TEST_DB", "arthlens_test").strip()


def get_configured_development_database_name() -> str:
    """Return explicit configured development database name."""
    dev_url = os.environ.get("DEV_DATABASE_URL")
    if dev_url:
        return dev_url.rsplit("/", 1)[-1].split("?")[0].strip()
    dev_db = os.environ.get("POSTGRES_DEV_DB")
    if dev_db:
        return dev_db.strip()
    # In test mode, POSTGRES_DB might have been overridden to arthlens_test by test runners,
    # so we fallback to "arthlens" as the canonical development database.
    pg_db = os.environ.get("POSTGRES_DB", "arthlens").strip()
    if is_test_environment() and "test" in pg_db.lower():
        return "arthlens"
    return pg_db


def get_environment() -> str:
    """Return runtime environment name (development, test, production)."""
    return os.environ.get("ENVIRONMENT", "development")


def is_production_environment() -> bool:
    """Fail closed if either supported environment variable marks production."""
    return any(
        os.environ.get(name, "").strip().lower() in {"production", "prod"}
        for name in ("APP_ENV", "ENVIRONMENT")
    )


def get_google_client_id() -> str:
    """Return the configured Google OAuth web client ID, if any."""
    return os.environ.get("GOOGLE_CLIENT_ID", "").strip()


def get_google_client_ids() -> tuple[str, ...]:
    """Return all configured Google web client IDs accepted as token audiences."""
    client_ids = (
        os.environ.get("GOOGLE_CLIENT_ID", "").strip(),
        os.environ.get("NEXT_PUBLIC_GOOGLE_CLIENT_ID", "").strip(),
    )
    return tuple(dict.fromkeys(client_id for client_id in client_ids if client_id))


@lru_cache(maxsize=1)
def get_google_jwks_client() -> Any:
    """Create a process-cached Google JWKS client with bounded network timeouts."""
    from jwt import PyJWKClient

    return PyJWKClient(
        "https://www.googleapis.com/oauth2/v3/certs",
        cache_jwk_set=True,
        lifespan=3600,
        timeout=5,
    )


def get_jwt_secret_key() -> str:
    """
    Retrieve JWT secret key from environment.
    Enforces that production environments provide an explicit, non-default secret key.
    """
    secret = os.environ.get("JWT_SECRET_KEY") or os.environ.get("SECRET_KEY")
    if secret:
        if get_environment() == "production" and len(secret) < 32:
            raise RuntimeError("Production JWT secret must contain at least 32 characters.")
        return secret
    if get_environment() == "production":
        raise RuntimeError("JWT_SECRET_KEY environment variable must be set in production.")
    # Safe default for local development and test suite execution (>= 32 bytes)
    return "arthlens_dev_jwt_secret_key_at_least_32_bytes_long_2026!"


def get_jwt_algorithm() -> str:
    """JWT signature algorithm."""
    return os.environ.get("JWT_ALGORITHM", "HS256")


def get_access_token_expire_minutes() -> int:
    """JWT token expiry duration in minutes."""
    val = os.environ.get("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
    try:
        return int(val)
    except ValueError:
        return 30


def get_auth_cookie_name() -> str:
    """HTTP-only session cookie name."""
    return os.environ.get("AUTH_COOKIE_NAME", "arthlens_access_token")


def get_auth_cookie_secure() -> bool:
    """Whether session cookie requires HTTPS (Secure flag)."""
    val = os.environ.get("AUTH_COOKIE_SECURE")
    if val is not None:
        return val.lower() in ("true", "1", "yes")
    return get_environment() == "production"


def get_auth_cookie_samesite() -> Literal["lax", "strict", "none"]:
    """SameSite cookie attribute (lax, strict, none)."""
    val = os.environ.get("AUTH_COOKIE_SAMESITE", "lax").strip().lower()
    if val == "strict":
        return "strict"
    if val == "none":
        return "none"
    return "lax"


def get_rate_limit_per_minute_ip() -> int:
    """Maximum allowed requests per minute per IP address (default: 1000 in dev/test, 60 in prod)."""
    default_limit = "1000" if get_environment() in ("development", "test") else "60"
    val = os.environ.get("RATE_LIMIT_PER_MINUTE_IP", default_limit)
    try:
        return int(val)
    except ValueError:
        return int(default_limit)


def get_rate_limit_per_minute_user() -> int:
    """Maximum allowed requests per minute per authenticated user (default: 2000 in dev/test, 120 in prod)."""
    default_limit = "2000" if get_environment() in ("development", "test") else "120"
    val = os.environ.get("RATE_LIMIT_PER_MINUTE_USER", default_limit)
    try:
        return int(val)
    except ValueError:
        return int(default_limit)


def get_daily_run_quota() -> int:
    """Maximum allowed agent/simulation runs per entrepreneur per day (provisional default: 50)."""
    val = os.environ.get("DAILY_RUN_QUOTA", "50")
    try:
        return int(val)
    except ValueError:
        return 50


def get_max_cost_usd_per_run() -> float:
    """Cost cap per individual agent run in USD (Handbook Part 8.3 baseline: $0.25)."""
    val = os.environ.get("MAX_COST_USD_PER_RUN", "0.25")
    try:
        return float(val)
    except ValueError:
        return 0.25


def get_max_cost_usd_per_day() -> float:
    """Cost cap per entrepreneur per day in USD (provisional default: $5.00)."""
    val = os.environ.get("MAX_COST_USD_PER_DAY", "5.00")
    try:
        return float(val)
    except ValueError:
        return 5.00


def get_default_run_cost_reservation() -> float:
    """
    Server-side nominal cost reservation per run in USD.
    Handbook Part 8.3 indicates Loop B analytical run costs ~$0.0040.
    Provisional server reservation baseline: $0.01.
    """
    val = os.environ.get("DEFAULT_RUN_COST_RESERVATION", "0.01")
    try:
        return float(val)
    except ValueError:
        return 0.01


def get_allowed_origins() -> list[str]:
    """List of allowed CORS and CSRF origins."""
    val = os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    return [origin.strip() for origin in val.split(",") if origin.strip()]


def get_trusted_proxies() -> set[str]:
    """Set of trusted upstream reverse-proxy IP addresses for client IP resolution."""
    val = os.environ.get("TRUSTED_PROXIES", "127.0.0.1,::1,testclient")
    return {ip.strip() for ip in val.split(",") if ip.strip()}
