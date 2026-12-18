import os
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app


@pytest.fixture(scope="session")
def test_engine() -> Generator[Engine, None, None]:
    database_url = os.getenv("CAMPUSBITE_TEST_DATABASE_URL")
    test_schema: str | None = None
    if database_url:
        test_schema = f"campusbite_pytest_{os.getpid()}"
        engine = create_engine(
            database_url,
            connect_args={"options": f"-csearch_path={test_schema}"},
            pool_pre_ping=True,
        )
        with engine.begin() as connection:
            connection.exec_driver_sql(f'CREATE SCHEMA "{test_schema}"')
    else:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(engine, "connect")
        def enable_sqlite_foreign_keys(connection, _record) -> None:
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    try:
        yield engine
    finally:
        if test_schema is not None:
            with engine.begin() as connection:
                connection.exec_driver_sql(f'DROP SCHEMA "{test_schema}" CASCADE')
        engine.dispose()


@pytest.fixture
def db(test_engine: Engine) -> Generator[Session, None, None]:
    Base.metadata.create_all(test_engine)
    session_factory = sessionmaker(bind=test_engine, expire_on_commit=False)
    with session_factory() as session:
        yield session
    Base.metadata.drop_all(test_engine)


@pytest.fixture
def client(db: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = override_get_db
    was_disabled = getattr(app.state, "disable_slot_scheduler", False)
    app.state.disable_slot_scheduler = True
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.state.disable_slot_scheduler = was_disabled
