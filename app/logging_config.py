"""Structured JSON logging, sensitive-data redaction, and request-ID middleware."""

from __future__ import annotations

from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
import re
import time
from typing import Any
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "X-Request-ID"
REDACTED = "[REDACTED]"

_request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")

# Only accept compact, safe request IDs from callers to prevent log injection.
_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")

_SENSITIVE_KEY_RE = re.compile(
    r"(password|passwd|secret|token|authorization|cookie|api[-_]?key|credential|x-goog-api-key)",
    re.IGNORECASE,
)

# Value-level scrubbing patterns applied to formatted log messages & string extras.
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-+/=]+", re.IGNORECASE)
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")
_API_KEY_TOKEN_RE = re.compile(r"\b(sk-[A-Za-z0-9_\-]{12,}|AIza[0-9A-Za-z_\-]{16,})\b")
_KV_SECRET_RE = re.compile(
    r"(?i)\b("
    r"password|passwd|secret|jwt_secret_key|api_key|apikey|openai_api_key|"
    r"gemini_api_key|llm_api_key|db_password|access_token|refresh_token|"
    r"authorization|x-goog-api-key|key"
    r")\s*([=:])\s*([\"']?)([^\"'\s&,;}\]]+)\3"
)

_STANDARD_RECORD_ATTRS = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "module",
        "msecs",
        "message",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "request_id",
        "stack_info",
        "thread",
        "threadName",
        "taskName",
    }
)


def get_request_id() -> str:
    """Return the active request ID for the current execution context."""
    return _request_id_ctx.get()


def resolve_request_id(raw_value: str | None) -> str:
    """Keep a validated caller-supplied request ID or generate a new UUID4."""
    if raw_value:
        cleaned = raw_value.strip()
        if _SAFE_REQUEST_ID_RE.match(cleaned):
            return cleaned
    return str(uuid4())


def redact_string(text: str) -> str:
    """Scrub secrets, passwords, JWTs, bearer tokens, and API keys from text."""
    if not text:
        return text
    scrubbed = _BEARER_RE.sub(rf"\1{REDACTED}", text)
    scrubbed = _JWT_RE.sub("[REDACTED_JWT]", scrubbed)
    scrubbed = _API_KEY_TOKEN_RE.sub("[REDACTED_KEY]", scrubbed)
    scrubbed = _KV_SECRET_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{REDACTED}", scrubbed)
    return scrubbed


def redact_value(value: Any, *, key: str | None = None) -> Any:
    """Recursively redact sensitive keys and secret-like strings."""
    if key is not None and _SENSITIVE_KEY_RE.search(key):
        return REDACTED
    if isinstance(value, dict):
        return {str(k): redact_value(v, key=str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_value(item) for item in value]
    if isinstance(value, str):
        return redact_string(value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return redact_string(str(value))


class RequestContextFilter(logging.Filter):
    """Attach the current request_id to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = get_request_id()
        return True


class JsonLogFormatter(logging.Formatter):
    """Format log records as single-line JSON with request ID and redaction."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc)
            .isoformat()
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", get_request_id()),
            "message": redact_string(record.getMessage()),
        }

        for attr, val in record.__dict__.items():
            if attr in _STANDARD_RECORD_ATTRS or attr.startswith("_"):
                continue
            payload[attr] = redact_value(val, key=attr)

        if record.exc_info:
            payload["exception"] = redact_string(self.formatException(record.exc_info))
        elif record.exc_text:
            payload["exception"] = redact_string(record.exc_text)

        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Configure root structured JSON logging idempotently."""
    resolved_level = getattr(logging, (level or "INFO").strip().upper(), logging.INFO)
    root_logger = logging.getLogger()
    root_logger.setLevel(resolved_level)

    # Ensure existing structured handler is reused rather than duplicated.
    for handler in root_logger.handlers:
        if getattr(handler, "_policypilot_structured", False):
            handler.setLevel(resolved_level)
            return

    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(resolved_level)
    stream_handler.setFormatter(JsonLogFormatter())
    stream_handler.addFilter(RequestContextFilter())
    stream_handler._policypilot_structured = True  # type: ignore[attr-defined]
    root_logger.addHandler(stream_handler)


class RequestLoggingMiddleware:
    """ASGI middleware assigning X-Request-ID and logging structured request events."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self._logger = logging.getLogger("policypilot.http")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = MutableHeaders(scope=scope)
        request_id = resolve_request_id(headers.get(REQUEST_ID_HEADER))
        token = _request_id_ctx.set(request_id)
        start = time.perf_counter()
        status_code = 500
        method = scope.get("method", "")
        path = scope.get("path", "")

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message.get("status", 500))
                resp_headers = MutableHeaders(scope=message)
                resp_headers[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            self._logger.exception(
                "HTTP request failed",
                extra={
                    "event": "http_request_error",
                    "method": method,
                    "path": path,
                    "status_code": 500,
                    "duration_ms": duration_ms,
                },
            )
            raise
        else:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            self._logger.info(
                "HTTP request completed",
                extra={
                    "event": "http_request",
                    "method": method,
                    "path": path,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )
        finally:
            _request_id_ctx.reset(token)
