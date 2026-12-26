"""Course, Enrollment, and Learning Material endpoints (with PDF/TXT extraction)."""
import os
import re
import uuid
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pypdf import PdfReader
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.auth import get_current_user, require_roles, verify_course_access
from app.config import settings
from app.database import get_db
from app.logging_config import logger
from app.models import Assessment, Course, Enrollment, LearningMaterial, User
from app.schemas import (
    CourseCreate,
    CourseOut,
    CourseUpdate,
    EnrollmentCreate,
    MaterialCreate,
    MaterialOut,
    UserOut,
)
from app.security import clean_external_url, ensure_safe_upload_path, sanitize_text

router = APIRouter(prefix="/api/v1/courses", tags=["Courses & Materials"])

DEPARTMENT_PREFIXES = {
    "CS": "Computer Science",
    "IT": "Information Technology",
    "DS": "Data Science",
}
PREFIX_BY_DEPARTMENT = {v: k for k, v in DEPARTMENT_PREFIXES.items()}


def _course_department(db: Session, course: Course) -> Optional[str]:
    """Resolve the department of a course from its code prefix or its instructor."""
    prefix = (course.code or "").strip().upper()[:2]
    if prefix in DEPARTMENT_PREFIXES:
        return DEPARTMENT_PREFIXES[prefix]
    instructor = db.query(User).filter(User.id == course.instructor_id).first()
    dept = (instructor.department or "").strip() if instructor else ""
    return dept if dept in PREFIX_BY_DEPARTMENT else None


def _check_code_matches_instructor(code: str, instructor: User) -> None:
    """Reject a known department code prefix that conflicts with the instructor department."""
    prefix = (code or "").strip().upper()[:2]
    dept = (instructor.department or "").strip()
    if prefix in DEPARTMENT_PREFIXES and dept in PREFIX_BY_DEPARTMENT and DEPARTMENT_PREFIXES[prefix] != dept:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Course code '{code}' belongs to {DEPARTMENT_PREFIXES[prefix]}, but the assigned "
                f"instructor is from {dept}. Match the course code to the instructor department."
            ),
        )


def _serialize_course(db: Session, course: Course) -> CourseOut:
    return CourseOut(
        id=course.id,
        code=course.code,
        title=course.title,
        description=course.description,
        category=course.category,
        semester=course.semester,
        instructor_id=course.instructor_id,
        instructor_name=course.instructor.full_name if course.instructor else None,
        is_active=course.is_active,
        student_count=db.query(Enrollment).filter(Enrollment.course_id == course.id).count(),
        material_count=db.query(LearningMaterial).filter(LearningMaterial.course_id == course.id).count(),
        assessment_count=db.query(Assessment).filter(Assessment.course_id == course.id).count(),
        created_at=course.created_at,
    )


def _serialize_material(m: LearningMaterial) -> MaterialOut:
    return MaterialOut(
        id=m.id,
        course_id=m.course_id,
        course_title=m.course.title if m.course else None,
        title=m.title,
        topic=m.topic,
        description=m.description,
        material_type=m.material_type,
        file_name=m.file_name,
        external_url=m.external_url,
        content_text=m.content_text,
        uploaded_by=m.uploaded_by,
        uploader_name=m.uploader.full_name if m.uploader else None,
        created_at=m.created_at,
    )


def _extract_file_text(file_path: Path, ext: str) -> str:
    try:
        if ext in {".txt", ".md"}:
            return file_path.read_text(encoding="utf-8", errors="ignore")[:25000]
        if ext == ".pdf":
            reader = PdfReader(str(file_path))
            chunks = []
            for page in reader.pages[:15]:
                text = page.extract_text() or ""
                if text.strip():
                    chunks.append(text.strip())
            return "\n\n".join(chunks)[:25000]
    except Exception:
        return ""
    return ""


@router.get("", response_model=List[CourseOut])
def list_courses(
    search: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Course)
    if current_user.role == "instructor":
        query = query.filter(Course.instructor_id == current_user.id)
    elif current_user.role == "student":
        # Strict Business Rule: Students see ONLY their enrolled courses
        enrolled_ids = [
            e.course_id
            for e in db.query(Enrollment.course_id).filter(Enrollment.student_id == current_user.id).all()
        ]
        if not enrolled_ids:
            return []
        query = query.filter(Course.id.in_(enrolled_ids))

    if category and category.lower() != "all":
        query = query.filter(Course.category == category)
    if search and search.strip():
        pattern = f"%{search.strip()[:100]}%"
        query = query.filter(
            or_(
                Course.title.ilike(pattern),
                Course.code.ilike(pattern),
                Course.description.ilike(pattern),
                Course.category.ilike(pattern),
            )
        )

    courses = query.order_by(Course.created_at.desc()).all()
    if current_user.role == "student":
        student_dept = (current_user.department or "").strip()
        if student_dept in PREFIX_BY_DEPARTMENT:
            courses = [
                c for c in courses
                if _course_department(db, c) in (None, student_dept)
            ]
    return [_serialize_course(db, c) for c in courses]


