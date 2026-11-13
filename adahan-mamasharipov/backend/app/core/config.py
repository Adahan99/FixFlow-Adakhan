from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "FixFlow"
    API_V1_PREFIX: str = "/api/v1"

    # Database. Local-development defaults only; compose and .env override them.
    DATABASE_URL: str = "postgresql+asyncpg://fixflow:fixflow_dev_password@localhost:5432/fixflow"
    DB_CONNECT_TIMEOUT_SECONDS: float = 5.0
    DB_COMMAND_TIMEOUT_SECONDS: float = 30.0
    READINESS_TIMEOUT_SECONDS: float = 3.0

    # Auth & security
    SECRET_KEY: str = "dev-only-secret-change-me-dev-only-secret-change-me"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    # Login throttling (SEC-03): failures per window, stored in PostgreSQL.
    LOGIN_WINDOW_MINUTES: int = 15
    LOGIN_MAX_FAILURES_PER_EMAIL: int = 5
    LOGIN_MAX_FAILURES_PER_IP: int = 30
    # Comma-separated list of explicitly allowed browser origins (SEC-03).
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Storage
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MiB (COMM-05)
    ALLOWED_IMAGE_TYPES: list[str] = ["image/jpeg", "image/png", "image/webp"]

    # Localization
    DEFAULT_TIMEZONE: str = "Asia/Bishkek"

    # Logging
    LOG_LEVEL: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
