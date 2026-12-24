"""Analytics & Personalized Recommendation Engine calculated 100% from real DB records.

Implements Business Rules:
- All performance metrics are aggregated directly from SQL records.
- Students scoring below 50% in any topic receive targeted learning recommendations
  linked to matching course learning materials.
"""
from typing import Any, Dict, List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.time_utils import utcnow
from app.models import (
    Assessment,
    AssessmentAttempt,
    AttemptAnswer,
    Course,
    Enrollment,
    LearningMaterial,
    LearningRecommendation,
    Question,
    User,
)


def sync_student_recommendations(db: Session, student_id: int) -> List[LearningRecommendation]:
    """Recalculate topic scores from graded, released attempts and upsert recommendations
    for every topic where student score < 50%. Marks resolved if student later >= 50%.
    """
    rows = (
        db.query(
            Question.course_id,
            Question.topic,
            func.coalesce(func.sum(AttemptAnswer.marks_awarded), 0.0).label("earned"),
            func.coalesce(func.sum(Question.marks), 0.0).label("possible"),
            func.count(AttemptAnswer.id).label("question_count"),
        )
        .join(AttemptAnswer, AttemptAnswer.question_id == Question.id)
        .join(AssessmentAttempt, AssessmentAttempt.id == AttemptAnswer.attempt_id)
        .join(Assessment, Assessment.id == AssessmentAttempt.assessment_id)
        .filter(
            AssessmentAttempt.student_id == student_id,
            AssessmentAttempt.status.in_(["submitted", "auto_submitted"]),
            Assessment.results_released == True,  # noqa: E712
        )
        .group_by(Question.course_id, Question.topic)
        .all()
    )

    seen_keys = set()
    active_recs: List[LearningRecommendation] = []

    for row in rows:
        possible = float(row.possible or 0.0)
        if possible <= 0:
            continue
        pct = round((float(row.earned or 0.0) / possible) * 100.0, 1)
        key = (row.course_id, row.topic)
        seen_keys.add(key)

        existing = (
            db.query(LearningRecommendation)
            .filter(
                LearningRecommendation.student_id == student_id,
                LearningRecommendation.course_id == row.course_id,
                LearningRecommendation.topic == row.topic,
            )
            .first()
        )

        if pct < 50.0:
            # Find the best matching learning material for this course & topic
            material = (
                db.query(LearningMaterial)
                .filter(
                    LearningMaterial.course_id == row.course_id,
                    func.lower(LearningMaterial.topic).like(f"%{row.topic.lower()}%"),
                )
                .order_by(LearningMaterial.created_at.desc())
                .first()
            )
            if not material:
                material = (
                    db.query(LearningMaterial)
                    .filter(LearningMaterial.course_id == row.course_id)
                    .order_by(LearningMaterial.created_at.desc())
                    .first()
                )

            if pct < 25.0:
                priority = "high"
                plan = (
                    f"Critical focus needed in {row.topic} (currently {pct:.1f}%). "
                    f"Start by thoroughly reviewing the core notes and definitions"
                )
            else:
                priority = "medium"
                plan = (
                    f"You scored {pct:.1f}% in {row.topic}, below the 50% mastery threshold. "
                    f"Revisit key examples and practice medium-level questions"
                )

            if material:
                rec_text = (
                    f"{plan}. Recommended resource: \"{material.title}\". "
                    f"After studying, focus on understanding why missed options were incorrect before your next assessment."
                )
            else:
                rec_text = (
                    f"{plan}. Ask your instructor for supplementary notes on {row.topic} "
                    f"and re-attempt conceptual exercises covering this topic."
                )

            if existing:
                existing.topic_score_pct = pct
                existing.priority = priority
                existing.recommendation_text = rec_text
                existing.recommended_material_id = material.id if material else None
                existing.is_resolved = False
                existing.updated_at = utcnow()
                active_recs.append(existing)
            else:
                new_rec = LearningRecommendation(
                    student_id=student_id,
                    course_id=row.course_id,
                    topic=row.topic,
                    topic_score_pct=pct,
                    priority=priority,
                    recommendation_text=rec_text,
                    recommended_material_id=material.id if material else None,
                    is_resolved=False,
                    generated_at=utcnow(),
                    updated_at=utcnow(),
                )
                db.add(new_rec)
                active_recs.append(new_rec)
        elif existing and not existing.is_resolved:
            existing.topic_score_pct = pct
            existing.is_resolved = True
            existing.priority = "low"
            existing.updated_at = utcnow()

    db.commit()
    return (
        db.query(LearningRecommendation)
        .filter(
            LearningRecommendation.student_id == student_id,
            LearningRecommendation.is_resolved == False,  # noqa: E712
        )
        .order_by(LearningRecommendation.topic_score_pct.asc())
        .all()
    )


