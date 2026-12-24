"""Security utility tests: password policy, sanitization, CAPTCHA, rate limit, logging, and purge."""
import logging
import os
import time
from pathlib import Path

import pytest
from fastapi import HTTPException

from app import logging_config
from app.auth import hash_password, verify_password
from app.config import settings
from app.logging_config import mask_sensitive
from app.security import (
    CaptchaManager,
    RateLimiter,
    clean_external_url,
    enforce_password_policy,
    ensure_safe_upload_path,
    safe_csv_cell,
    sanitize_text,
    sanitize_url,
    validate_password_strength,
)
from conftest import login_headers


# ---------- Password security ----------

@pytest.mark.parametrize("password", ["Strong@123", "A1b2C3d4!", "VeryLongPass#2026"])
def test_strong_passwords_pass_policy(password):
    assert validate_password_strength(password) == password
    assert enforce_password_policy(password) == password


@pytest.mark.parametrize(
    "password,message",
    [
        ("Ab@1234", "at least 8"),
        ("lowercase@123", "uppercase"),
        ("UPPERCASE@123", "lowercase"),
        ("NoDigits@abc", "number"),
        ("NoSpecial1234", "special"),
        ("A@" + "a1" * 70, "must not exceed 128"),
    ],
)
def test_weak_passwords_are_rejected(password, message):
    with pytest.raises(ValueError, match=message):
        validate_password_strength(password)
    with pytest.raises(HTTPException) as exc:
        enforce_password_policy(password)
    assert exc.value.status_code == 400


def test_bcrypt_hash_is_salted_and_verifiable():
    first = hash_password("Strong@123")
    second = hash_password("Strong@123")
    assert first != second  # unique salt
    assert first.startswith("$2")
    assert "Strong@123" not in first
    assert verify_password("Strong@123", first) is True
    assert verify_password("Wrong@123", first) is False
    assert verify_password("Strong@123", "not-a-hash") is False


# ---------- Input validation & sanitization ----------

def test_sanitize_text_strips_tags_and_control_chars():
    dirty = "<script>alert('xss')</script>  Clean\x00 title\x07  "
    cleaned = sanitize_text(dirty)
    assert "<" not in cleaned and "script" not in cleaned.lower()
    assert "\x00" not in cleaned and "\x07" not in cleaned
    assert "Clean title" in cleaned
    assert sanitize_text(None) is None
    assert sanitize_text("abcdef", max_length=3) == "abc"


def test_url_sanitization_blocks_active_content():
    assert sanitize_url("https://example.com/notes?x=1") == "https://example.com/notes?x=1"
    assert sanitize_url("http://example.com") == "http://example.com"
    assert sanitize_url("   ") is None
    for bad in [
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "ftp://example.com/file",
        "vbscript:msgbox(1)",
    ]:
        with pytest.raises(ValueError):
            sanitize_url(bad)
        with pytest.raises(HTTPException) as exc:
            clean_external_url(bad)
        assert exc.value.status_code == 400


def test_csv_formula_injection_is_neutralized():
    assert safe_csv_cell("=1+1") == "'=1+1"
    assert safe_csv_cell("+SUM(A1:A2)") == "'+SUM(A1:A2)"
    assert safe_csv_cell("-10") == "'-10"
    assert safe_csv_cell("@cmd") == "'@cmd"
    assert safe_csv_cell("\t=cmd") == "'\t=cmd"
    assert safe_csv_cell("Normal Name") == "Normal Name"
    assert safe_csv_cell(None) == ""


def test_upload_path_containment_blocks_traversal(tmp_path):
    safe = ensure_safe_upload_path(str(tmp_path), "abc_notes.pdf")
    assert tmp_path.resolve() in safe.parents
    with pytest.raises(HTTPException) as exc:
        ensure_safe_upload_path(str(tmp_path), "../../outside.txt")
    assert exc.value.status_code == 400


# ---------- CAPTCHA ----------

def test_captcha_rejects_wrong_answer_tampering_expiry_and_replay():
    manager = CaptchaManager()
    data = manager.generate()
    token = data["captcha_token"]
    assert manager.verify(token, "")[0] is False
    assert manager.verify("not-base64", "5")[0] is False

    # Corrupt signature
    tampered = token[:-4] + "AAAA"
    with pytest.MonkeyPatch.context() as mp:
        # Learn the real answer from a fresh challenge by brute-forcing small ranges (10..70)
        ok = False
        for candidate in range(-10, 80):
            success, _ = manager.verify(token, str(candidate))
            if success:
                ok = True
                break
        assert ok is True
    # Replay after success must fail
    assert manager.verify(token, str(candidate))[1].startswith("CAPTCHA already used")
    assert manager.verify(tampered, "1")[0] is False


def test_captcha_expiry(monkeypatch):
    manager = CaptchaManager()
    monkeypatch.setattr(settings, "CAPTCHA_TTL_SECONDS", -5)
    data = manager.generate()
    ok, msg = manager.verify(data["captcha_token"], "5")
    assert ok is False
    assert "expired" in msg.lower()


# ---------- Rate limiting ----------

def test_rate_limiter_sliding_window_and_reset():
    limiter = RateLimiter()
    limiter.check("auth:1.2.3.4", 2, 60)
    limiter.check("auth:1.2.3.4", 2, 60)
    with pytest.raises(HTTPException) as exc:
        limiter.check("auth:1.2.3.4", 2, 60)
    assert exc.value.status_code == 429
    assert int(exc.value.headers["Retry-After"]) >= 1
    # Other keys are independent
    limiter.check("auth:5.6.7.8", 2, 60)
    limiter.reset()
    limiter.check("auth:1.2.3.4", 2, 60)


