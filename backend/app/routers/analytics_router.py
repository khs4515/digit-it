"""Analytics, Dashboards, Personalized Recommendations, Filtering, and CSV Reports."""
import csv
import io
from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.analytics_service import (
    get_course_topic_performance,
    get_student_topic_performance,
    sync_student_recommendations,
)
from app.auth import require_roles
from app.database import get_db
from app.logging_config import logger
from app.security import safe_csv_cell
from app.models import (
    Assessment,
    AssessmentAttempt,
    Course,
    Enrollment,
    LearningMaterial,
    LearningRecommendation,
    Question,
    User,
)

router = APIRouter(prefix="/api/v1/analytics", tags=["Analytics & Reports"])


@router.get("/student/dashboard")
def student_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["student"])),
):
    enrolled_rows = (
        db.query(Course)
        .join(Enrollment, Enrollment.course_id == Course.id)
        .filter(Enrollment.student_id == current_user.id)
        .all()
    )
    enrolled_ids = [c.id for c in enrolled_rows]

    available_assessments = (
        db.query(Assessment)
        .filter(Assessment.course_id.in_(enrolled_ids), Assessment.status == "published")
        .count()
        if enrolled_ids
        else 0
    )

    attempts = (
        db.query(AssessmentAttempt)
        .join(Assessment, Assessment.id == AssessmentAttempt.assessment_id)
        .filter(
            AssessmentAttempt.student_id == current_user.id,
            AssessmentAttempt.status.in_(["submitted", "auto_submitted"]),
        )
        .order_by(AssessmentAttempt.submitted_at.asc())
        .all()
    )

    released_attempts = [
        att for att in attempts if att.assessment and att.assessment.results_released
    ]
    avg_score = (
        round(sum(att.percentage for att in released_attempts) / len(released_attempts), 1)
        if released_attempts
        else 0.0
    )
    passed_count = sum(1 for att in released_attempts if att.passed)

    topic_perf = get_student_topic_performance(db, current_user.id)
    recs = sync_student_recommendations(db, current_user.id)

    score_trend = []
    for att in released_attempts[-8:]:
        score_trend.append({
            "label": att.assessment.title[:18] + ("…" if len(att.assessment.title) > 18 else ""),
            "full_title": att.assessment.title,
            "percentage": att.percentage,
            "date": att.submitted_at.strftime("%b %d") if att.submitted_at else "",
        })

    # Pending assessments the student hasn't submitted yet
    attempted_ids = {att.assessment_id for att in attempts}
    pending_list = []
    if enrolled_ids:
        pending_q = db.query(Assessment).filter(
            Assessment.course_id.in_(enrolled_ids),
            Assessment.status == "published",
        )
        if attempted_ids:
            pending_q = pending_q.filter(~Assessment.id.in_(attempted_ids))
        pending_qs = pending_q.order_by(Assessment.due_date.asc()).limit(5).all()
        for a in pending_qs:
            pending_list.append({
                "id": a.id,
                "title": a.title,
                "course_code": a.course.code if a.course else "",
                "course_title": a.course.title if a.course else "",
                "duration_minutes": a.duration_minutes,
                "total_marks": a.total_marks,
                "due_date": a.due_date,
            })

    formatted_recs = []
    for r in recs:
        formatted_recs.append({
            "id": r.id,
            "course_id": r.course_id,
            "course_code": r.course.code if r.course else "",
            "course_title": r.course.title if r.course else "",
            "topic": r.topic,
            "topic_score_pct": r.topic_score_pct,
            "priority": r.priority,
            "recommendation_text": r.recommendation_text,
            "recommended_material_id": r.recommended_material_id,
            "recommended_material_title": r.material.title if r.material else None,
            "recommended_material_type": r.material.material_type if r.material else None,
        })

    return {
        "kpis": {
            "enrolled_courses": len(enrolled_rows),
            "completed_assessments": len(attempts),
            "available_assessments": available_assessments,
            "pending_assessments": max(0, available_assessments - len(attempts)),
            "average_score": avg_score,
            "passed_count": passed_count,
            "weak_topics_count": len(formatted_recs),
        },
        "topic_performance": topic_perf,
        "score_trend": score_trend,
        "upcoming_assessments": pending_list,
        "recommendations": formatted_recs,
    }


