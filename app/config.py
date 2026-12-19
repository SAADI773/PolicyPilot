from pathlib import Path
from urllib.parse import quote_plus

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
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

    jwt_secret_key: str = "change-this-secret-key-in-env"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    llm_provider: str = "auto"  # auto | openai | gemini | fallback
    llm_api_key: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""
    llm_model: str = ""
    llm_timeout_seconds: int = 30

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        populate_by_name=True,
    )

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
