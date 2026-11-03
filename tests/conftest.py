import os

# app modülleri import edilirken bu değişkenler okunur
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost:5432/test")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ["API_KEY"] = "test-key"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.db import Base, get_db


class FakeRedis:
    def __init__(self):
        self.pushed = []
        self.healthy = True

    def lpush(self, key, value):
        self.pushed.append((key, value))

    def ping(self):
        if not self.healthy:
            raise ConnectionError("redis down")
        return True


@pytest.fixture
def db_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(db_engine):
    return sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)


@pytest.fixture
def fake_redis(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(main, "redis_client", fake)
    return fake


@pytest.fixture
def client(db_engine, session_factory, fake_redis, monkeypatch):
    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setattr(main, "engine", db_engine)
    yield TestClient(main.app, headers={"X-API-Key": "test-key"})
    main.app.dependency_overrides.clear()