"""Authentication (bcrypt + JWT) and role-based access control dependencies."""
from datetime import datetime, timedelta, timezone
from typing import Callable, List
from uuid import uuid4
import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.logging_config import logger
from app.models import Course, Enrollment, User
from app.security import enforce_password_policy

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=settings.BCRYPT_ROUNDS)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: int, role: str, email: str, token_version: int = 0) -> str:
    """Issue a signed, short-lived access token with issuer, audience and version claims."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "email": email,
        "type": "access",
        "ver": int(token_version or 0),
        "jti": uuid4().hex,
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.JWT_ACCESS_EXPIRE_MINUTES)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token required",
        )
    token = credentials.credentials
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            issuer=settings.JWT_ISSUER,
            audience=settings.JWT_AUDIENCE,
            options={"require": ["exp", "iat", "sub", "iss", "aud"]},
        )
        if payload.get("type") != "access":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token")
        user_id = int(payload.get("sub"))
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token has expired")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token")

    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive or not found")
    # Guard against stale browser tokens that point at a different account after
    # a database reset (user IDs get reused when demo data is seeded again).
    token_email = str(payload.get("email") or "").strip().lower()
    if token_email and token_email != (user.email or "").strip().lower():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is no longer valid. Please sign in again.",
        )
    # Password resets bump token_version, which immediately revokes older sessions.
    if int(payload.get("ver", 0)) != int(user.token_version or 0):
        logger.warning("Rejected token with stale version for user_id=%s", user.id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is no longer valid. Please sign in again.",
        )
    return user


def require_roles(allowed_roles: List[str]) -> Callable:
    """FastAPI dependency enforcing role-based access control."""
    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            logger.warning(
                "Forbidden role access: user_id=%s role=%s required=%s",
                current_user.id,
                current_user.role,
                ",".join(allowed_roles),
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required role: {', '.join(allowed_roles)}",
            )
        return current_user
    return _checker


def verify_course_access(db: Session, user: User, course_id: int) -> Course:
    """Enforce Business Rule: Students can access ONLY their enrolled courses.
    Instructors can access courses they teach; Admins can access all courses.
    """
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")

    if user.role == "admin":
        return course

    if user.role == "instructor":
        if course.instructor_id != user.id:
            logger.warning("Instructor %s denied access to course_id=%s", user.id, course_id)
            raise HTTPException(status_code=403, detail="You do not teach this course")
        return course

    # Student role: strict enrollment verification
    enrollment = (
        db.query(Enrollment)
        .filter(Enrollment.course_id == course_id, Enrollment.student_id == user.id)
        .first()
    )
    if not enrollment:
        logger.warning("Student %s denied access to unenrolled course_id=%s", user.id, course_id)
        raise HTTPException(
            status_code=403,
            detail="Access denied: you are not enrolled in this course",
        )
    return course
