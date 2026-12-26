"""Authentication endpoints: CAPTCHA, login with lockout, registration, and profile."""
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.auth import create_access_token, get_current_user, hash_password, verify_password
from app.config import settings
from app.database import get_db
from app.logging_config import logger
from app.models import User
from app.schemas import CaptchaOut, DepartmentOut, LoginRequest, TokenResponse, UserOut, UserRegister
from app.security import (
    DEPARTMENT_PREFIXES,
    captcha_manager,
    enforce_password_policy,
    sanitize_text,
)
from app.time_utils import utcnow


def _next_roll_number(db: Session, department: str) -> str:
    """Return the next free roll number for a department, e.g. cs04."""
    prefix = DEPARTMENT_PREFIXES[department]
    rolls = db.query(User.roll_number).filter(User.roll_number.like(f"{prefix}%")).all()
    highest = 0
    for (roll,) in rolls:
        if not roll:
            continue
        suffix = roll.strip()[len(prefix):]
        if roll.strip().lower().startswith(prefix) and suffix.isdigit():
            highest = max(highest, int(suffix))
    return f"{prefix}{highest + 1:02d}"


router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


def _locked_message(retry_after_seconds: int) -> str:
    minutes = max(1, (retry_after_seconds + 59) // 60)
    return (
        f"Too many failed login attempts. This account is locked for "
        f"{minutes} minute(s). Please try again later."
    )


def _verify_captcha(token: str | None, answer: str | None) -> None:
    """Enforce CAPTCHA before credential checks when CAPTCHA is enabled."""
    if not settings.ENFORCE_CAPTCHA:
        return
    ok, message = captcha_manager.verify(token or "", answer or "")
    if not ok:
        logger.warning("CAPTCHA verification failed during authentication")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)


@router.get("/captcha", response_model=CaptchaOut, tags=["Authentication"])
def get_captcha():
    """Issue a single-use signed math CAPTCHA (no third-party service required)."""
    data = captcha_manager.generate()
    return CaptchaOut(**data, enabled=settings.ENFORCE_CAPTCHA)


@router.get("/departments", response_model=list[DepartmentOut], tags=["Authentication"])
def list_departments(db: Session = Depends(get_db)):
    """List the departments a student can select during sign up."""
    return [
        DepartmentOut(
            name=name,
            prefix=prefix,
            next_roll_number=_next_roll_number(db, name),
        )
        for name, prefix in DEPARTMENT_PREFIXES.items()
    ]


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    _verify_captcha(payload.captcha_token, payload.captcha_answer)

    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()

    if user and user.locked_until:
        if user.locked_until > utcnow():
            retry_after = max(1, int((user.locked_until - utcnow()).total_seconds()))
            logger.warning("Blocked login for locked user_id=%s", user.id)
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail=_locked_message(retry_after),
                headers={"Retry-After": str(retry_after)},
            )
        # Lockout window ended: allow a fresh set of attempts.
        user.failed_login_attempts = 0
        user.locked_until = None
        db.commit()

    if not user or not verify_password(payload.password, user.password_hash):
        if user:
            user.failed_login_attempts = int(user.failed_login_attempts or 0) + 1
            if user.failed_login_attempts >= settings.MAX_FAILED_LOGIN_ATTEMPTS:
                lock_seconds = settings.ACCOUNT_LOCKOUT_MINUTES * 60
                user.locked_until = utcnow() + timedelta(minutes=settings.ACCOUNT_LOCKOUT_MINUTES)
                db.commit()
                logger.warning(
                    "Account locked after %s failed login attempts: user_id=%s",
                    user.failed_login_attempts,
                    user.id,
                )
                raise HTTPException(
                    status_code=status.HTTP_423_LOCKED,
                    detail=_locked_message(lock_seconds),
                    headers={"Retry-After": str(lock_seconds)},
                )
            db.commit()
            logger.warning(
                "Failed login attempt for user_id=%s (%s/%s)",
                user.id,
                user.failed_login_attempts,
                settings.MAX_FAILED_LOGIN_ATTEMPTS,
            )
        else:
            logger.warning("Failed login attempt for an unknown account")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if payload.role and user.role != payload.role:
        logger.warning(
            "Login role mismatch for user_id=%s selected_role=%s actual_role=%s",
            user.id,
            payload.role,
            user.role,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Entered wrong details or the selected role is different for this account.",
        )

    if not user.is_active:
        logger.warning("Deactivated user attempted login: user_id=%s", user.id)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Contact an administrator.",
        )

    if user.failed_login_attempts or user.locked_until:
        user.failed_login_attempts = 0
        user.locked_until = None
        db.commit()

    logger.info("Login successful user_id=%s role=%s", user.id, user.role)
    token = create_access_token(
        user_id=user.id,
        role=user.role,
        email=user.email,
        token_version=user.token_version,
    )
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register_student(payload: UserRegister, db: Session = Depends(get_db)):
    """Public self-registration creates a Student account (Admin creates instructors/admins)."""
    _verify_captcha(payload.captcha_token, payload.captcha_answer)

    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )
    enforce_password_policy(payload.password)

    department = payload.department
    user = User(
        full_name=sanitize_text(payload.full_name) or payload.full_name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role="student",
        department=department,
        roll_number=_next_roll_number(db, department),
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("New student registered user_id=%s", user.id)

    token = create_access_token(
        user_id=user.id,
        role=user.role,
        email=user.email,
        token_version=user.token_version,
    )
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)
