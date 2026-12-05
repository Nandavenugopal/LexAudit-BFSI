import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.security import get_current_identity
from app.db.session import Base, get_db
from app.main import app


@pytest.fixture(autouse=True)
def restore_app_dependency_overrides():
    original = dict(app.dependency_overrides)
    yield
    app.dependency_overrides.clear()
    app.dependency_overrides.update(original)


@pytest.fixture
def isolated_database(tmp_path):
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'lexaudit-test.sqlite3').as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    try:
        yield session_factory
    finally:
        engine.dispose()


@pytest.fixture
def override_identity():
    def set_identity(role: str, user_id: int = 1, email: str | None = None):
        app.dependency_overrides[get_current_identity] = lambda: {
            "user_id": user_id,
            "role": role,
            "actor": email or f"{role}@example.test",
            "token_id": "test-session",
        }

    return set_identity