def test_login_rate_limit_middleware_returns_429(client, seeded_db, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_PER_MIN", 2)
    from conftest import login_payload

    for _ in range(2):
        res = client.post(
            "/api/v1/auth/login",
            json=login_payload(client, "2311cs040001@scholarpulse.edu", "Wrong@123"),
        )
        assert res.status_code == 401
    res = client.post(
        "/api/v1/auth/login",
        json=login_payload(client, "2311cs040001@scholarpulse.edu", "Student@123"),
    )
    assert res.status_code == 429
    assert int(res.headers["Retry-After"]) >= 1
    assert res.headers["X-Content-Type-Options"] == "nosniff"


# ---------- Logging, masking and auto-purge ----------

def test_mask_sensitive_redacts_credentials():
    text = "login password=Secret123 token: abc.def secret=shh authorization=Bearer xyz api_key=AIza123"
    masked = mask_sensitive(text)
    for secret in ["Secret123", "abc.def", "shh", "Bearer", "AIza123"]:
        assert secret not in masked
    assert "[REDACTED]" in masked


def test_safe_formatter_redacts_log_record():
    record = logging.LogRecord(
        "scholarpulse", logging.ERROR, __file__, 1, "failed password=MySecret1 token=tok123", (), None
    )
    formatted = logging_config.SafeFormatter("%(levelname)s %(message)s").format(record)
    assert "MySecret1" not in formatted and "tok123" not in formatted
    assert "[REDACTED]" in formatted


def test_purge_old_logs_deletes_only_expired_files(tmp_path):
    old_file = tmp_path / "app.log.2020-01-01"
    old_file.write_text("old", encoding="utf-8")
    keep_file = tmp_path / "app.log"
    keep_file.write_text("current", encoding="utf-8")
    other_file = tmp_path / "notes.txt"
    other_file.write_text("ignore", encoding="utf-8")

    old_time = time.time() - (30 * 86400)
    os.utime(old_file, (old_time, old_time))
    os.utime(other_file, (old_time, old_time))

    result = logging_config.purge_old_logs(retention_days=7, log_dir=tmp_path)
    assert result["deleted_files"] == 1
    assert not old_file.exists()
    assert keep_file.exists()
    assert other_file.exists()  # non-log files are never touched


def test_log_stats_and_recent_logs(tmp_path, monkeypatch):
    sample = tmp_path / "app.log"
    sample.write_text(
        "2026-01-01T00:00:00Z | INFO    | scholarpulse | Login successful user_id=1 role=admin\n"
        "2026-01-01T00:00:01Z | WARNING | scholarpulse | Failed login user_id=2\n"
        "2026-01-01T00:00:02Z | ERROR   | scholarpulse | Database unavailable\n",
        encoding="utf-8",
    )
    error_sample = tmp_path / "error.log"
    error_sample.write_text(
        "2026-01-01T00:00:02Z | ERROR   | scholarpulse | Database unavailable\n", encoding="utf-8"
    )
    monkeypatch.setattr(logging_config, "LOG_DIR", tmp_path)
    monkeypatch.setattr(logging_config, "APP_LOG_FILE", sample)
    monkeypatch.setattr(logging_config, "ERROR_LOG_FILE", error_sample)

    stats = logging_config.get_log_stats()
    assert stats["retention_days"] == settings.LOG_RETENTION_DAYS
    assert stats["file_count"] == 2
    assert stats["total_size_bytes"] > 0

    warnings = logging_config.read_recent_logs(level="WARNING", limit=10)
    assert len(warnings) == 1 and "Failed login" in warnings[0]["message"]
    errors = logging_config.read_recent_logs(level="ERROR", limit=10)
    assert len(errors) == 1 and "Database unavailable" in errors[0]["message"]
    searched = logging_config.read_recent_logs(search="login", limit=10)
    assert len(searched) == 2
    latest = logging_config.read_recent_logs(limit=2)
    assert latest[0]["level"] == "ERROR"  # newest first


def test_application_logs_auth_events_without_secrets(client, seeded_db):
    login_headers(client, "admin@scholarpulse.edu", "Admin@123")
    log_text = logging_config.APP_LOG_FILE.read_text(encoding="utf-8", errors="replace")
    assert "Login successful" in log_text
    assert "Admin@123" not in log_text
    assert "Student@123" not in log_text


def test_admin_log_monitoring_endpoints_and_access_control(client, seeded_db):
    admin_headers = login_headers(client, "admin@scholarpulse.edu", "Admin@123")
    student_headers = login_headers(client, "2311cs040001@scholarpulse.edu", "Student@123")

    assert client.get("/api/v1/admin/system/logs", headers=student_headers).status_code == 403
    assert client.get("/api/v1/admin/system/logs/stats", headers=student_headers).status_code == 403
    assert client.post("/api/v1/admin/system/logs/purge", json={}, headers=student_headers).status_code == 403

    res = client.get("/api/v1/admin/system/logs?level=INFO&limit=50", headers=admin_headers)
    assert res.status_code == 200
    entries = res.json()["entries"]
    assert any("Login successful" in entry["message"] for entry in entries)

    res = client.get("/api/v1/admin/system/logs/stats", headers=admin_headers)
    assert res.status_code == 200
    stats = res.json()
    assert stats["retention_days"] == settings.LOG_RETENTION_DAYS
    assert stats["file_count"] >= 2

    res = client.post("/api/v1/admin/system/logs/purge", json={}, headers=admin_headers)
    assert res.status_code == 200
    assert res.json()["deleted_files"] >= 0
    assert "retention_days" in res.json()
