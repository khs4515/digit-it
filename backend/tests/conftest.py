"""Shared pytest fixtures: isolated SQLite test database, seeded data, and CAPTCHA helpers."""
import base64
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Configure the environment BEFORE importing the application/settings.
_TMP_DIR = Path(tempfile.mkdtemp(prefix="scholarpulse_tests_"))
os.environ.update(
    {
        "DATABASE_URL": f"sqlite:///{(_TMP_DIR / 'test.db').as_posix()}",
        "BCRYPT_ROUNDS": "4",
        "AUTO_SEED": "false",
        "ENFORCE_CAPTCHA": "true",
        "ENVIRONMENT": "test",
        "JWT_SECRET_KEY": "unit-test-secret-key-scholarpulse-0123456789abcdef",
        "JWT_ACCESS_EXPIRE_MINUTES": "30",
        "JWT_ISSUER": "scholarpulse-api",
        "JWT_AUDIENCE": "scholarpulse-clients",
        "AUTH_RATE_LIMIT_PER_MIN": "10000",
        "AI_RATE_LIMIT_PER_MIN": "10000",
        "LOG_DIR": str(_TMP_DIR / "logs"),
        "LOG_RETENTION_DAYS": "7",
        "UPLOAD_DIR": str(_TMP_DIR / "uploads"),
    }
)

from fastapi.testclient import TestClient  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.security import rate_limiter  # noqa: E402
from app.seed import seed_database  # noqa: E402


def extract_captcha_answer(image_data_url: str) -> str:
    """Read the math challenge from the generated SVG (test-only helper)."""
    svg = base64.b64decode(image_data_url.split(",", 1)[1]).decode("utf-8")
    plain = re.sub(r"<[^>]+>", "", svg)
    match = re.search(r"(\d+)([+-])(\d+)=?", plain)
    assert match, f"Could not parse CAPTCHA text: {plain!r}"
    left, op, right = int(match.group(1)), match.group(2), int(match.group(3))
    return str(left + right if op == "+" else left - right)


def captcha_payload(client) -> dict:
    res = client.get("/api/v1/auth/captcha")
    assert res.status_code == 200, res.text
    data = res.json()
    return {
        "captcha_token": data["captcha_token"],
        "captcha_answer": extract_captcha_answer(data["image_data_url"]),
    }


def login_payload(client, email: str, password: str) -> dict:
    payload = {"email": email, "password": password}
    payload.update(captcha_payload(client))
    return payload


def login_headers(client, email: str, password: str) -> dict:
    res = client.post("/api/v1/auth/login", json=login_payload(client, email, password))
    assert res.status_code == 200, f"Login failed for {email}: {res.status_code} {res.text}"
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture(autouse=True)
def fresh_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    rate_limiter.reset()
    yield


@pytest.fixture
def db(fresh_database):
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def seeded_db(db):
    assert seed_database(db) is True
    db.commit()
    return db


@pytest.fixture
def client():
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_TMP_DIR, ignore_errors=True)
