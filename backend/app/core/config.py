from functools import lru_cache

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.exc import ArgumentError
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CAMPUSBITE_",
        env_file=".env",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://campusbite:campusbite@localhost:5432/campusbite"
    secret_key: SecretStr = Field(
        default=SecretStr("development-only-change-this-secret"),
        min_length=16,
    )
    access_token_expire_minutes: int = Field(default=60, gt=0)
    environment: str = "development"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @model_validator(mode="after")
    def validate_non_development_secrets(self) -> "Settings":
        if self.environment == "development":
            return self

        insecure_signing_secrets = {
            "development-only-change-this-secret",
            "replace-with-a-long-random-secret",
            "changeme",
            "change-me",
            "your-secret-key",
        }
        signing_secret = self.secret_key.get_secret_value().strip()
        if not signing_secret or signing_secret.casefold() in insecure_signing_secrets:
            raise ValueError("A non-placeholder CAMPUSBITE_SECRET_KEY is required")

        try:
            database_password = make_url(self.database_url).password
        except (ArgumentError, TypeError, ValueError):
            raise ValueError("CAMPUSBITE_DATABASE_URL must be a valid database URL") from None

        insecure_database_passwords = {
            "",
            "campusbite",
            "change-me-for-local-use",
            "changeme",
            "change-me",
            "password",
            "postgres",
        }
        if (
            database_password is None
            or database_password.strip().casefold() in insecure_database_passwords
        ):
            raise ValueError("A non-placeholder database password is required outside development")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
