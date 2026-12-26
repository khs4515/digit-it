"""Student Assessment Attempts:
- Persistent server-synced countdown timer across page refreshes (expires_at)
- Autosaved answers preserved on refresh
- Duplicate submission prevention (409 Conflict + DB UNIQUE constraint)
- Automatic grading & result generation
- Hidden correct answers & explanations until instructor releases results
- Automatic <50% topic recommendation generation upon grading
"""
from datetime import timedelta
from typing import Dict, List
import json
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.ai_service import evaluate_attempt
from app.analytics_service import sync_student_recommendations
from app.auth import get_current_user, require_roles, verify_course_access
from app.database import get_db
from app.logging_config import logger
from app.models import (
    Assessment,
    AssessmentAttempt,
    AttemptAnswer,
    AttemptEvaluation,
    Course,
    Question,
    User,
)
from app.schemas import AnswerSaveRequest, AttemptSessionOut, StudentQuestionOut, SubmitAttemptRequest
from app.time_utils import utcnow

router = APIRouter(prefix="/api/v1/attempts", tags=["Assessment Attempts & Results"])


def _grade_and_finalize(db: Session, attempt: AssessmentAttempt, assessment: Assessment, auto: bool = False):
    """Automatically grade an attempt from persisted answers and trigger recommendation sync."""
    approved_qs = (
        db.query(Question)
        .filter(Question.assessment_id == assessment.id, Question.approval_status == "approved")
        .all()
    )
    existing_answers = {
        ans.question_id: ans
        for ans in db.query(AttemptAnswer).filter(AttemptAnswer.attempt_id == attempt.id).all()
    }

    total_marks = 0.0
    earned_marks = 0.0

    for q in approved_qs:
        total_marks += float(q.marks)
        ans = existing_answers.get(q.id)
        if not ans:
            ans = AttemptAnswer(
                attempt_id=attempt.id,
                question_id=q.id,
                selected_option=None,
                is_correct=False,
                marks_awarded=0.0,
            )
            db.add(ans)
        else:
            is_right = (ans.selected_option is not None) and (ans.selected_option == q.correct_option)
            ans.is_correct = is_right
            ans.marks_awarded = float(q.marks) if is_right else 0.0
            earned_marks += ans.marks_awarded

    pct = round((earned_marks / total_marks) * 100.0, 1) if total_marks > 0 else 0.0
    attempt.total_marks = round(total_marks, 2)
    attempt.score = round(earned_marks, 2)
    attempt.percentage = pct
    attempt.passed = pct >= assessment.passing_percentage
    attempt.status = "auto_submitted" if auto else "submitted"
    attempt.submitted_at = utcnow()
    db.commit()
    db.refresh(attempt)
    logger.info(
        "Attempt graded attempt_id=%s assessment_id=%s student_id=%s status=%s percentage=%s",
        attempt.id,
        assessment.id,
        attempt.student_id,
        attempt.status,
        attempt.percentage,
    )

    if assessment.results_released:
        sync_student_recommendations(db, attempt.student_id)


def _build_session_response(db: Session, attempt: AssessmentAttempt, assessment: Assessment) -> AttemptSessionOut:
    now = utcnow()
    remaining = max(0, int((attempt.expires_at - now).total_seconds()))
    approved_qs = (
        db.query(Question)
        .filter(Question.assessment_id == assessment.id, Question.approval_status == "approved")
        .order_by(Question.id.asc())
        .all()
    )
    saved_map = {
        ans.question_id: ans.selected_option
        for ans in db.query(AttemptAnswer).filter(AttemptAnswer.attempt_id == attempt.id).all()
    }
    course = db.query(Course).filter(Course.id == assessment.course_id).first()

    # Strict Business Rule: NEVER expose correct_option or explanation in student session payload
    sanitized = [
        StudentQuestionOut(
            id=q.id,
            topic=q.topic,
            difficulty=q.difficulty,
            question_text=q.question_text,
            option_a=q.option_a,
            option_b=q.option_b,
            option_c=q.option_c,
            option_d=q.option_d,
            marks=q.marks,
            selected_option=saved_map.get(q.id),
        )
        for q in approved_qs
    ]

    return AttemptSessionOut(
        attempt_id=attempt.id,
        assessment_id=assessment.id,
        assessment_title=assessment.title,
        course_title=course.title if course else "",
        course_code=course.code if course else "",
        duration_minutes=assessment.duration_minutes,
        passing_percentage=assessment.passing_percentage,
        status=attempt.status,
        started_at=attempt.started_at,
        expires_at=attempt.expires_at,
        server_now=now,
        remaining_seconds=remaining,
        total_marks=round(sum(float(q.marks) for q in approved_qs), 2),
        questions=sanitized,
        results_released=assessment.results_released,
    )


