import os
import sys
from pathlib import Path

# Configure BEFORE importing the app: SQLite file DB, fake LLM, inline Celery.
_DB = Path(__file__).parent / "test.db"
os.environ["AEGIS_DATABASE_URL"] = f"sqlite:///{_DB}"
os.environ["AEGIS_LLM_PROVIDER"] = "fake"
os.environ["AEGIS_CELERY_EAGER"] = "true"
os.environ["AEGIS_BACKGROUND_THREAD"] = "false"  # run jobs inline so tests are deterministic
os.environ["AEGIS_REDIS_URL"] = "memory://"
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine, init_db  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(bind=engine)
    init_db()
    yield


@pytest.fixture
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


def pytest_sessionfinish(session, exitstatus):
    engine.dispose()
    _DB.unlink(missing_ok=True)