@router.get("/student/recommendations")
def student_recommendations(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["student"])),
):
    recs = sync_student_recommendations(db, current_user.id)
    all_recs = (
        db.query(LearningRecommendation)
        .filter(LearningRecommendation.student_id == current_user.id)
        .order_by(LearningRecommendation.is_resolved.asc(), LearningRecommendation.topic_score_pct.asc())
        .all()
    )
    return [
        {
            "id": r.id,
            "course_id": r.course_id,
            "course_code": r.course.code if r.course else "",
            "course_title": r.course.title if r.course else "",
            "topic": r.topic,
            "topic_score_pct": r.topic_score_pct,
            "priority": r.priority,
            "recommendation_text": r.recommendation_text,
            "recommended_material_id": r.recommended_material_id,
            "recommended_material_title": r.material.title if r.material else None,
            "recommended_material_type": r.material.material_type if r.material else None,
            "recommended_material_excerpt": (r.material.content_text[:280] + "…") if (r.material and r.material.content_text and len(r.material.content_text) > 280) else (r.material.content_text if r.material else None),
            "is_resolved": r.is_resolved,
            "updated_at": r.updated_at,
        }
        for r in all_recs
    ]


@router.get("/instructor/dashboard")
def instructor_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["instructor", "admin"])),
):
    if current_user.role == "admin":
        courses = db.query(Course).all()
    else:
        courses = db.query(Course).filter(Course.instructor_id == current_user.id).all()
    course_ids = [c.id for c in courses]

    if not course_ids:
        return {
            "kpis": {
                "total_courses": 0,
                "total_students": 0,
                "total_assessments": 0,
                "pending_ai_reviews": 0,
                "total_submissions": 0,
                "average_score": 0.0,
                "pass_rate": 0.0,
                "at_risk_students": 0,
            },
            "topic_performance": [],
            "course_breakdown": [],
            "grade_distribution": [],
            "students_needing_support": [],
            "pending_questions": [],
        }

    total_students = (
        db.query(func.count(func.distinct(Enrollment.student_id)))
        .filter(Enrollment.course_id.in_(course_ids))
        .scalar()
        or 0
    )
    total_assessments = (
        db.query(Assessment).filter(Assessment.course_id.in_(course_ids)).count()
    )
    pending_ai_reviews = (
        db.query(Question)
        .filter(Question.course_id.in_(course_ids), Question.approval_status == "pending")
        .count()
    )

    submitted_attempts = (
        db.query(AssessmentAttempt)
        .join(Assessment, Assessment.id == AssessmentAttempt.assessment_id)
        .filter(
            Assessment.course_id.in_(course_ids),
            AssessmentAttempt.status.in_(["submitted", "auto_submitted"]),
        )
        .all()
    )
    total_subs = len(submitted_attempts)
    avg_score = round(sum(a.percentage for a in submitted_attempts) / total_subs, 1) if total_subs else 0.0
    pass_rate = round((sum(1 for a in submitted_attempts if a.passed) / total_subs) * 100.0, 1) if total_subs else 0.0

    # Grade distribution buckets calculated from actual attempts
    buckets = {"0-49%": 0, "50-69%": 0, "70-84%": 0, "85-100%": 0}
    for a in submitted_attempts:
        if a.percentage < 50:
            buckets["0-49%"] += 1
        elif a.percentage < 70:
            buckets["50-69%"] += 1
        elif a.percentage < 85:
            buckets["70-84%"] += 1
        else:
            buckets["85-100%"] += 1
    grade_distribution = [{"range": k, "count": v} for k, v in buckets.items()]

    # Course-level summary
    course_breakdown = []
    for c in courses:
        c_students = db.query(Enrollment).filter(Enrollment.course_id == c.id).count()
        c_subs = [a for a in submitted_attempts if a.assessment and a.assessment.course_id == c.id]
        c_avg = round(sum(a.percentage for a in c_subs) / len(c_subs), 1) if c_subs else 0.0
        course_breakdown.append({
            "course_id": c.id,
            "code": c.code,
            "title": c.title,
            "students": c_students,
            "submissions": len(c_subs),
            "average_score": c_avg,
        })

    # Topic performance across instructor's courses
    topic_perf = get_course_topic_performance(db, course_ids)

    # Students currently below 50% in at least one topic
    support_rows = (
        db.query(LearningRecommendation)
        .filter(
            LearningRecommendation.course_id.in_(course_ids),
            LearningRecommendation.is_resolved == False,  # noqa: E712
        )
        .order_by(LearningRecommendation.topic_score_pct.asc())
        .limit(10)
        .all()
    )
    students_needing_support = [
        {
            "student_id": r.student_id,
            "student_name": r.student.full_name if r.student else "",
            "roll_number": r.student.roll_number if r.student else None,
            "course_code": r.course.code if r.course else "",
            "topic": r.topic,
            "topic_score_pct": r.topic_score_pct,
            "priority": r.priority,
        }
        for r in support_rows
    ]
    unique_at_risk = len({r.student_id for r in support_rows})

    # Recent pending AI questions for quick review link
    pending_qs = (
        db.query(Question)
        .filter(Question.course_id.in_(course_ids), Question.approval_status == "pending")
        .order_by(Question.created_at.desc())
        .limit(5)
        .all()
    )
    pending_preview = [
        {
            "id": q.id,
            "assessment_id": q.assessment_id,
            "topic": q.topic,
            "difficulty": q.difficulty,
            "question_text": q.question_text[:100] + ("…" if len(q.question_text) > 100 else ""),
            "is_ai_generated": q.is_ai_generated,
        }
        for q in pending_qs
    ]

    return {
        "kpis": {
            "total_courses": len(courses),
            "total_students": total_students,
            "total_assessments": total_assessments,
            "pending_ai_reviews": pending_ai_reviews,
            "total_submissions": total_subs,
            "average_score": avg_score,
            "pass_rate": pass_rate,
            "at_risk_students": unique_at_risk,
        },
        "topic_performance": topic_perf,
        "course_breakdown": course_breakdown,
        "grade_distribution": grade_distribution,
        "students_needing_support": students_needing_support,
        "pending_questions": pending_preview,
    }


