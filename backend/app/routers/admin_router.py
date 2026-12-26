"""Admin endpoints: manage users, lockouts, courses overview, and system log monitoring."""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.auth import hash_password, require_roles
from app.database import get_db
from app.logging_config import get_log_stats, logger, purge_old_logs, read_recent_logs
from app.models import Assessment, AssessmentAttempt, Course, LearningMaterial, User
from app.routers.auth_router import _next_roll_number
from app.schemas import UserCreate, UserOut, UserUpdate
from app.security import (
    ADMIN_DEPARTMENT,
    DEPARTMENT_PREFIXES,
    STAFF_EMAIL_DOMAIN,
    enforce_password_policy,
    enforce_staff_email_domain,
    sanitize_text,
)

router = APIRouter(prefix="/api/v1/admin", tags=["Admin Management"])
admin_only = require_roles(["admin"])


@router.get("/users", response_model=List[UserOut])
def list_users(
    role: Optional[str] = Query(None),
    search: Optional[str] = Query(None, max_length=100),
    is_active: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(admin_only),
):
    query = db.query(User)
    if role and role in {"admin", "instructor", "student"}:
        query = query.filter(User.role == role)
    if is_active is not None:
        query = query.filter(User.is_active == is_active)
    if search and search.strip():
        pattern = f"%{search.strip()[:100]}%"
        query = query.filter(
            or_(
                User.full_name.ilike(pattern),
                User.email.ilike(pattern),
                User.department.ilike(pattern),
                User.roll_number.ilike(pattern),
            )
        )
    return query.order_by(User.created_at.desc()).all()


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(admin_only),
):
    role = payload.role
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email is already registered")
    enforce_staff_email_domain(role, email)
    enforce_password_policy(payload.password)

    # Admin belongs to the Admin department only. Instructors and students
    # select one of the existing departments.
    department = sanitize_text(payload.department) if payload.department else None
    if role == "admin":
        department = ADMIN_DEPARTMENT
    elif department not in DEPARTMENT_PREFIXES:
        raise HTTPException(status_code=400, detail="Select an existing department")

    # Only students have a roll number. Staff accounts never get one.
    roll_number = None
    if role == "student":
        roll_number = (
            sanitize_text(payload.roll_number)
            if payload.roll_number
            else _next_roll_number(db, department)
        )

    user = User(
        full_name=sanitize_text(payload.full_name) or payload.full_name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role=role,
        department=department,
        roll_number=roll_number,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("Admin created user user_id=%s role=%s admin_id=%s", user.id, user.role, current_user.id)
    return user


@router.put("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(admin_only),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if payload.email is not None:
        new_email = payload.email.strip().lower()
        existing = db.query(User).filter(User.email == new_email, User.id != user_id).first()
        if existing:
            raise HTTPException(status_code=409, detail="Another user already uses this email")
        user.email = new_email

    if payload.full_name is not None:
        user.full_name = sanitize_text(payload.full_name) or payload.full_name.strip()
    if payload.role is not None:
        if user.id == current_user.id and payload.role != "admin":
            raise HTTPException(status_code=400, detail="You cannot remove your own admin role")
        user.role = payload.role

    # Instructor and Admin accounts keep the @scholarpulse.edu domain.
    enforce_staff_email_domain(user.role, user.email)

    if user.role == "admin":
        user.department = ADMIN_DEPARTMENT
        user.roll_number = None
    else:
        if payload.department is not None:
            department = sanitize_text(payload.department)
            if department not in DEPARTMENT_PREFIXES:
                raise HTTPException(status_code=400, detail="Select an existing department")
            user.department = department
        if user.role == "instructor":
            user.roll_number = None
        elif payload.roll_number is not None:
            user.roll_number = sanitize_text(payload.roll_number)
    if payload.is_active is not None:
        if user.id == current_user.id and not payload.is_active:
            raise HTTPException(status_code=400, detail="You cannot deactivate your own account")
        user.is_active = payload.is_active
    if payload.password:
        enforce_password_policy(payload.password)
        user.password_hash = hash_password(payload.password)
        # Revoke every existing session for this user and clear any lockout.
        user.token_version = int(user.token_version or 0) + 1
        user.failed_login_attempts = 0
        user.locked_until = None
        logger.info("Admin reset password for user_id=%s admin_id=%s", user.id, current_user.id)

    db.commit()
    db.refresh(user)
    logger.info("Admin updated user_id=%s admin_id=%s", user.id, current_user.id)
    return user


@router.post("/users/{user_id}/unlock", response_model=UserOut)
def unlock_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(admin_only),
):
    """Clear failed login counters and any active account lockout."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.failed_login_attempts = 0
    user.locked_until = None
    db.commit()
    db.refresh(user)
    logger.info("Admin unlocked user_id=%s admin_id=%s", user.id, current_user.id)
    return user


@router.delete("/users/{user_id}", status_code=status.HTTP_200_OK)
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(admin_only),
):
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Prevent deleting an instructor who still owns courses
    if user.role == "instructor":
        course_count = db.query(Course).filter(Course.instructor_id == user.id).count()
        if course_count > 0:
            raise HTTPException(
                status_code=400,
                detail=f"Reassign this instructor's {course_count} course(s) before deleting the account.",
            )

    db.delete(user)
    db.commit()
    logger.info("Admin deleted user_id=%s admin_id=%s", user_id, current_user.id)
    return {"message": f"User {user.full_name} deleted successfully"}


@router.get("/overview")
def admin_overview(db: Session = Depends(get_db), _: User = Depends(admin_only)):
    total_students = db.query(User).filter(User.role == "student").count()
    total_instructors = db.query(User).filter(User.role == "instructor").count()
    total_courses = db.query(Course).count()
    total_materials = db.query(LearningMaterial).count()
    total_assessments = db.query(Assessment).count()
    total_attempts = (
        db.query(AssessmentAttempt)
        .filter(AssessmentAttempt.status.in_(["submitted", "auto_submitted"]))
        .count()
    )
    avg_score = (
        db.query(func.avg(AssessmentAttempt.percentage))
        .filter(AssessmentAttempt.status.in_(["submitted", "auto_submitted"]))
        .scalar()
    )
    passed_count = (
        db.query(AssessmentAttempt)
        .filter(
            AssessmentAttempt.status.in_(["submitted", "auto_submitted"]),
            AssessmentAttempt.passed == True,  # noqa: E712
        )
        .count()
    )
    return {
        "total_students": total_students,
        "total_instructors": total_instructors,
        "total_courses": total_courses,
        "total_materials": total_materials,
        "total_assessments": total_assessments,
        "total_attempts": total_attempts,
        "average_score": round(float(avg_score or 0.0), 1),
        "pass_rate": round((passed_count / total_attempts) * 100.0, 1) if total_attempts > 0 else 0.0,
    }


@router.get("/system/logs")
def system_logs(
    level: Optional[str] = Query(None, max_length=20),
    limit: int = Query(100, ge=1, le=500),
    search: Optional[str] = Query(None, max_length=100),
    _: User = Depends(admin_only),
):
    """Admin-only monitoring view of recent application log entries."""
    return {"entries": read_recent_logs(level=level, limit=limit, search=search)}


@router.get("/system/logs/stats")
def system_log_stats(_: User = Depends(admin_only)):
    return get_log_stats()


@router.post("/system/logs/purge")
def system_logs_purge(current_user: User = Depends(admin_only)):
    result = purge_old_logs()
    logger.info("Manual log purge executed deleted_files=%s admin_id=%s", result["deleted_files"], current_user.id)
    return result
