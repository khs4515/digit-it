"""Authentication tests: CAPTCHA, lockout, registration, token security, and session revocation."""
from datetime import datetime, timedelta, timezone
import jwt
import pytest

from app.config import settings
from app.models import User
from conftest import captcha_payload, login_headers, login_payload


def test_captcha_endpoint_returns_single_use_svg(client):
    res = client.get("/api/v1/auth/captcha")
    assert res.status_code == 200
    data = res.json()
    assert data["enabled"] is True
    assert data["image_data_url"].startswith("data:image/svg+xml;base64,")
    assert data["captcha_token"]
    assert data["expires_in_seconds"] == settings.CAPTCHA_TTL_SECONDS


def test_login_blocks_missing_wrong_and_reused_captcha(client, seeded_db):
    base = {"email": "aarav.sharma@gmail.com", "password": "Student@123"}

    res = client.post("/api/v1/auth/login", json=base)
    assert res.status_code == 400
    assert "CAPTCHA" in res.json()["detail"]

    payload = login_payload(client, base["email"], base["password"])
    wrong = dict(payload, captcha_answer="99999")
    res = client.post("/api/v1/auth/login", json=wrong)
    assert res.status_code == 400
    assert "Incorrect CAPTCHA" in res.json()["detail"]

    res = client.post("/api/v1/auth/login", json=payload)
    assert res.status_code == 200
    # Same token replayed must fail
    res = client.post("/api/v1/auth/login", json=payload)
    assert res.status_code == 400
    assert "already used" in res.json()["detail"]