@router.get("/reports")
def performance_reports(
    course_id: Optional[int] = Query(None),
    assessment_id: Optional[int] = Query(None),
    passed: Optional[bool] = Query(None),
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["instructor", "admin"])),
):
    query = (
        db.query(AssessmentAttempt)
        .join(Assessment, Assessment.id == AssessmentAttempt.assessment_id)
        .join(Course, Course.id == Assessment.course_id)
        .join(User, User.id == AssessmentAttempt.student_id)
        .filter(AssessmentAttempt.status.in_(["submitted", "auto_submitted"]))
    )

    if current_user.role == "instructor":
        query = query.filter(Course.instructor_id == current_user.id)
    if course_id:
        query = query.filter(Course.id == course_id)
    if assessment_id:
        query = query.filter(Assessment.id == assessment_id)
    if passed is not None:
        query = query.filter(AssessmentAttempt.passed == passed)
    if search and search.strip():
        p = f"%{search.strip()[:100]}%"
        query = query.filter(
            or_(
                User.full_name.ilike(p),
                User.email.ilike(p),
                User.roll_number.ilike(p),
                Assessment.title.ilike(p),
                Course.code.ilike(p),
            )
        )

    rows = query.order_by(AssessmentAttempt.submitted_at.desc()).all()
    return [
        {
            "attempt_id": att.id,
            "student_id": att.student_id,
            "student_name": att.student.full_name if att.student else "",
            "student_email": att.student.email if att.student else "",
            "roll_number": att.student.roll_number if att.student else "",
            "course_id": att.assessment.course_id if att.assessment else None,
            "course_code": att.assessment.course.code if (att.assessment and att.assessment.course) else "",
            "course_title": att.assessment.course.title if (att.assessment and att.assessment.course) else "",
            "assessment_id": att.assessment_id,
            "assessment_title": att.assessment.title if att.assessment else "",
            "score": att.score,
            "total_marks": att.total_marks,
            "percentage": att.percentage,
            "passed": att.passed,
            "results_released": att.assessment.results_released if att.assessment else False,
            "status": att.status,
            "submitted_at": att.submitted_at,
        }
        for att in rows
    ]


@router.get("/reports/export-csv")
def export_reports_csv(
    course_id: Optional[int] = Query(None),
    assessment_id: Optional[int] = Query(None),
    passed: Optional[bool] = Query(None),
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(["instructor", "admin"])),
):
    data = performance_reports(
        course_id=course_id,
        assessment_id=assessment_id,
        passed=passed,
        search=search,
        db=db,
        current_user=current_user,
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([
        "Attempt ID", "Student Name", "Email", "Roll Number",
        "Course Code", "Course Title", "Assessment",
        "Score", "Total Marks", "Percentage (%)", "Passed", "Submission Type", "Submitted At (UTC)",
    ])
    for r in data:
        writer.writerow([
            r["attempt_id"],
            safe_csv_cell(r["student_name"]),
            safe_csv_cell(r["student_email"]),
            safe_csv_cell(r["roll_number"] or ""),
            safe_csv_cell(r["course_code"]),
            safe_csv_cell(r["course_title"]),
            safe_csv_cell(r["assessment_title"]),
            r["score"], r["total_marks"], r["percentage"],
            "Pass" if r["passed"] else "Fail",
            r["status"],
            r["submitted_at"].isoformat() if r["submitted_at"] else "",
        ])

    logger.info("Performance report exported rows=%s user_id=%s", len(data), current_user.id)
    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="scholarpulse_performance_report.csv"'},
    )
