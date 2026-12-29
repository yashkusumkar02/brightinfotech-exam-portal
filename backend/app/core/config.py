"""Application configuration loaded from environment variables."""

from functools import lru_cache
import secrets
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized application settings backed by environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_NAME: str = "DRISHTI – Interactive Coding & Learning Platform"
    APP_ENV: str = "development"
    APP_TIMEZONE: str = "Asia/Kolkata"
    DEBUG: bool = False
    FRONTEND_URL: str = "http://localhost:5173"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8888,http://127.0.0.1:8888"

    # Security
    JWT_SECRET_KEY: str = "dev-only-jwt-secret-change-in-production-32chars"
    ACCESS_CODE_HMAC_SECRET: str = "dev-only-hmac-secret-change-in-production-32chars"
    JWT_EXPIRE_MINUTES: int = 480
    RATE_LIMIT_PER_MINUTE: int = 120

    # Initial Admin Bootstrap (never hardcoded in production; override via env)
    INITIAL_ADMIN_EMAIL: str = ""
    INITIAL_ADMIN_PASSWORD: str = ""
    INITIAL_ADMIN_NAME: str = "BrightInfoTech Admin"

    # Database
    DATABASE_URL: str = "sqlite:///./brightinfotech_local.db"
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""

    # AI Question Generator defaults (API key is uploaded securely via Admin Settings)
    AI_PROVIDER: str = "grok"
    AI_MODEL: str = "grok-4.7"
    AI_BASE_URL: str = ""

    # Isolated Python Code Execution
    SANDBOX_MODE: str = "local_isolated"  # judge0 | remote_sandbox | local_isolated
    JUDGE0_API_URL: str = "https://judge0-ce.p.rapidapi.com"
    JUDGE0_API_KEY: str = ""
    SANDBOX_SERVICE_URL: str = "http://localhost:8090"
    SANDBOX_API_TOKEN: str = ""
    CODE_EXEC_TIMEOUT_SECONDS: int = 5
    CODE_EXEC_MEMORY_MB: int = 128
    CODE_EXEC_MAX_OUTPUT_BYTES: int = 16384

    # Transactional Email
    EMAIL_PROVIDER: str = "resend"
    RESEND_API_KEY: str = ""
    EMAIL_FROM: str = "BrightInfoTech Exams <exams@brightinfotech.example>"
    RESEND_WEBHOOK_SECRET: str = ""
    SUPPORT_EMAIL: str = "support@brightinfotech.edu"

    # AI Scalability & Concurrency
    AI_MAX_CONCURRENCY: int = 4
    EXAM_SESSION_TTL_MINUTES: int = 480

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]
        fe = (self.FRONTEND_URL or "").strip().rstrip("/")
        if fe and fe not in origins:
            origins.append(fe)
        return origins

    @property
    def normalized_database_url(self) -> str:
        url = (self.DATABASE_URL or "").strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://"):]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://"):]
        return url

    def validate_production_secrets(self) -> None:
        if self.APP_ENV.lower() == "production":
            if "dev-only" in self.JWT_SECRET_KEY or len(self.JWT_SECRET_KEY) < 32:
                raise RuntimeError("JWT_SECRET_KEY must be set to a strong random value in production.")
            if "dev-only" in self.ACCESS_CODE_HMAC_SECRET or len(self.ACCESS_CODE_HMAC_SECRET) < 32:
                raise RuntimeError("ACCESS_CODE_HMAC_SECRET must be set to a strong random value in production.")
            if self.normalized_database_url.lower().startswith("sqlite"):
                raise RuntimeError(
                    "Production deployment cannot use a temporary local SQLite database. "
                    "Configure DATABASE_URL with your Supabase PostgreSQL connection string."
                )


@lru_cache()
def get_settings() -> Settings:
    return Settings()


def generate_ephemeral_secret() -> str:
    return secrets.token_urlsafe(32)
