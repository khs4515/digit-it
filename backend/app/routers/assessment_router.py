"""Assessment management, AI Question Generation, and Instructor Approval Gate."""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.ai_service import generate_mcq_questions, get_assessment_topics, get_subject_topics
from app.analytics_service import sync_student_recommendations
from app.auth import get_current_user, require_roles, verify_course_access
from app.database import get_db
from app.logging_config import logger
from app.models import (
    Assessment,
    AssessmentAttempt,
    Course,
    Enrollment,
    LearningMaterial,
    Question,
    User,
)
from app.schemas import (
    AIGenerateRequest,
    AssessmentCreate,
    AssessmentOut,
    AssessmentUpdate,
    QuestionCreate,
    QuestionOut,
    QuestionReviewRequest,
    QuestionUpdate,
)
from app.security import sanitize_text
from app.time_utils import utcnow

router = APIRouter(prefix="/api/v1/assessments", tags=["Assessments & AI Studio"])


def _recalc_assessment_total(db: Session, assessment: Assessment):
    approved_qs = (
        db.query(Question)
        .filter(Question.assessment_id == assessment.id, Question.approval_status == "approved")
        .all()
    )
    assessment.total_marks = round(sum(float(q.marks) for q in approved_qs), 2)
    db.commit()


def _serialize_assessment(db: Session, a: Assessment, viewer: User) -> AssessmentOut:
    qs = db.query(Question).filter(Question.assessment_id == a.id).all()
    approved_count = sum(1 for q in qs if q.approval_status == "approved")
    pending_count = sum(1 for q in qs if q.approval_status == "pending")
    rejected_count = sum(1 for q in qs if q.approval_status == "rejected")
    attempt_count = (
        db.query(AssessmentAttempt)
        .filter(
            AssessmentAttempt.assessment_id == a.id,
            AssessmentAttempt.status.in_(["submitted", "auto_submitted"]),
        )
        .count()
    )

    my_attempt_id = None
    my_attempt_status = None
    my_score_pct = None
    my_passed = None
    if viewer.role == "student":
        att = (
            db.query(AssessmentAttempt)
            .filter(AssessmentAttempt.assessment_id == a.id, AssessmentAttempt.student_id == viewer.id)
            .first()
        )
        if att:
            my_attempt_id = att.id
            my_attempt_status = att.status
            # Business rule: Hide score details until results are released
            if att.status in {"submitted", "auto_submitted"} and a.results_released:
                my_score_pct = att.percentage
                my_passed = att.passed

    return AssessmentOut(
        id=a.id,
        course_id=a.course_id,
        course_title=a.course.title if a.course else None,
        course_code=a.course.code if a.course else None,
        title=a.title,
        description=a.description,
        duration_minutes=a.duration_minutes,
        passing_percentage=a.passing_percentage,
        total_marks=a.total_marks,
        status=a.status,
        results_released=a.results_released,
        due_date=a.due_date,
        created_by=a.created_by,
        question_count=len(qs),
        approved_count=approved_count,
        pending_count=pending_count,
        rejected_count=rejected_count,
        attempt_count=attempt_count,
        my_attempt_id=my_attempt_id,
        my_attempt_status=my_attempt_status,
        my_score_pct=my_score_pct,
        my_passed=my_passed,
        created_at=a.created_at,
    )


