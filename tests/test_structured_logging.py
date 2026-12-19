"""Tests for B4 structured JSON logging, request IDs, and secret redaction."""

from __future__ import annotations

import json
import logging
from uuid import UUID, uuid4

from app.logging_config import (
    JsonLogFormatter,
    REDACTED,
    REQUEST_ID_HEADER,
    RequestContextFilter,
    configure_logging,
    get_request_id,
    redact_string,
    resolve_request_id,
)


def test_response_generates_unique_request_ids_and_logs_structured_event(client, caplog):
    formatter = JsonLogFormatter()
    with caplog.at_level(logging.INFO, logger="policypilot.http"):
        r1 = client.get("/health")
        r2 = client.get("/health")

    assert r1.status_code == 200
    assert r2.status_code == 200

    id1 = r1.headers[REQUEST_ID_HEADER]
    id2 = r2.headers[REQUEST_ID_HEADER]
    assert id1 != id2
    UUID(id1)
    UUID(id2)

    http_records = [r for r in caplog.records if r.name == "policypilot.http"]
    assert len(http_records) >= 2

    parsed_1 = json.loads(formatter.format(http_records[-2]))
    parsed_2 = json.loads(formatter.format(http_records[-1]))
    assert parsed_1["request_id"] == id1
    assert parsed_2["request_id"] == id2
    assert parsed_1["event"] == "http_request"
    assert parsed_1["method"] == "GET"
    assert parsed_1["path"] == "/health"
    assert parsed_1["status_code"] == 200
    assert isinstance(parsed_1["duration_ms"], (int, float))
    assert parsed_1["timestamp"].endswith("Z")
    # Context must be cleaned up after request completes
    assert get_request_id() == "-"


def test_caller_request_id_echoed_when_safe_and_rejected_when_unsafe(client, caplog):
    safe_id = "req-abc_123:01"
    with caplog.at_level(logging.INFO, logger="policypilot.http"):
        res_safe = client.get("/health", headers={REQUEST_ID_HEADER: safe_id})
        res_unsafe = client.get(
            "/does-not-exist",
            headers={REQUEST_ID_HEADER: "bad\nlog-injection" + ("x" * 80)},
        )

    assert res_safe.status_code == 200
    assert res_safe.headers[REQUEST_ID_HEADER] == safe_id

    assert res_unsafe.status_code == 404
    generated_id = res_unsafe.headers[REQUEST_ID_HEADER]
    assert "\n" not in generated_id
    UUID(generated_id)

    assert resolve_request_id("bad id with spaces") != "bad id with spaces"
    assert resolve_request_id(safe_id) == safe_id

    http_records = [r for r in caplog.records if r.name == "policypilot.http"]
    formatter = JsonLogFormatter()
    parsed_safe = json.loads(formatter.format(http_records[-2]))
    parsed_404 = json.loads(formatter.format(http_records[-1]))
    assert parsed_safe["request_id"] == safe_id
    assert parsed_404["request_id"] == generated_id
    assert parsed_404["status_code"] == 404


def test_formatter_redacts_passwords_jwt_secrets_and_tokens():
    fake_jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.signaturePart123"
    fake_openai = "sk-test-1234567890abcdefghijklmnop"
    fake_gemini = "AIzaSyFakeKey1234567890abcdefghi"
    raw_msg = (
        f"password=SuperSecretPass! jwt_secret_key=my_jwt_secret_value "
        f"Authorization: Bearer {fake_jwt} openai_key={fake_openai} "
        f"gemini={fake_gemini} ?key={fake_gemini}"
    )

    scrubbed = redact_string(raw_msg)
    for sensitive in (
        "SuperSecretPass!",
        "my_jwt_secret_value",
        fake_jwt,
        fake_openai,
        fake_gemini,
    ):
        assert sensitive not in scrubbed
    assert REDACTED in scrubbed

    formatter = JsonLogFormatter()
    record = logging.LogRecord(
        name="app.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg=raw_msg,
        args=(),
        exc_info=None,
    )
    record.password = "PlainPassword!"
    record.jwt_secret_key = "ShouldNeverAppear12345678901234567890"
    record.nested = {
        "api_key": fake_openai,
        "authorization": f"Bearer {fake_jwt}",
        "safe_field": "ok",
    }
    RequestContextFilter().filter(record)

    payload = json.loads(formatter.format(record))
    serialized = json.dumps(payload)
    assert "PlainPassword!" not in serialized
    assert "ShouldNeverAppear" not in serialized
    assert fake_openai not in serialized
    assert fake_jwt not in serialized
    assert fake_gemini not in serialized
    assert payload["password"] == REDACTED
    assert payload["jwt_secret_key"] == REDACTED
    assert payload["nested"]["api_key"] == REDACTED
    assert payload["nested"]["authorization"] == REDACTED
    assert payload["nested"]["safe_field"] == "ok"


def test_login_logs_never_expose_password_or_access_token(client, caplog):
    email = f"log_{uuid4().hex[:8]}@example.com"
    secret_password = "UltraSecretPassword!98765"

    with caplog.at_level(logging.DEBUG):
        reg = client.post("/auth/register", json={"email": email, "password": secret_password})
        assert reg.status_code == 201
        login = client.post("/auth/login", json={"email": email, "password": secret_password})
        assert login.status_code == 200
        token = login.json()["access_token"]
        me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200

    assert REQUEST_ID_HEADER in login.headers
    assert REQUEST_ID_HEADER in me.headers

    formatter = JsonLogFormatter()
    all_output = "\n".join(formatter.format(r) for r in caplog.records)
    assert secret_password not in all_output
    assert token not in all_output


def test_configure_logging_is_idempotent():
    configure_logging("INFO")
    count_after_first = sum(
        1 for h in logging.getLogger().handlers if getattr(h, "_policypilot_structured", False)
    )
    configure_logging("DEBUG")
    count_after_second = sum(
        1 for h in logging.getLogger().handlers if getattr(h, "_policypilot_structured", False)
    )
    assert count_after_first == 1
    assert count_after_second == 1
    # Restore default INFO level
    configure_logging("INFO")