@router.post("/start/{assessment_id}", response_model=AttemptSessionOut)
def start_or_resume_attempt(
    assessment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["student"])),
):
    assessment = db.query(Assessment).filter(Assessment.id == assessment_id).first()
    if not assessment:
        raise HTTPException(status_code=404, detail="Assessment not found")
    verify_course_access(db, current_user, assessment.course_id)

    if assessment.status != "published":
        raise HTTPException(status_code=400, detail="This assessment is not open for attempts")

    existing = (
        db.query(AssessmentAttempt)
        .filter(
            AssessmentAttempt.assessment_id == assessment_id,
            AssessmentAttempt.student_id == current_user.id,
        )
        .first()
    )

    if existing:
        if existing.status in {"submitted", "auto_submitted"}:
            logger.warning(
                "Duplicate attempt blocked assessment_id=%s student_id=%s",
                assessment_id,
                current_user.id,
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You have already submitted this assessment. Duplicate attempts are not allowed.",
            )
        # Check if server timer expired while browser was closed/refreshed
        if utcnow() >= existing.expires_at:
            _grade_and_finalize(db, existing, assessment, auto=True)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Assessment time expired and your saved answers were automatically submitted.",
            )
        return _build_session_response(db, existing, assessment)

    # Create a brand new attempt with authoritative server expiration time
    now = utcnow()
    expires = now + timedelta(minutes=assessment.duration_minutes)
    approved_qs = (
        db.query(Question)
        .filter(Question.assessment_id == assessment_id, Question.approval_status == "approved")
        .all()
    )
    if not approved_qs:
        raise HTTPException(status_code=400, detail="This assessment currently has no approved questions")

    attempt = AssessmentAttempt(
        assessment_id=assessment.id,
        student_id=current_user.id,
        status="in_progress",
        started_at=now,
        expires_at=expires,
        total_marks=round(sum(float(q.marks) for q in approved_qs), 2),
    )
    db.add(attempt)
    try:
        db.commit()
    except IntegrityError:
        # Concurrent start requests (for example React StrictMode double effects
        # or a double click) race on the UNIQUE(assessment_id, student_id) key.
        # Resolve by resuming the attempt that won the race instead of failing.
        db.rollback()
        existing = (
            db.query(AssessmentAttempt)
            .filter(
                AssessmentAttempt.assessment_id == assessment_id,
                AssessmentAttempt.student_id == current_user.id,
            )
            .first()
        )
        if not existing:
            raise HTTPException(status_code=409, detail="Could not start this attempt. Please try again.")
        if existing.status in {"submitted", "auto_submitted"}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You have already submitted this assessment. Duplicate attempts are not allowed.",
            )
        if utcnow() >= existing.expires_at:
            _grade_and_finalize(db, existing, assessment, auto=True)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Assessment time expired and your saved answers were automatically submitted.",
            )
        return _build_session_response(db, existing, assessment)
    db.refresh(attempt)
    return _build_session_response(db, attempt, assessment)


@router.get("/{attempt_id}/session", response_model=AttemptSessionOut)
def get_attempt_session(
    attempt_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["student"])),
):
    attempt = db.query(AssessmentAttempt).filter(AssessmentAttempt.id == attempt_id).first()
    if not attempt or attempt.student_id != current_user.id:
        raise HTTPException(status_code=404, detail="Attempt not found")
    assessment = db.query(Assessment).filter(Assessment.id == attempt.assessment_id).first()
    verify_course_access(db, current_user, assessment.course_id)

    if attempt.status == "in_progress" and utcnow() >= attempt.expires_at:
        _grade_and_finalize(db, attempt, assessment, auto=True)

    return _build_session_response(db, attempt, assessment)


@router.post("/{attempt_id}/answer")
def save_draft_answer(
    attempt_id: int,
    payload: AnswerSaveRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["student"])),
):
    attempt = db.query(AssessmentAttempt).filter(AssessmentAttempt.id == attempt_id).first()
    if not attempt or attempt.student_id != current_user.id:
        raise HTTPException(status_code=404, detail="Attempt not found")

    if attempt.status != "in_progress":
        raise HTTPException(status_code=409, detail="Attempt has already been submitted")

    assessment = db.query(Assessment).filter(Assessment.id == attempt.assessment_id).first()
    if utcnow() >= attempt.expires_at:
        _grade_and_finalize(db, attempt, assessment, auto=True)
        raise HTTPException(status_code=409, detail="Time expired; assessment was auto-submitted")

    question = (
        db.query(Question)
        .filter(
            Question.id == payload.question_id,
            Question.assessment_id == assessment.id,
            Question.approval_status == "approved",
        )
        .first()
    )
    if not question:
        raise HTTPException(status_code=404, detail="Question not part of this assessment")

    ans = (
        db.query(AttemptAnswer)
        .filter(AttemptAnswer.attempt_id == attempt.id, AttemptAnswer.question_id == question.id)
        .first()
    )
    if ans:
        ans.selected_option = payload.selected_option
    else:
        db.add(AttemptAnswer(
            attempt_id=attempt.id,
            question_id=question.id,
            selected_option=payload.selected_option,
        ))
    db.commit()
    remaining = max(0, int((attempt.expires_at - utcnow()).total_seconds()))
    return {"saved": True, "remaining_seconds": remaining}