@router.get("", response_model=List[AssessmentOut])
def list_assessments(
    course_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Assessment).join(Course, Course.id == Assessment.course_id)

    if current_user.role == "instructor":
        query = query.filter(Course.instructor_id == current_user.id)
    elif current_user.role == "student":
        enrolled_ids = [
            e.course_id
            for e in db.query(Enrollment.course_id).filter(Enrollment.student_id == current_user.id).all()
        ]
        if not enrolled_ids:
            return []
        query = query.filter(
            Assessment.course_id.in_(enrolled_ids),
            Assessment.status.in_(["published", "closed"]),
        )

    if course_id:
        verify_course_access(db, current_user, course_id)
        query = query.filter(Assessment.course_id == course_id)
    if status_filter and status_filter != "all":
        query = query.filter(Assessment.status == status_filter)
    if search and search.strip():
        p = f"%{search.strip()[:100]}%"
        query = query.filter(
            or_(
                Assessment.title.ilike(p),
                Assessment.description.ilike(p),
                Course.title.ilike(p),
                Course.code.ilike(p),
            )
        )

    return [_serialize_assessment(db, a, current_user) for a in query.order_by(Assessment.created_at.desc()).all()]


@router.post("", response_model=AssessmentOut, status_code=status.HTTP_201_CREATED)
def create_assessment(
    payload: AssessmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    verify_course_access(db, current_user, payload.course_id)
    a = Assessment(
        course_id=payload.course_id,
        title=sanitize_text(payload.title) or payload.title.strip(),
        description=sanitize_text(payload.description) if payload.description else None,
        duration_minutes=payload.duration_minutes,
        passing_percentage=payload.passing_percentage,
        due_date=payload.due_date,
        status="draft",
        results_released=False,
        created_by=current_user.id,
    )
    db.add(a)
    db.commit()
    db.refresh(a)
    logger.info("Assessment created assessment_id=%s course_id=%s by_user_id=%s", a.id, a.course_id, current_user.id)
    return _serialize_assessment(db, a, current_user)


@router.get("/ai-topics")
def list_ai_topics(
    assessment_id: Optional[int] = Query(None),
    course_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    """Topic focus options for the AI Question Studio.

    When assessment_id is given, topics are built from that target assessment
    (its title, description and existing questions). Otherwise they are built
    from the course subject.
    """
    if assessment_id is not None:
        a = db.query(Assessment).filter(Assessment.id == assessment_id).first()
        if not a:
            raise HTTPException(status_code=404, detail="Assessment not found")
        course = verify_course_access(db, current_user, a.course_id)
        existing_topics = [
            topic
            for (topic,) in db.query(Question.topic)
            .filter(Question.assessment_id == a.id)
            .distinct()
            .all()
        ]
        topics = get_assessment_topics(
            a.title,
            a.description,
            list(get_subject_topics(course.title, course.code)),
            existing_topics,
        )
        return {
            "assessment_id": a.id,
            "assessment": a.title,
            "course_id": course.id,
            "subject": course.title,
            "topics": topics,
        }

    if course_id is None:
        raise HTTPException(status_code=422, detail="assessment_id or course_id is required")
    course = verify_course_access(db, current_user, course_id)
    topics: List[str] = list(get_subject_topics(course.title, course.code))

    for (topic,) in db.query(LearningMaterial.topic).filter(LearningMaterial.course_id == course.id).distinct().all():
        if topic and topic not in topics:
            topics.append(topic)
    for (topic,) in db.query(Question.topic).filter(Question.course_id == course.id).distinct().all():
        if topic and topic not in topics:
            topics.append(topic)

    return {"course_id": course.id, "subject": course.title, "topics": topics}


@router.get("/{assessment_id}", response_model=AssessmentOut)
def get_assessment(
    assessment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    a = db.query(Assessment).filter(Assessment.id == assessment_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assessment not found")
    verify_course_access(db, current_user, a.course_id)
    if current_user.role == "student" and a.status == "draft":
        raise HTTPException(status_code=403, detail="This assessment has not been published yet")
    return _serialize_assessment(db, a, current_user)


@router.put("/{assessment_id}", response_model=AssessmentOut)
def update_assessment(
    assessment_id: int,
    payload: AssessmentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    a = db.query(Assessment).filter(Assessment.id == assessment_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assessment not found")
    verify_course_access(db, current_user, a.course_id)

    if payload.status == "published" and a.status != "published":
        _validate_publish_gate(db, a)

    if payload.title is not None:
        a.title = sanitize_text(payload.title) or payload.title.strip()
    if payload.description is not None:
        a.description = sanitize_text(payload.description)
    if payload.duration_minutes is not None:
        a.duration_minutes = payload.duration_minutes
    if payload.passing_percentage is not None:
        a.passing_percentage = payload.passing_percentage
    if payload.due_date is not None:
        a.due_date = payload.due_date
    if payload.status is not None:
        a.status = payload.status

    released_changed_to_true = False
    if payload.results_released is not None:
        if payload.results_released and not a.results_released:
            released_changed_to_true = True
        a.results_released = payload.results_released

    db.commit()
    db.refresh(a)

    # When results are released, recalculate <50% learning recommendations for all submitters
    logger.info(
        "Assessment updated assessment_id=%s status=%s results_released=%s by_user_id=%s",
        a.id,
        a.status,
        a.results_released,
        current_user.id,
    )

    if released_changed_to_true:
        submitters = (
            db.query(AssessmentAttempt.student_id)
            .filter(
                AssessmentAttempt.assessment_id == a.id,
                AssessmentAttempt.status.in_(["submitted", "auto_submitted"]),
            )
            .distinct()
            .all()
        )
        for (sid,) in submitters:
            sync_student_recommendations(db, sid)

    return _serialize_assessment(db, a, current_user)


def _validate_publish_gate(db: Session, assessment: Assessment):
    """Business Rule: AI-generated questions must be approved by the instructor before publishing."""
    questions = db.query(Question).filter(Question.assessment_id == assessment.id).all()
    approved = [q for q in questions if q.approval_status == "approved"]
    pending_ai = [q for q in questions if q.is_ai_generated and q.approval_status == "pending"]
    pending_any = [q for q in questions if q.approval_status == "pending"]

    if not approved:
        raise HTTPException(
            status_code=400,
            detail="Cannot publish: assessment must contain at least one approved question.",
        )
    if pending_ai:
        logger.warning(
            "Publish blocked assessment_id=%s pending_ai=%s", assessment.id, len(pending_ai)
        )
        raise HTTPException(
            status_code=400,
            detail=(
                f"Cannot publish: {len(pending_ai)} AI-generated question(s) are still pending review. "
                f"Approve or reject every AI-generated question before publishing."
            ),
        )
    if pending_any:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot publish: {len(pending_any)} question(s) are still awaiting approval.",
        )
    assessment.total_marks = round(sum(float(q.marks) for q in approved), 2)


@router.post("/{assessment_id}/publish", response_model=AssessmentOut)
def publish_assessment(
    assessment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    a = db.query(Assessment).filter(Assessment.id == assessment_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assessment not found")
    verify_course_access(db, current_user, a.course_id)
    _validate_publish_gate(db, a)
    a.status = "published"
    db.commit()
    db.refresh(a)
    logger.info("Assessment published assessment_id=%s by_user_id=%s", a.id, current_user.id)
    return _serialize_assessment(db, a, current_user)


@router.post("/{assessment_id}/toggle-release", response_model=AssessmentOut)
def toggle_results_release(
    assessment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    a = db.query(Assessment).filter(Assessment.id == assessment_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assessment not found")
    verify_course_access(db, current_user, a.course_id)
    a.results_released = not a.results_released
    db.commit()
    db.refresh(a)
    logger.info(
        "Assessment results_released toggled assessment_id=%s results_released=%s by_user_id=%s",
        a.id,
        a.results_released,
        current_user.id,
    )

    if a.results_released:
        submitters = (
            db.query(AssessmentAttempt.student_id)
            .filter(
                AssessmentAttempt.assessment_id == a.id,
                AssessmentAttempt.status.in_(["submitted", "auto_submitted"]),
            )
            .distinct()
            .all()
        )
        for (sid,) in submitters:
            sync_student_recommendations(db, sid)

    return _serialize_assessment(db, a, current_user)


@router.delete("/{assessment_id}")
def delete_assessment(
    assessment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    a = db.query(Assessment).filter(Assessment.id == assessment_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assessment not found")
    verify_course_access(db, current_user, a.course_id)
    title = a.title
    db.delete(a)
    db.commit()
    logger.info("Assessment deleted assessment_id=%s by_user_id=%s", assessment_id, current_user.id)
    return {"message": f"Assessment '{title}' deleted"}


# ---------- Questions & AI Generation ----------

@router.get("/{assessment_id}/questions", response_model=List[QuestionOut])
def list_questions(
    assessment_id: int,
    approval_status: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    """Instructor/Admin only: returns full questions including correct answers and AI review status."""
    a = db.query(Assessment).filter(Assessment.id == assessment_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assessment not found")
    verify_course_access(db, current_user, a.course_id)

    query = db.query(Question).filter(Question.assessment_id == assessment_id)
    if approval_status and approval_status != "all":
        query = query.filter(Question.approval_status == approval_status)
    return query.order_by(Question.created_at.desc()).all()


@router.post("/questions", response_model=QuestionOut, status_code=status.HTTP_201_CREATED)
def add_manual_question(
    payload: QuestionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    a = db.query(Assessment).filter(Assessment.id == payload.assessment_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assessment not found")
    course = verify_course_access(db, current_user, a.course_id)

    # Manual questions authored by instructor start approved
    topic = (payload.topic or "").strip()
    if not topic:
        subject_topics = get_subject_topics(course.title, course.code)
        topic = subject_topics[0] if subject_topics else course.title
    topic = sanitize_text(topic) or topic
    q = Question(
        assessment_id=a.id,
        course_id=a.course_id,
        material_id=payload.material_id,
        topic=topic,
        difficulty=payload.difficulty,
        question_text=payload.question_text.strip(),
        option_a=payload.option_a.strip(),
        option_b=payload.option_b.strip(),
        option_c=payload.option_c.strip(),
        option_d=payload.option_d.strip(),
        correct_option=payload.correct_option,
        explanation=payload.explanation.strip() if payload.explanation else None,
        marks=payload.marks,
        is_ai_generated=False,
        ai_source=None,
        approval_status="approved",
        reviewed_by=current_user.id,
        reviewed_at=utcnow(),
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    _recalc_assessment_total(db, a)
    logger.info("Manual question added question_id=%s assessment_id=%s by_user_id=%s", q.id, a.id, current_user.id)
    return q


@router.post("/ai-generate")
async def generate_ai_questions_endpoint(
    payload: AIGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    a = db.query(Assessment).filter(Assessment.id == payload.assessment_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assessment not found")
    course = verify_course_access(db, current_user, a.course_id)

    material_text = payload.custom_context or ""
    material_id = None
    if payload.material_id:
        material = (
            db.query(LearningMaterial)
            .filter(LearningMaterial.id == payload.material_id, LearningMaterial.course_id == course.id)
            .first()
        )
        if material:
            material_id = material.id
            material_parts = [material_text, material.content_text or "", material.description or ""]
            material_text = "\n".join(p for p in material_parts if p and p.strip())

    # The generative agent uses ONLY the selected subject of this course.
    # Topic focus is removed: always use the first subject topic.
    subject_topics = get_subject_topics(course.title, course.code)
    topic = subject_topics[0] if subject_topics else course.title

    existing_questions = [
        text
        for (text,) in db.query(Question.question_text)
        .filter(or_(Question.assessment_id == a.id, Question.course_id == course.id))
        .all()
        if text
    ]

    drafts, source_label = await generate_mcq_questions(
        topic=topic,
        difficulty=payload.difficulty,
        count=payload.count,
        course_title=course.title,
        material_text=material_text,
        existing_questions=existing_questions,
    )

    created: List[Question] = []
    for d in drafts:
        # Strict Business Rule: ALL AI-generated questions enter 'pending' state!
        q = Question(
            assessment_id=a.id,
            course_id=course.id,
            material_id=material_id,
            topic=topic,
            difficulty=d["difficulty"],
            question_text=d["question_text"],
            option_a=d["option_a"],
            option_b=d["option_b"],
            option_c=d["option_c"],
            option_d=d["option_d"],
            correct_option=d["correct_option"],
            explanation=d.get("explanation"),
            marks=payload.marks_per_question,
            is_ai_generated=True,
            ai_source=source_label,
            approval_status="pending",
            reviewed_by=None,
            reviewed_at=None,
        )
        db.add(q)
        created.append(q)

    db.commit()
    for q in created:
        db.refresh(q)
    logger.info(
        "AI questions generated assessment_id=%s count=%s source=%s difficulty=%s by_user_id=%s",
        a.id,
        len(created),
        source_label,
        payload.difficulty,
        current_user.id,
    )

    return {
        "source": source_label,
        "generated_count": len(created),
        "message": (
            f"Generated {len(created)} new, non-repeating draft question(s) for {course.title} using {source_label}. "
            "Review and approve each question before publishing the assessment."
        ),
        "questions": [QuestionOut.model_validate(q) for q in created],
    }


@router.put("/questions/{question_id}", response_model=QuestionOut)
def update_question(
    question_id: int,
    payload: QuestionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    q = db.query(Question).filter(Question.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")
    verify_course_access(db, current_user, q.course_id)

    for field in ("topic", "difficulty", "question_text", "option_a", "option_b", "option_c", "option_d", "correct_option", "explanation", "marks"):
        val = getattr(payload, field)
        if val is not None:
            setattr(q, field, val.strip() if isinstance(val, str) else val)

    if payload.approval_status is not None:
        q.approval_status = payload.approval_status
        q.reviewed_by = current_user.id
        q.reviewed_at = utcnow()

    db.commit()
    db.refresh(q)
    assessment = db.query(Assessment).filter(Assessment.id == q.assessment_id).first()
    if assessment:
        _recalc_assessment_total(db, assessment)
    return q


@router.patch("/questions/{question_id}/review", response_model=QuestionOut)
def review_question(
    question_id: int,
    payload: QuestionReviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    q = db.query(Question).filter(Question.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")
    verify_course_access(db, current_user, q.course_id)

    q.approval_status = payload.approval_status
    q.reviewed_by = current_user.id
    q.reviewed_at = utcnow()
    db.commit()
    db.refresh(q)

    assessment = db.query(Assessment).filter(Assessment.id == q.assessment_id).first()
    if assessment:
        _recalc_assessment_total(db, assessment)
    return q


@router.delete("/questions/{question_id}")
def delete_question(
    question_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    q = db.query(Question).filter(Question.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")
    verify_course_access(db, current_user, q.course_id)
    assessment = db.query(Assessment).filter(Assessment.id == q.assessment_id).first()
    db.delete(q)
    db.commit()
    if assessment:
        _recalc_assessment_total(db, assessment)
    return {"message": "Question deleted"}


@router.post("/{assessment_id}/approve-all-pending")
def approve_all_pending(
    assessment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["admin", "instructor"])),
):
    a = db.query(Assessment).filter(Assessment.id == assessment_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assessment not found")
    verify_course_access(db, current_user, a.course_id)

    pending = (
        db.query(Question)
        .filter(Question.assessment_id == assessment_id, Question.approval_status == "pending")
        .all()
    )
    now = utcnow()
    for q in pending:
        q.approval_status = "approved"
        q.reviewed_by = current_user.id
        q.reviewed_at = now
    db.commit()
    _recalc_assessment_total(db, a)
    logger.info(
        "AI pending questions approved assessment_id=%s count=%s by_user_id=%s",
        a.id,
        len(pending),
        current_user.id,
    )
    return {"message": f"Approved {len(pending)} pending question(s).", "approved_count": len(pending)}