@router.post("", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
def create_course(
    payload: CourseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin"])),
):
    code = payload.code.strip().upper()
    if db.query(Course).filter(Course.code == code).first():
        raise HTTPException(status_code=409, detail=f"Course code '{code}' already exists")

    instructor = db.query(User).filter(User.id == payload.instructor_id, User.role == "instructor").first()
    if not instructor:
        raise HTTPException(status_code=400, detail="Assigned user must be a valid instructor")

    title = sanitize_text(payload.title) or payload.title.strip()
    if db.query(Course).filter(func.lower(Course.title) == title.lower()).first():
        raise HTTPException(status_code=409, detail="A subject with this title already exists")

    _check_code_matches_instructor(code, instructor)

    course = Course(
        code=code,
        title=title,
        description=sanitize_text(payload.description) if payload.description else None,
        category=(sanitize_text(payload.category) or "General") if payload.category else "General",
        semester=sanitize_text(payload.semester) if payload.semester else None,
        instructor_id=instructor.id,
        is_active=True,
    )
    db.add(course)
    db.commit()
    db.refresh(course)
    logger.info("Course created course_id=%s code=%s admin_id=%s", course.id, course.code, current_user.id)
    return _serialize_course(db, course)


@router.get("/{course_id}", response_model=CourseOut)
def get_course(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    course = verify_course_access(db, current_user, course_id)
    return _serialize_course(db, course)


@router.put("/{course_id}", response_model=CourseOut)
def update_course(
    course_id: int,
    payload: CourseUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin"])),
):
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")

    if payload.code is not None:
        new_code = payload.code.strip().upper()
        if db.query(Course).filter(Course.code == new_code, Course.id != course_id).first():
            raise HTTPException(status_code=409, detail="Course code already exists")
        course.code = new_code
    if payload.title is not None:
        new_title = sanitize_text(payload.title) or payload.title.strip()
        duplicate = (
            db.query(Course)
            .filter(func.lower(Course.title) == new_title.lower(), Course.id != course_id)
            .first()
        )
        if duplicate:
            raise HTTPException(status_code=409, detail="A subject with this title already exists")
        course.title = new_title
    if payload.description is not None:
        course.description = sanitize_text(payload.description)
    if payload.category is not None:
        course.category = sanitize_text(payload.category) or "General"
    if payload.semester is not None:
        course.semester = sanitize_text(payload.semester)
    if payload.is_active is not None:
        course.is_active = payload.is_active
    if payload.instructor_id is not None:
        instructor = db.query(User).filter(User.id == payload.instructor_id, User.role == "instructor").first()
        if not instructor:
            raise HTTPException(status_code=400, detail="Assigned user must be an instructor")
        course.instructor_id = instructor.id

    final_instructor = db.query(User).filter(User.id == course.instructor_id).first()
    if final_instructor:
        try:
            _check_code_matches_instructor(course.code, final_instructor)
        except HTTPException:
            db.rollback()
            raise

    db.commit()
    db.refresh(course)
    logger.info("Course updated course_id=%s admin_id=%s", course.id, current_user.id)
    return _serialize_course(db, course)


@router.delete("/{course_id}")
def delete_course(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin"])),
):
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    code = course.code
    db.delete(course)
    db.commit()
    logger.info("Course deleted course_id=%s code=%s admin_id=%s", course_id, code, current_user.id)
    return {"message": f"Course {code} deleted successfully"}


# ---------- Enrollments ----------

@router.get("/{course_id}/students", response_model=List[UserOut])
def list_enrolled_students(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    verify_course_access(db, current_user, course_id)
    students = (
        db.query(User)
        .join(Enrollment, Enrollment.student_id == User.id)
        .filter(Enrollment.course_id == course_id)
        .order_by(User.full_name.asc())
        .all()
    )
    return students


@router.post("/{course_id}/enroll", status_code=status.HTTP_201_CREATED)
def enroll_student(
    course_id: int,
    payload: EnrollmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    verify_course_access(db, current_user, course_id)
    student = db.query(User).filter(User.id == payload.student_id, User.role == "student").first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    course = db.query(Course).filter(Course.id == course_id).first()
    course_dept = _course_department(db, course) if course else None
    student_dept = (student.department or "").strip()
    if course_dept and student_dept in PREFIX_BY_DEPARTMENT and student_dept != course_dept:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Cannot enroll a {student_dept} student in a {course_dept} course. "
                "Students can only enroll in subjects of their own department."
            ),
        )

    exists = (
        db.query(Enrollment)
        .filter(Enrollment.course_id == course_id, Enrollment.student_id == student.id)
        .first()
    )
    if exists:
        raise HTTPException(status_code=409, detail="Student is already enrolled in this course")

    db.add(Enrollment(course_id=course_id, student_id=student.id))
    db.commit()
    logger.info("Student enrolled course_id=%s student_id=%s by_user_id=%s", course_id, student.id, current_user.id)
    return {"message": f"{student.full_name} enrolled successfully"}


@router.delete("/{course_id}/enroll/{student_id}")
def unenroll_student(
    course_id: int,
    student_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    verify_course_access(db, current_user, course_id)
    enrollment = (
        db.query(Enrollment)
        .filter(Enrollment.course_id == course_id, Enrollment.student_id == student_id)
        .first()
    )
    if not enrollment:
        raise HTTPException(status_code=404, detail="Enrollment not found")
    db.delete(enrollment)
    db.commit()
    logger.info("Student unenrolled course_id=%s student_id=%s by_user_id=%s", course_id, student_id, current_user.id)
    return {"message": "Student removed from course"}


# ---------- Learning Materials ----------

@router.get("/{course_id}/materials", response_model=List[MaterialOut])
def list_materials(
    course_id: int,
    topic: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    verify_course_access(db, current_user, course_id)
    query = db.query(LearningMaterial).filter(LearningMaterial.course_id == course_id)
    if topic and topic.lower() != "all":
        query = query.filter(LearningMaterial.topic == topic)
    if search and search.strip():
        p = f"%{search.strip()[:100]}%"
        query = query.filter(
            or_(
                LearningMaterial.title.ilike(p),
                LearningMaterial.topic.ilike(p),
                LearningMaterial.description.ilike(p),
            )
        )
    return [_serialize_material(m) for m in query.order_by(LearningMaterial.created_at.desc()).all()]


@router.post("/{course_id}/materials", response_model=MaterialOut, status_code=status.HTTP_201_CREATED)
def create_text_material(
    course_id: int,
    payload: MaterialCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    verify_course_access(db, current_user, course_id)
    material = LearningMaterial(
        course_id=course_id,
        title=sanitize_text(payload.title) or payload.title.strip(),
        topic=sanitize_text(payload.topic) or payload.topic.strip(),
        description=sanitize_text(payload.description) if payload.description else None,
        material_type=payload.material_type,
        external_url=clean_external_url(payload.external_url),
        content_text=payload.content_text.strip() if payload.content_text else None,
        uploaded_by=current_user.id,
    )
    db.add(material)
    db.commit()
    db.refresh(material)
    logger.info("Material created material_id=%s course_id=%s by_user_id=%s", material.id, course_id, current_user.id)
    return _serialize_material(material)


@router.post("/{course_id}/materials/upload", response_model=MaterialOut, status_code=status.HTTP_201_CREATED)
async def upload_material_file(
    course_id: int,
    title: str = Form(...),
    topic: str = Form(...),
    description: Optional[str] = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    verify_course_access(db, current_user, course_id)
    original_name = os.path.basename(file.filename or "document.txt")
    ext = Path(original_name).suffix.lower()
    if ext not in {".pdf", ".txt", ".md"}:
        raise HTTPException(
            status_code=400,
            detail="Only PDF (.pdf), Text (.txt), and Markdown (.md) files are supported for extraction.",
        )

    max_bytes = 10 * 1024 * 1024
    chunks = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(status_code=400, detail="File size exceeds 10 MB limit")
        chunks.append(chunk)
    content = b"".join(chunks)

    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", original_name)
    stored_name = f"{uuid.uuid4().hex[:10]}_{safe_name}"
    dest = ensure_safe_upload_path(settings.UPLOAD_DIR, stored_name)
    dest.write_bytes(content)

    extracted_text = _extract_file_text(dest, ext)
    mat_type = "pdf" if ext == ".pdf" else "text"

    material = LearningMaterial(
        course_id=course_id,
        title=sanitize_text(title) or title.strip(),
        topic=sanitize_text(topic) or topic.strip(),
        description=sanitize_text(description) if description else None,
        material_type=mat_type,
        file_path=str(dest),
        file_name=original_name,
        content_text=extracted_text or None,
        uploaded_by=current_user.id,
    )
    db.add(material)
    db.commit()
    db.refresh(material)
    logger.info("Material uploaded material_id=%s course_id=%s type=%s by_user_id=%s", material.id, course_id, mat_type, current_user.id)
    return _serialize_material(material)


@router.get("/materials/{material_id}/download")
def download_material_file(
    material_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    material = db.query(LearningMaterial).filter(LearningMaterial.id == material_id).first()
    if not material:
        raise HTTPException(status_code=404, detail="Learning material not found")
    verify_course_access(db, current_user, material.course_id)
    if not material.file_path or not Path(material.file_path).exists():
        raise HTTPException(status_code=404, detail="No downloadable file attached to this material")
    return FileResponse(
        path=material.file_path,
        filename=material.file_name or Path(material.file_path).name,
    )


@router.delete("/materials/{material_id}")
def delete_material(
    material_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    material = db.query(LearningMaterial).filter(LearningMaterial.id == material_id).first()
    if not material:
        raise HTTPException(status_code=404, detail="Learning material not found")
    verify_course_access(db, current_user, material.course_id)
    if material.file_path and Path(material.file_path).exists():
        try:
            Path(material.file_path).unlink()
        except Exception:
            pass
    db.delete(material)
    db.commit()
    logger.info("Material deleted material_id=%s by_user_id=%s", material_id, current_user.id)
    return {"message": "Learning material deleted"}