def get_student_topic_performance(
    db: Session,
    student_id: int,
    course_id: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Aggregate real topic-wise accuracy for a student across released attempts."""
    query = (
        db.query(
            Question.topic,
            Question.course_id,
            Course.title.label("course_title"),
            Course.code.label("course_code"),
            func.coalesce(func.sum(AttemptAnswer.marks_awarded), 0.0).label("earned"),
            func.coalesce(func.sum(Question.marks), 0.0).label("possible"),
            func.count(AttemptAnswer.id).label("total_questions"),
        )
        .join(AttemptAnswer, AttemptAnswer.question_id == Question.id)
        .join(AssessmentAttempt, AssessmentAttempt.id == AttemptAnswer.attempt_id)
        .join(Assessment, Assessment.id == AssessmentAttempt.assessment_id)
        .join(Course, Course.id == Question.course_id)
        .filter(
            AssessmentAttempt.student_id == student_id,
            AssessmentAttempt.status.in_(["submitted", "auto_submitted"]),
            Assessment.results_released == True,  # noqa: E712
        )
    )
    if course_id:
        query = query.filter(Question.course_id == course_id)

    rows = query.group_by(Question.topic, Question.course_id, Course.title, Course.code).all()
    result = []
    for r in rows:
        possible = float(r.possible or 0.0)
        earned = float(r.earned or 0.0)
        pct = round((earned / possible) * 100.0, 1) if possible > 0 else 0.0
        result.append({
            "topic": r.topic,
            "course_id": r.course_id,
            "course_title": r.course_title,
            "course_code": r.course_code,
            "earned_marks": round(earned, 2),
            "possible_marks": round(possible, 2),
            "percentage": pct,
            "total_questions": int(r.total_questions or 0),
            "needs_attention": pct < 50.0,
        })
    result.sort(key=lambda x: x["percentage"])
    return result


def get_course_topic_performance(
    db: Session,
    course_ids: List[int],
) -> List[Dict[str, Any]]:
    """Aggregate class-wide topic performance for instructor/admin dashboards."""
    if not course_ids:
        return []

    rows = (
        db.query(
            Question.topic,
            Course.id.label("course_id"),
            Course.code.label("course_code"),
            Course.title.label("course_title"),
            func.coalesce(func.sum(AttemptAnswer.marks_awarded), 0.0).label("earned"),
            func.coalesce(func.sum(Question.marks), 0.0).label("possible"),
            func.count(AttemptAnswer.id).label("responses"),
        )
        .join(AttemptAnswer, AttemptAnswer.question_id == Question.id)
        .join(AssessmentAttempt, AssessmentAttempt.id == AttemptAnswer.attempt_id)
        .join(Course, Course.id == Question.course_id)
        .filter(
            Question.course_id.in_(course_ids),
            AssessmentAttempt.status.in_(["submitted", "auto_submitted"]),
        )
        .group_by(Question.topic, Course.id, Course.code, Course.title)
        .all()
    )

    result = []
    for r in rows:
        possible = float(r.possible or 0.0)
        earned = float(r.earned or 0.0)
        pct = round((earned / possible) * 100.0, 1) if possible > 0 else 0.0
        result.append({
            "topic": r.topic,
            "course_id": r.course_id,
            "course_code": r.course_code,
            "course_title": r.course_title,
            "average_percentage": pct,
            "responses": int(r.responses or 0),
            "needs_attention": pct < 50.0,
        })
    result.sort(key=lambda x: x["average_percentage"])
    return result
