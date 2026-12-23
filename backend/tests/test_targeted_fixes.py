from types import SimpleNamespace

import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.core.security import verify_password
from app.db import seed
from app.models.campus import Campus
from app.models.enums import Role
from app.models.user import User

DEVELOPMENT_DATABASE_URL = (
    "postgresql+psycopg://campusbite:change-me-for-local-use@localhost:5433/campusbite"
)
TEST_DATABASE_URL = (
    "postgresql+psycopg://campusbite:integration-test-password@localhost:5433/campusbite_test"
)
TEST_SIGNING_SECRET = "test-only-signing-secret-not-a-credential"


def test_development_settings_allow_local_defaults() -> None:
    settings = Settings(
        environment="development",
        database_url=DEVELOPMENT_DATABASE_URL,
    )

    assert settings.environment == "development"


@pytest.mark.parametrize(
    ("secret_key", "database_url"),
    [
        ("replace-with-a-long-random-secret", TEST_DATABASE_URL),
        (TEST_SIGNING_SECRET, DEVELOPMENT_DATABASE_URL),
    ],
)
def test_non_development_settings_reject_placeholder_secrets(
    secret_key: str,
    database_url: str,
) -> None:
    with pytest.raises(ValidationError) as error:
        Settings(
            environment="production",
            database_url=database_url,
            secret_key=secret_key,
        )

    assert "required" in str(error.value)
    assert secret_key not in str(error.value)


def test_non_development_settings_reject_missing_signing_secret() -> None:
    with pytest.raises(ValidationError) as error:
        Settings(
            environment="production",
            database_url=TEST_DATABASE_URL,
        )

    assert "CAMPUSBITE_SECRET_KEY" in str(error.value)
    assert "development-only-change-this-secret" not in str(error.value)


@pytest.mark.parametrize(
    "database_url",
    [
        "postgresql+psycopg://campusbite@localhost:5433/campusbite",
        "postgresql+psycopg://campusbite:@localhost:5433/campusbite",
        "postgresql+psycopg://campusbite:campusbite@localhost:5433/campusbite",
    ],
)
def test_non_development_settings_reject_missing_or_default_database_password(
    database_url: str,
) -> None:
    with pytest.raises(ValidationError) as error:
        Settings(
            environment="production",
            database_url=database_url,
            secret_key=TEST_SIGNING_SECRET,
        )

    assert "database password" in str(error.value)
    assert "campusbite" not in str(error.value)


def test_non_development_settings_accept_valid_secrets() -> None:
    settings = Settings(
        environment="staging",
        database_url=TEST_DATABASE_URL,
        secret_key=TEST_SIGNING_SECRET,
        cors_allowed_origins=["https://campusbite.example"],
    )

    assert settings.secret_key == SecretStr(TEST_SIGNING_SECRET)
    assert settings.cors_allowed_origins == ["https://campusbite.example"]


def test_empty_non_development_secret_is_rejected_without_echoing_input() -> None:
    with pytest.raises(ValidationError) as error:
        Settings(
            environment="production",
            database_url=TEST_DATABASE_URL,
            secret_key="",
        )

    assert "too_short" in str(error.value)


def test_user_email_is_normalized_before_persistence(db) -> None:
    user = User(
        email="  Case.Sensitive@Example.Test ",
        full_name="Email Test",
        hashed_password="unused",
        role=Role.STUDENT,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    assert user.email == "case.sensitive@example.test"
    assert db.scalar(select(func.count(User.id))) == 1


def test_postgres_rejects_case_insensitive_duplicate_email(db) -> None:
    values = {
        "full_name": "Email Test",
        "hashed_password": "unused",
        "role": Role.STUDENT.value,
    }
    db.execute(insert(User).values(email="case.duplicate@example.test", **values))
    db.commit()

    with pytest.raises(IntegrityError):
        db.execute(insert(User).values(email="CASE.DUPLICATE@example.test", **values))
        db.commit()
    db.rollback()


def test_seed_refuses_non_development_before_opening_database(
    db,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(seed, "get_settings", lambda: SimpleNamespace(environment="production"))
    monkeypatch.setattr(seed, "SessionLocal", lambda: pytest.fail("database opened before guard"))

    with pytest.raises(RuntimeError, match="development environment"):
        seed.seed_data()

    assert db.scalar(select(func.count(User.id))) == 0


def test_development_seed_remains_repeatable(
    db,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(seed, "get_settings", lambda: SimpleNamespace(environment="development"))
    monkeypatch.setattr(
        seed,
        "SessionLocal",
        sessionmaker(bind=db.get_bind(), expire_on_commit=False),
    )

    seed.seed_data()
    student_two = db.scalar(
        select(User).where(User.email == "student2.north@campusbite.local")
    )
    south = db.scalar(select(Campus).where(Campus.code == "SOUTH"))
    assert student_two is not None
    assert south is not None
    student_two.campus_id = south.id
    student_two.hashed_password = "stale-demo-password"
    db.commit()

    seed.seed_data()

    from app.models.restaurant import MenuItem, Restaurant
    from app.models.slot import Slot

    assert db.scalar(select(func.count(Campus.id))) == 2
    assert db.scalar(select(func.count(Restaurant.id))) == 2
    assert db.scalar(select(func.count(MenuItem.id))) == 48
    assert db.scalar(select(func.count(User.id))) == 6
    assert db.scalar(select(func.count(Slot.id))) == 1
    db.refresh(student_two)
    north = db.scalar(select(Campus).where(Campus.code == "NORTH"))
    assert north is not None
    assert student_two.role == Role.STUDENT
    assert student_two.campus_id == north.id
    assert verify_password(seed.DEMO_PASSWORD, student_two.hashed_password)
    for restaurant in db.scalars(select(Restaurant)).all():
        assert (
            db.scalar(
                select(func.count(MenuItem.id)).where(
                    MenuItem.restaurant_id == restaurant.id
                )
            )
            == 24
        )
