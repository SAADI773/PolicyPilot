import logging
from pathlib import Path
import secrets
from urllib.parse import quote_plus

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MIN_JWT_SECRET_BYTES = 32
_DEVELOPMENT_ENVS = frozenset({"dev", "development", "local"})

logger = logging.getLogger(__name__)


def validate_jwt_secret_key(secret: str) -> str:
    """Validate that a JWT secret is non-empty and at least 32 UTF-8 bytes."""
    cleaned = (secret or "").strip()
    if not cleaned:
        raise ValueError(
            f"JWT_SECRET_KEY must be set (minimum {MIN_JWT_SECRET_BYTES} UTF-8 bytes)."
        )
    secret_bytes = len(cleaned.encode("utf-8"))
    if secret_bytes < MIN_JWT_SECRET_BYTES:
        raise ValueError(
            f"JWT_SECRET_KEY must be at least {MIN_JWT_SECRET_BYTES} UTF-8 bytes "
            f"(got {secret_bytes})."
        )
    return cleaned


class Settings(BaseSettings):
    app_env: str = Field(
        default="production",
        validation_alias=AliasChoices("APP_ENV", "ENVIRONMENT"),
    )

    db_host: str = "localhost"
    db_port: int = 3306
    db_user: str = "root"
    db_password: str = ""
    db_name: str = "policypilot"
    db_url_override: str = Field(default="", validation_alias="DATABASE_URL")

    db_ssl_enabled: bool = False
    db_ssl_ca: str = ""
    db_ssl_verify_identity: bool = True

    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    rate_limit_enabled: bool = True
    trust_proxy_headers: bool = False
    rate_limit_login_max_requests: int = Field(default=10, ge=1)
    rate_limit_login_window_seconds: int = Field(default=60, ge=1)
    rate_limit_register_max_requests: int = Field(default=5, ge=1)
    rate_limit_register_window_seconds: int = Field(default=60, ge=1)
    rate_limit_evaluate_max_requests: int = Field(default=10, ge=1)
    rate_limit_evaluate_window_seconds: int = Field(default=60, ge=1)

    llm_provider: str = "auto"  # auto | openai | gemini | fallback
    llm_api_key: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""
    llm_model: str = ""
    llm_timeout_seconds: int = 30

    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        populate_by_name=True,
        hide_input_in_errors=True,
    )

    @property
    def is_development(self) -> bool:
        return self.app_env.strip().lower() in _DEVELOPMENT_ENVS

    @model_validator(mode="after")
    def validate_jwt_secret(self) -> "Settings":
        raw_secret = (self.jwt_secret_key or "").strip()
        if not raw_secret:
            if self.is_development:
                logger.warning(
                    "JWT_SECRET_KEY is not set; using an ephemeral secret for "
                    "development (%s). Set JWT_SECRET_KEY to at least %d UTF-8 bytes "
                    "for persistent tokens.",
                    self.app_env,
                    MIN_JWT_SECRET_BYTES,
                )
                self.jwt_secret_key = secrets.token_urlsafe(MIN_JWT_SECRET_BYTES)
                return self
            raise ValueError(
                f"JWT_SECRET_KEY must be set outside development "
                f"(minimum {MIN_JWT_SECRET_BYTES} UTF-8 bytes)."
            )

        self.jwt_secret_key = validate_jwt_secret_key(raw_secret)
        return self

    @property
    def database_url(self) -> str:
        if self.db_url_override:
            return self.db_url_override
        password = quote_plus(self.db_password)
        return (
            f"mysql+pymysql://{self.db_user}:{password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}?charset=utf8mb4"
        )

    @property
    def cors_origins_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        return origins or ["http://localhost:5173", "http://localhost:3000"]

    def resolve_ssl_ca_path(self) -> str | None:
        """Resolve TLS CA file path when SSL is enabled or targeting TiDB Cloud."""
        needs_ssl = (
            self.db_ssl_enabled
            or bool(self.db_ssl_ca.strip())
            or self.db_port == 4000
            or "tidbcloud.com" in self.db_host.lower()
        )
        if not needs_ssl:
            return None

        ca_setting = self.db_ssl_ca.strip()
        if ca_setting and ca_setting.lower() not in {"auto", "certifi"}:
            direct = Path(ca_setting)
            if direct.exists():
                return str(direct)
            rel_to_root = PROJECT_ROOT / ca_setting
            if rel_to_root.exists():
                return str(rel_to_root)
            raise FileNotFoundError(
                f"Configured DB_SSL_CA file not found: {ca_setting}"
            )

        bundled_pem = PROJECT_ROOT / "isrgrootx1.pem"
        if bundled_pem.exists() and ca_setting.lower() != "certifi":
            return str(bundled_pem)

        import certifi

        return certifi.where()


settings = Settings()
