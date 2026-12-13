from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    bot_token: SecretStr
    owner_telegram_id: int
    database_url: str
    redis_url: str
    encryption_key: SecretStr
    public_base_url: str = ""
    app_env: str = "production"
    app_timezone: str = "UTC"
    log_level: str = "INFO"
    default_max_per_hour: int = Field(default=50, ge=1, le=500)
    default_max_per_day: int = Field(default=300, ge=1, le=5000)
    max_recipients_per_campaign: int = Field(default=500, ge=1, le=5000)

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        if value.startswith("postgres://"):
            value = value.replace("postgres://", "postgresql+asyncpg://", 1)
        elif value.startswith("postgresql://"):
            value = value.replace("postgresql://", "postgresql+asyncpg://", 1)
        if not value.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must be a PostgreSQL URL")
        return value

    @field_validator("app_timezone")
    @classmethod
    def normalize_app_timezone(cls, value: str) -> str:
        return value.strip() or "UTC"

    @field_validator("public_base_url")
    @classmethod
    def validate_public_base_url(cls, value: str) -> str:
        value = value.rstrip("/")
        if value and not value.startswith("https://"):
            raise ValueError("PUBLIC_BASE_URL must use HTTPS")
        return value

settings = Settings()
