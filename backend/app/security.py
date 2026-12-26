"""Security utilities:
- Input sanitization (XSS tag stripping, safe URL check, CSV formula neutralization)
- Strong password policy validation
- Self-hosted signed SVG Math/Code CAPTCHA (no external API keys required!)
- Sliding-window per-IP rate limiter
- Safe file path containment helper
"""
import base64
import hashlib
import hmac
import html
import random
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Deque, Dict, Optional, Set, Tuple
from fastapi import HTTPException, status
from app.config import settings

# Existing departments, the roll number prefix for each one, and staff rules.
DEPARTMENT_PREFIXES = {
    "Computer Science": "cs",
    "Information Technology": "it",
    "Data Science": "ds",
}
ADMIN_DEPARTMENT = "Admin"
STAFF_ROLES = ("admin", "instructor")
STAFF_EMAIL_DOMAIN = "scholarpulse.edu"

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_PASSWORD_UPPER = re.compile(r"[A-Z]")
_PASSWORD_LOWER = re.compile(r"[a-z]")
_PASSWORD_DIGIT = re.compile(r"\d")
_PASSWORD_SPECIAL = re.compile(r"[!@#$%^&*()_+\-=\[\]{};':\"\\|,.<>/?`~]")


def sanitize_text(value: Optional[str], max_length: Optional[int] = None) -> Optional[str]:
    """Strip HTML tags and dangerous control chars while keeping clean academic text."""
    if value is None:
        return None
    cleaned = _CONTROL_CHARS_RE.sub("", value)
    cleaned = _HTML_TAG_RE.sub("", cleaned).strip()
    if max_length is not None:
        cleaned = cleaned[:max_length]
    return cleaned


def sanitize_url(url: Optional[str]) -> Optional[str]:
    """Allow only http/https external URLs to block javascript:/data: XSS vectors."""
    if url is None or not url.strip():
        return None
    cleaned = url.strip()
    lower = cleaned.lower()
    if not (lower.startswith("https://") or lower.startswith("http://")):
        raise ValueError("External URL must start with http:// or https://")
    return cleaned[:500]


def safe_csv_cell(value: object) -> str:
    """Neutralize CSV/Excel formula injection (OWASP recommendation)."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def validate_password_strength(password: str) -> str:
    """Enforce strong credential policy."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long")
    if len(password) > 128:
        raise ValueError("Password must not exceed 128 characters")
    if not _PASSWORD_UPPER.search(password):
        raise ValueError("Password must contain at least one uppercase letter")
    if not _PASSWORD_LOWER.search(password):
        raise ValueError("Password must contain at least one lowercase letter")
    if not _PASSWORD_DIGIT.search(password):
        raise ValueError("Password must contain at least one number")
    if not _PASSWORD_SPECIAL.search(password):
        raise ValueError("Password must contain at least one special character")
    return password


def ensure_safe_upload_path(upload_dir: str, stored_filename: str) -> Path:
    """Prevent directory traversal (../) when saving or serving uploaded files."""
    base = Path(upload_dir).resolve()
    target = (base / stored_filename).resolve()
    if base not in target.parents:
        raise HTTPException(status_code=400, detail="Invalid file path")
    return target