@router.post("/{attempt_id}/submit")
def submit_attempt(
    attempt_id: int,
    payload: SubmitAttemptRequest = SubmitAttemptRequest(),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["student"])),
):
    attempt = db.query(AssessmentAttempt).filter(AssessmentAttempt.id == attempt_id).first()
    if not attempt or attempt.student_id != current_user.id:
        raise HTTPException(status_code=404, detail="Attempt not found")

    # Strict Business Rule: Prevent duplicate submissions
    if attempt.status in {"submitted", "auto_submitted"}:
        logger.warning(
            "Duplicate submission blocked attempt_id=%s student_id=%s", attempt.id, current_user.id
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate submission blocked: this assessment has already been submitted.",
        )

    assessment = db.query(Assessment).filter(Assessment.id == attempt.assessment_id).first()
    is_late = utcnow() >= attempt.expires_at

    # Persist any final batch of answers sent during submit
    if payload and payload.answers and not is_late:
        for item in payload.answers:
            q_exists = (
                db.query(Question.id)
                .filter(
                    Question.id == item.question_id,
                    Question.assessment_id == assessment.id,
                    Question.approval_status == "approved",
                )
                .first()
            )
            if not q_exists:
                continue
            ans = (
                db.query(AttemptAnswer)
                .filter(AttemptAnswer.attempt_id == attempt.id, AttemptAnswer.question_id == item.question_id)
                .first()
            )
            if ans:
                ans.selected_option = item.selected_option
            else:
                db.add(AttemptAnswer(
                    attempt_id=attempt.id,
                    question_id=item.question_id,
                    selected_option=item.selected_option,
                ))
        db.commit()

    _grade_and_finalize(db, attempt, assessment, auto=is_late)
    return {
        "attempt_id": attempt.id,
        "status": attempt.status,
        "results_released": assessment.results_released,
        "message": (
            "Assessment submitted and graded successfully."
            if assessment.results_released
            else "Assessment submitted successfully. Correct answers and detailed results will appear once your instructor releases them."
        ),
    }


@router.get("/my")
def list_my_attempts(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["student"])),
):
    attempts = (
        db.query(AssessmentAttempt)
        .filter(AssessmentAttempt.student_id == current_user.id)
        .order_by(AssessmentAttempt.started_at.desc())
        .all()
    )
    output = []
    for att in attempts:
        a = db.query(Assessment).filter(Assessment.id == att.assessment_id).first()
        c = db.query(Course).filter(Course.id == a.course_id).first() if a else None
        released = bool(a.results_released) if a else False
        output.append({
            "attempt_id": att.id,
            "assessment_id": att.assessment_id,
            "assessment_title": a.title if a else "",
            "course_id": c.id if c else None,
            "course_code": c.code if c else "",
            "course_title": c.title if c else "",
            "status": att.status,
            "started_at": att.started_at,
            "submitted_at": att.submitted_at,
            "results_released": released,
            # Business Rule: hide score/pass status until released
            "score": att.score if released else None,
            "total_marks": att.total_marks if released else None,
            "percentage": att.percentage if released else None,
            "passed": att.passed if released else None,
        })
    return output


