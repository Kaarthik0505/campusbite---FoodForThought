from decimal import Decimal
from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CAMPUSBITE_",
        env_file=".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://campusbite:campusbite@localhost:5432/campusbite"
    secret_key: SecretStr = Field(
        default=SecretStr("development-only-change-this-secret"),
        min_length=16,
    )
    access_token_expire_minutes: int = Field(default=60, gt=0)
    environment: str = "development"
    cors_allowed_origins: list[str] = Field(default_factory=list)
    slot_scheduler_interval_seconds: int = Field(default=15, ge=1, le=300)
    platform_fee: Decimal = Field(
        default=Decimal("0.00"),
        ge=Decimal("0.00"),
        max_digits=10,
        decimal_places=2,
    )
    payment_simulator_outcome: Literal["success", "failure"] = "success"

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        if self.environment != "development" and self.payment_simulator_outcome != "success":
            raise ValueError(
                "CAMPUSBITE_PAYMENT_SIMULATOR_OUTCOME=failure is only allowed in development"
            )
        if self.environment != "development":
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
                raise ValueError(
                    "A non-placeholder database password is required outside development"
                )

        origins = [origin.strip().rstrip("/") for origin in self.cors_allowed_origins]
        origins = [origin for origin in origins if origin]
        if not origins and self.environment == "development":
            origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
        if not origins:
            raise ValueError(
                "CAMPUSBITE_CORS_ALLOWED_ORIGINS must list explicit origins outside development"
            )
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                "*" in origin
                or parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or not parsed.hostname
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
            ):
                raise ValueError(
                    "CAMPUSBITE_CORS_ALLOWED_ORIGINS must contain explicit HTTP(S) origins "
                    "without paths or wildcards"
                )
            if self.environment != "development" and parsed.hostname in {
                "localhost",
                "127.0.0.1",
                "::1",
            }:
                raise ValueError("Loopback CORS origins are only allowed in development")
        self.cors_allowed_origins = origins
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
