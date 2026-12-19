"""Tests for B1 JWT secret hardening and token verification."""

from __future__ import annotations

import logging
from uuid import uuid4

import jwt
from pydantic import ValidationError
import pytest

from app.config import MIN_JWT_SECRET_BYTES, Settings, settings
from app.security import create_access_token, decode_access_token


def _clear_jwt_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)


def test_default_secret_removed_and_required_outside_development(monkeypatch):
    _clear_jwt_env(monkeypatch)

    # Default app_env is production (fail-closed)
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(_env_file=None)

    for env_name in ("production", "staging", "testing"):
        with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
            Settings(_env_file=None, app_env=env_name, jwt_secret_key="")

    # Whitespace-only must also be rejected outside development
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(_env_file=None, app_env="production", jwt_secret_key=" " * 40)


def test_missing_secret_in_development_uses_ephemeral_csprng_and_warns(
    monkeypatch, caplog
):
    _clear_jwt_env(monkeypatch)

    with caplog.at_level(logging.WARNING, logger="app.config"):
        s1 = Settings(_env_file=None, app_env="development")
        s2 = Settings(_env_file=None, app_env="dev")

    assert len(s1.jwt_secret_key.encode("utf-8")) >= MIN_JWT_SECRET_BYTES
    assert len(s2.jwt_secret_key.encode("utf-8")) >= MIN_JWT_SECRET_BYTES
    assert s1.jwt_secret_key != s2.jwt_secret_key
    assert s1.jwt_secret_key != "change-this-secret-key-in-env"
    assert any("ephemeral secret" in rec.message for rec in caplog.records)
    # Secret value must never appear in warning logs
    assert all(s1.jwt_secret_key not in rec.message for rec in caplog.records)
    assert all(s2.jwt_secret_key not in rec.message for rec in caplog.records)


@pytest.mark.parametrize("env_name", ["development", "production", "staging"])
@pytest.mark.parametrize(
    "weak_secret",
    [
        "short",
        "change-this-secret-key-in-env",  # old insecure 29-byte default
        "a" * 31,  # 31 ASCII bytes
        "é" * 15,  # 15 chars = 30 UTF-8 bytes
        "  " + ("a" * 30) + "  ",  # trimmed = 30 bytes
    ],
)
def test_weak_secret_rejected_in_all_environments(monkeypatch, env_name, weak_secret):
    _clear_jwt_env(monkeypatch)

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, app_env=env_name, jwt_secret_key=weak_secret)

    err_text = str(exc_info.value)
    assert "32 UTF-8 bytes" in err_text
    # Ensure secret material is never echoed in exception message
    assert weak_secret.strip() not in err_text


@pytest.mark.parametrize(
    "exact_secret",
    [
        "x" * 32,  # 32 ASCII bytes
        "é" * 16,  # 16 chars = exactly 32 UTF-8 bytes
    ],
)
def test_exactly_32_utf8_byte_secret_accepted(monkeypatch, exact_secret):
    _clear_jwt_env(monkeypatch)
    assert len(exact_secret.encode("utf-8")) == 32

    s_prod = Settings(_env_file=None, app_env="production", jwt_secret_key=exact_secret)
    s_dev = Settings(_env_file=None, app_env="development", jwt_secret_key=exact_secret)
    assert s_prod.jwt_secret_key == exact_secret
    assert s_dev.jwt_secret_key == exact_secret


def test_valid_secret_and_environment_alias(monkeypatch):
    _clear_jwt_env(monkeypatch)
    strong = "k" * 64
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", f"  {strong}  ")

    s = Settings(_env_file=None)
    assert s.app_env == "production"
    assert s.is_development is False
    assert s.jwt_secret_key == strong
    assert s.jwt_algorithm == "HS256"


def test_security_helpers_reject_weak_or_missing_runtime_secret(monkeypatch):
    monkeypatch.setattr(settings, "jwt_secret_key", "")
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        create_access_token("user-1", "reviewer")
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        decode_access_token("fake.token.value")

    monkeypatch.setattr(settings, "jwt_secret_key", "too-short")
    with pytest.raises(ValueError, match="32 UTF-8 bytes"):
        create_access_token("user-1", "reviewer")


def test_login_and_token_verification_with_32_byte_secret(client, monkeypatch):
    secret_32 = "é" * 16  # exactly 32 UTF-8 bytes
    monkeypatch.setattr(settings, "jwt_secret_key", secret_32)

    email = f"jwt_{uuid4().hex[:10]}@example.com"
    password = "StrongPassword123!"

    reg = client.post("/auth/register", json={"email": email, "password": password})
    assert reg.status_code == 201

    login = client.post("/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    token = login.json()["access_token"]

    header = jwt.get_unverified_header(token)
    assert header["alg"] == "HS256"

    payload = decode_access_token(token)
    assert payload["sub"] == reg.json()["id"]
    assert payload["role"] == "reviewer"

    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == email

    # Token signed with a different valid secret must be rejected
    forged = jwt.encode(
        {"sub": reg.json()["id"], "role": "admin"},
        "different-secret-key-0123456789abcdef",
        algorithm="HS256",
    )
    forged_res = client.get("/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert forged_res.status_code == 401