def enforce_password_policy(password: str) -> str:
    """Validate a new password and convert failures into HTTP 400 responses."""
    try:
        return validate_password_strength(password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


def enforce_staff_email_domain(role: str, email: str) -> None:
    """Instructor and Admin accounts must use the @scholarpulse.edu email domain."""
    if role in STAFF_ROLES and not email.strip().lower().endswith(f"@{STAFF_EMAIL_DOMAIN}"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{role.capitalize()} email must end with @{STAFF_EMAIL_DOMAIN}",
        )


def clean_external_url(url: Optional[str]) -> Optional[str]:
    """Validate an external URL and convert failures into HTTP 400 responses."""
    try:
        return sanitize_url(url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


# ============================================================================
# Self-Hosted Signed SVG CAPTCHA (zero third-party keys, single-use replay-safe)
# ============================================================================

class CaptchaManager:
    """Generates distorted inline SVG math challenges signed with HMAC-SHA256.

    Each challenge carries a unique nonce and expires after CAPTCHA_TTL_SECONDS.
    Successful verification consumes the nonce immediately so it cannot be replayed.
    """

    def __init__(self):
        self._used_nonces: Dict[str, float] = {}
        self._lock = threading.Lock()

    def _sign(self, payload: str) -> str:
        key = settings.JWT_SECRET_KEY.encode("utf-8")
        return hmac.new(key, payload.encode("utf-8"), hashlib.sha256).hexdigest()

    def _prune_expired(self, now: float):
        expired = [n for n, exp in self._used_nonces.items() if exp < now]
        for n in expired:
            self._used_nonces.pop(n, None)

    def _render_svg(self, text: str) -> str:
        rng = random.SystemRandom()
        noise_lines = []
        for _ in range(5):
            x1, y1 = rng.randint(0, 180), rng.randint(0, 52)
            x2, y2 = rng.randint(0, 180), rng.randint(0, 52)
            color = rng.choice(["#94a3b8", "#cbd5e1", "#60a5fa", "#a5b4fc"])
            noise_lines.append(
                f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="1.4" opacity="0.7"/>'
            )
        dots = [
            f'<circle cx="{rng.randint(5, 175)}" cy="{rng.randint(5, 47)}" r="1.4" fill="#64748b" opacity="0.45"/>'
            for _ in range(18)
        ]
        chars = []
        x = 18
        for ch in text:
            if ch == " ":
                x += 12
                continue
            rot = rng.randint(-14, 14)
            y = rng.randint(31, 38)
            color = rng.choice(["#0f2942", "#1d4ed8", "#1e3a8a", "#0f766e"])
            chars.append(
                f'<text x="{x}" y="{y}" font-family="monospace" font-size="22" font-weight="700" '
                f'fill="{color}" transform="rotate({rot} {x} {y})">{html.escape(ch)}</text>'
            )
            x += 20

        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="180" height="52" viewBox="0 0 180 52" '
            'style="background:#f1f5f9;border-radius:8px;user-select:none">'
            + "".join(noise_lines)
            + "".join(dots)
            + "".join(chars)
            + "</svg>"
        )
        encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
        return f"data:image/svg+xml;base64,{encoded}"

    def generate(self) -> Dict[str, object]:
        rng = random.SystemRandom()
        op = rng.choice(["+", "-"])
        if op == "+":
            a, b = rng.randint(10, 49), rng.randint(2, 19)
            answer = a + b
        else:
            a, b = rng.randint(18, 59), rng.randint(2, 17)
            answer = a - b

        challenge_text = f"{a} {op} {b} = ?"
        nonce = secrets.token_hex(12)
        exp = int(time.time()) + settings.CAPTCHA_TTL_SECONDS
        answer_hash = hashlib.sha256(f"{nonce}:{answer}".encode("utf-8")).hexdigest()
        payload = f"{nonce}.{exp}.{answer_hash}"
        sig = self._sign(payload)
        token = base64.urlsafe_b64encode(f"{payload}.{sig}".encode("utf-8")).decode("ascii")

        return {
            "captcha_token": token,
            "image_data_url": self._render_svg(challenge_text),
            "expires_in_seconds": settings.CAPTCHA_TTL_SECONDS,
        }

    def verify(self, captcha_token: str, captcha_answer: str) -> Tuple[bool, str]:
        if not captcha_token or not captcha_answer:
            return False, "CAPTCHA verification is required."

        try:
            decoded = base64.urlsafe_b64decode(captcha_token.encode("utf-8")).decode("utf-8")
            nonce, exp_str, answer_hash, sig = decoded.split(".")
            exp = int(exp_str)
        except Exception:
            return False, "Invalid CAPTCHA challenge. Please refresh and try again."

        payload = f"{nonce}.{exp_str}.{answer_hash}"
        expected_sig = self._sign(payload)
        if not hmac.compare_digest(sig, expected_sig):
            return False, "Invalid CAPTCHA signature. Please refresh and try again."

        now = time.time()
        if now > exp:
            return False, "CAPTCHA expired. Please refresh the challenge."

        with self._lock:
            self._prune_expired(now)
            if nonce in self._used_nonces:
                return False, "CAPTCHA already used. Please request a new challenge."

            candidate_hash = hashlib.sha256(
                f"{nonce}:{captcha_answer.strip()}".encode("utf-8")
            ).hexdigest()
            if not hmac.compare_digest(candidate_hash, answer_hash):
                return False, "Incorrect CAPTCHA answer. Please try again."

            # Consume nonce immediately to block replay attacks
            self._used_nonces[nonce] = exp
        return True, "ok"


captcha_manager = CaptchaManager()


# ============================================================================
# Sliding-Window Rate Limiter (protects auth & AI endpoints against abuse)
# ============================================================================

class RateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by scope + client IP."""

    def __init__(self):
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, max_requests: int, window_seconds: int):
        now = time.time()
        cutoff = now - window_seconds
        with self._lock:
            q = self._hits[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - q[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Too many requests. Please wait {retry_after} second(s) and try again.",
                    headers={"Retry-After": str(retry_after)},
                )
            q.append(now)

    def reset(self):
        with self._lock:
            self._hits.clear()


rate_limiter = RateLimiter()