@router.get("/{attempt_id}/result")
def get_attempt_result(
    attempt_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    attempt = db.query(AssessmentAttempt).filter(AssessmentAttempt.id == attempt_id).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="Attempt not found")

    assessment = db.query(Assessment).filter(Assessment.id == attempt.assessment_id).first()
    course = db.query(Course).filter(Course.id == assessment.course_id).first()
    student = db.query(User).filter(User.id == attempt.student_id).first()

    # Access enforcement
    if current_user.role == "student":
        if attempt.student_id != current_user.id:
            raise HTTPException(status_code=403, detail="You can only view your own assessment results")
    elif current_user.role == "instructor":
        verify_course_access(db, current_user, course.id)

    # Business Rule: Correct answers remain strictly hidden for students until results are released
    show_answers = (current_user.role in {"admin", "instructor"}) or bool(assessment.results_released)

    if not show_answers:
        return {
            "attempt_id": attempt.id,
            "assessment_id": assessment.id,
            "assessment_title": assessment.title,
            "course_code": course.code,
            "course_title": course.title,
            "student_name": student.full_name,
            "status": attempt.status,
            "submitted_at": attempt.submitted_at,
            "results_released": False,
            "message": "Your submission is recorded safely. Scores, topic breakdown, and correct answers remain hidden until your instructor releases results.",
            "topic_breakdown": [],
            "questions": [],
            "ai_evaluation": None,
        }

    approved_qs = (
        db.query(Question)
        .filter(Question.assessment_id == assessment.id, Question.approval_status == "approved")
        .order_by(Question.id.asc())
        .all()
    )
    answer_map = {
        ans.question_id: ans
        for ans in db.query(AttemptAnswer).filter(AttemptAnswer.attempt_id == attempt.id).all()
    }

    topic_stats: Dict[str, Dict[str, float]] = {}
    question_review: List[dict] = []

    for q in approved_qs:
        ans = answer_map.get(q.id)
        selected = ans.selected_option if ans else None
        is_correct = bool(ans.is_correct) if ans else False
        awarded = float(ans.marks_awarded) if ans else 0.0

        t = topic_stats.setdefault(q.topic, {"earned": 0.0, "possible": 0.0, "correct": 0, "total": 0})
        t["earned"] += awarded
        t["possible"] += float(q.marks)
        t["total"] += 1
        if is_correct:
            t["correct"] += 1

        question_review.append({
            "question_id": q.id,
            "topic": q.topic,
            "difficulty": q.difficulty,
            "question_text": q.question_text,
            "option_a": q.option_a,
            "option_b": q.option_b,
            "option_c": q.option_c,
            "option_d": q.option_d,
            "selected_option": selected,
            "correct_option": q.correct_option,
            "is_correct": is_correct,
            "marks": q.marks,
            "marks_awarded": awarded,
            "explanation": q.explanation,
        })

    topic_breakdown = []
    for topic_name, st in topic_stats.items():
        pct = round((st["earned"] / st["possible"]) * 100.0, 1) if st["possible"] > 0 else 0.0
        topic_breakdown.append({
            "topic": topic_name,
            "earned_marks": round(st["earned"], 2),
            "possible_marks": round(st["possible"], 2),
            "correct_count": st["correct"],
            "total_count": st["total"],
            "percentage": pct,
            "needs_recommendation": pct < 50.0,
        })
    topic_breakdown.sort(key=lambda x: x["percentage"])

    # Generative AI evaluation agent: create once per attempt and reuse it.
    evaluation = (
        db.query(AttemptEvaluation)
        .filter(AttemptEvaluation.attempt_id == attempt.id)
        .first()
    )
    if not evaluation:
        agent_output = evaluate_attempt(
            assessment_title=assessment.title,
            course_title=course.title,
            student_name=student.full_name,
            percentage=attempt.percentage,
            passed=bool(attempt.passed),
            passing_percentage=assessment.passing_percentage,
            topic_breakdown=topic_breakdown,
            question_review=question_review,
        )
        evaluation = AttemptEvaluation(
            attempt_id=attempt.id,
            summary=agent_output["summary"],
            strengths=json.dumps(agent_output.get("strengths", [])),
            focus_areas=json.dumps(agent_output.get("focus_areas", [])),
            study_plan=json.dumps(agent_output.get("study_plan", [])),
            question_feedback=json.dumps(agent_output.get("question_feedback", [])),
            ai_source=agent_output.get("ai_source"),
        )
        db.add(evaluation)
        db.commit()
        db.refresh(evaluation)

    ai_evaluation = {
        "summary": evaluation.summary,
        "strengths": json.loads(evaluation.strengths or "[]"),
        "focus_areas": json.loads(evaluation.focus_areas or "[]"),
        "study_plan": json.loads(evaluation.study_plan or "[]"),
        "question_feedback": json.loads(evaluation.question_feedback or "[]"),
        "ai_source": evaluation.ai_source,
    }

    return {
        "attempt_id": attempt.id,
        "assessment_id": assessment.id,
        "assessment_title": assessment.title,
        "course_id": course.id,
        "course_code": course.code,
        "course_title": course.title,
        "student_name": student.full_name,
        "status": attempt.status,
        "started_at": attempt.started_at,
        "submitted_at": attempt.submitted_at,
        "results_released": bool(assessment.results_released),
        "score": attempt.score,
        "total_marks": attempt.total_marks,
        "percentage": attempt.percentage,
        "passing_percentage": assessment.passing_percentage,
        "passed": attempt.passed,
        "topic_breakdown": topic_breakdown,
        "questions": question_review,
        "ai_evaluation": ai_evaluation,
    }