def test_login_success_contains_secure_token_claims(client, seeded_db):
    res = client.post(
        "/api/v1/auth/login",
        json=login_payload(client, "aarav.sharma@gmail.com", "Student@123"),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == "student"
    assert "password" not in body["user"] and "password_hash" not in body["user"]

    claims = jwt.decode(
        body["access_token"],
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        issuer=settings.JWT_ISSUER,
        audience=settings.JWT_AUDIENCE,
    )
    assert claims["type"] == "access"
    assert claims["ver"] == 0
    assert claims["jti"]
    assert claims["sub"] == str(body["user"]["id"])
    assert claims["exp"] > claims["iat"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == "aarav.sharma@gmail.com"
    assert me.json()["is_locked"] is False


def test_login_role_must_match_selected_profile(client, seeded_db):
    # Student details with the Admin profile must fail.
    payload = login_payload(client, "aarav.sharma@gmail.com", "Student@123")
    payload["role"] = "admin"
    res = client.post("/api/v1/auth/login", json=payload)
    assert res.status_code == 401
    assert "role" in res.json()["detail"].lower()

    # Instructor details with the Student profile must fail.
    payload = login_payload(client, "anirudh@scholarpulse.edu", "Instructor@123")
    payload["role"] = "student"
    res = client.post("/api/v1/auth/login", json=payload)
    assert res.status_code == 401
    assert "role" in res.json()["detail"].lower()

    # Correct selected profile succeeds.
    payload = login_payload(client, "anirudh@scholarpulse.edu", "Instructor@123")
    payload["role"] = "instructor"
    res = client.post("/api/v1/auth/login", json=payload)
    assert res.status_code == 200
    assert res.json()["user"]["role"] == "instructor"
    assert res.json()["user"]["department"] == "Information Technology"


def test_invalid_credentials_return_generic_401(client, seeded_db):
    res = client.post(
        "/api/v1/auth/login",
        json=login_payload(client, "aarav.sharma@gmail.com", "WrongPass@123"),
    )
    assert res.status_code == 401
    assert res.json()["detail"] == "Invalid email or password"

    res = client.post(
        "/api/v1/auth/login",
        json=login_payload(client, "nobody@scholarpulse.edu", "WrongPass@123"),
    )
    assert res.status_code == 401
    assert res.json()["detail"] == "Invalid email or password"


def test_account_lockout_then_admin_unlock(client, seeded_db):
    for attempt in range(1, settings.MAX_FAILED_LOGIN_ATTEMPTS):
        res = client.post(
            "/api/v1/auth/login",
            json=login_payload(client, "aarav.sharma@gmail.com", "WrongPass@123"),
        )
        assert res.status_code == 401, f"attempt {attempt}"

    res = client.post(
        "/api/v1/auth/login",
        json=login_payload(client, "aarav.sharma@gmail.com", "WrongPass@123"),
    )
    assert res.status_code == 423
    assert "locked" in res.json()["detail"].lower()
    assert int(res.headers["Retry-After"]) > 0

    # Correct password is still blocked while the account is locked
    res = client.post(
        "/api/v1/auth/login",
        json=login_payload(client, "aarav.sharma@gmail.com", "Student@123"),
    )
    assert res.status_code == 423

    student = seeded_db.query(User).filter_by(email="aarav.sharma@gmail.com").first()
    seeded_db.refresh(student)
    assert student.is_locked is True
    assert student.failed_login_attempts == settings.MAX_FAILED_LOGIN_ATTEMPTS

    admin_headers = login_headers(client, "admin@scholarpulse.edu", "Admin@123")
    lock_res = client.get("/api/v1/admin/users?role=student", headers=admin_headers)
    assert lock_res.status_code == 200
    locked_row = next(u for u in lock_res.json() if u["id"] == student.id)
    assert locked_row["is_locked"] is True

    res = client.post(f"/api/v1/admin/users/{student.id}/unlock", headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["is_locked"] is False

    res = client.post(
        "/api/v1/auth/login",
        json=login_payload(client, "aarav.sharma@gmail.com", "Student@123"),
    )
    assert res.status_code == 200
    seeded_db.refresh(student)
    assert student.failed_login_attempts == 0
    assert student.locked_until is None


def test_lockout_expires_automatically(client, db):
    from app.seed import seed_database

    seed_database(db)
    db.commit()
    for _ in range(settings.MAX_FAILED_LOGIN_ATTEMPTS):
        client.post(
            "/api/v1/auth/login",
            json=login_payload(client, "aarav.sharma@gmail.com", "WrongPass@123"),
        )
    student = db.query(User).filter_by(email="aarav.sharma@gmail.com").first()
    db.refresh(student)
    assert student.locked_until is not None

    student.locked_until = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=1)
    db.commit()

    res = client.post(
        "/api/v1/auth/login",
        json=login_payload(client, "aarav.sharma@gmail.com", "Student@123"),
    )
    assert res.status_code == 200
    db.refresh(student)
    assert student.failed_login_attempts == 0
    assert student.locked_until is None


def test_deactivated_user_cannot_login_and_token_is_rejected(client, db):
    from app.seed import seed_database

    seed_database(db)
    db.commit()
    student_headers = login_headers(client, "aarav.sharma@gmail.com", "Student@123")
    admin_headers = login_headers(client, "admin@scholarpulse.edu", "Admin@123")
    student = db.query(User).filter_by(email="aarav.sharma@gmail.com").first()

    res = client.put(f"/api/v1/admin/users/{student.id}", json={"is_active": False}, headers=admin_headers)
    assert res.status_code == 200

    res = client.get("/api/v1/auth/me", headers=student_headers)
    assert res.status_code == 401
    res = client.post(
        "/api/v1/auth/login",
        json=login_payload(client, "aarav.sharma@gmail.com", "Student@123"),
    )
    assert res.status_code == 403


def test_register_enforces_captcha_password_policy_and_role(client):
    payload = {
        "full_name": "New Student",
        "email": "new.aarav.sharma@gmail.com",
        "password": "Strong@123",
        "department": "Computer Science",
        "roll_number": "cs99",
        "role": "admin",  # must be ignored; self-registration is always student
    }
    res = client.post("/api/v1/auth/register", json=payload)
    assert res.status_code == 400  # CAPTCHA required

    weak = dict(payload, password="weakpassword", **captcha_payload(client))
    res = client.post("/api/v1/auth/register", json=weak)
    assert res.status_code == 400
    assert "uppercase" in res.json()["detail"].lower()

    res = client.post("/api/v1/auth/register", json=dict(payload, **captcha_payload(client)))
    assert res.status_code == 201
    body = res.json()
    assert body["user"]["role"] == "student"
    assert body["user"]["email"] == "new.aarav.sharma@gmail.com"
    assert body["access_token"]

    dup = dict(payload, **captcha_payload(client))
    res = client.post("/api/v1/auth/register", json=dup)
    assert res.status_code == 409

    bad_schema = dict(payload, email="not-an-email", **captcha_payload(client))
    assert client.post("/api/v1/auth/register", json=bad_schema).status_code == 422
    short_schema = dict(payload, email="other@scholarpulse.edu", password="Ab@1")
    assert client.post("/api/v1/auth/register", json=short_schema).status_code == 422


def test_password_reset_revokes_existing_tokens(client, db):
    from app.seed import seed_database

    seed_database(db)
    db.commit()
    student = db.query(User).filter_by(email="aarav.sharma@gmail.com").first()
    old_headers = login_headers(client, "aarav.sharma@gmail.com", "Student@123")
    admin_headers = login_headers(client, "admin@scholarpulse.edu", "Admin@123")

    res = client.put(
        f"/api/v1/admin/users/{student.id}",
        json={"password": "NewStrong@123"},
        headers=admin_headers,
    )
    assert res.status_code == 200
    db.refresh(student)
    assert student.token_version == 1

    assert client.get("/api/v1/auth/me", headers=old_headers).status_code == 401

    res = client.post(
        "/api/v1/auth/login",
        json=login_payload(client, "aarav.sharma@gmail.com", "Student@123"),
    )
    assert res.status_code == 401
    new_headers = login_headers(client, "aarav.sharma@gmail.com", "NewStrong@123")
    assert client.get("/api/v1/auth/me", headers=new_headers).status_code == 200


def test_tampered_expired_and_wrong_claim_tokens_are_rejected(client, seeded_db):
    token = client.post(
        "/api/v1/auth/login",
        json=login_payload(client, "aarav.sharma@gmail.com", "Student@123"),
    ).json()["access_token"]
    student = seeded_db.query(User).filter_by(email="aarav.sharma@gmail.com").first()

    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token[:-2]}xx"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Basic {token}"}).status_code == 401

    now = datetime.now(timezone.utc)
    base_claims = {
        "sub": str(student.id),
        "role": "student",
        "email": student.email,
        "type": "access",
        "ver": 0,
        "jti": "test-jti",
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=5)).timestamp()),
    }

    def encode(claims):
        return jwt.encode(claims, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)

    cases = [
        {**base_claims, "exp": int((now - timedelta(minutes=1)).timestamp())},  # expired
        {**base_claims, "iss": "evil-issuer"},
        {**base_claims, "aud": "evil-audience"},
        {**base_claims, "type": "refresh"},
        {**base_claims, "ver": 99},
        {k: v for k, v in base_claims.items() if k != "iss"},  # missing required claim
        {k: v for k, v in base_claims.items() if k != "aud"},
    ]
    for claims in cases:
        res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {encode(claims)}"})
        assert res.status_code == 401, claims

    # Signed with a different secret
    forged = jwt.encode({**base_claims}, "another-secret-key-0123456789abcdefghij", algorithm="HS256")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
