from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "FixFlow"
    API_V1_PREFIX: str = "/api/v1"
    
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://fixflow:fixflow_secure_password_demo@localhost:5432/fixflow"
    DATABASE_URL_SYNC: str = "postgresql://fixflow:fixflow_secure_password_demo@localhost:5432/fixflow"
    
    # Auth & Security
    SECRET_KEY: str = "fixflow_demo_secret_key_32_chars_minimum_length_example!"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 240
    
    # Storage
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MiB (COMM-05)
    ALLOWED_IMAGE_TYPES: list[str] = ["image/jpeg", "image/png", "image/webp"]
    
    # Timezone & Localization
    DEFAULT_TIMEZONE: str = "Asia/Bishkek"
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()

