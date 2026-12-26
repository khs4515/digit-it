"""SQLAlchemy ORM models mirroring database/schema.sql (MySQL 8.0+ compatible)."""
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import relationship
from app.database import Base
from app.time_utils import utcnow


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    full_name = Column(String(120), nullable=False)
    email = Column(String(160), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(
        Enum("admin", "instructor", "student", name="user_role_enum"),
        nullable=False,
        default="student",
        index=True,
    )
    department = Column(String(100), nullable=True)
    roll_number = Column(String(50), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    failed_login_attempts = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime, nullable=True)
    token_version = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    @property
    def is_locked(self) -> bool:
        """True while the account lockout window is still active."""
        return bool(self.locked_until and self.locked_until > utcnow())

    taught_courses = relationship("Course", back_populates="instructor", foreign_keys="Course.instructor_id")
    enrollments = relationship("Enrollment", back_populates="student", cascade="all, delete-orphan")
    attempts = relationship("AssessmentAttempt", back_populates="student", cascade="all, delete-orphan")
    recommendations = relationship("LearningRecommendation", back_populates="student", cascade="all, delete-orphan")


class Course(Base):
    __tablename__ = "courses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(30), nullable=False, unique=True)
    title = Column(String(180), nullable=False)
    description = Column(Text, nullable=True)
    category = Column(String(100), nullable=False, default="General", index=True)
    semester = Column(String(40), nullable=True)
    instructor_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    instructor = relationship("User", back_populates="taught_courses", foreign_keys=[instructor_id])
    enrollments = relationship("Enrollment", back_populates="course", cascade="all, delete-orphan")
    materials = relationship("LearningMaterial", back_populates="course", cascade="all, delete-orphan")
    assessments = relationship("Assessment", back_populates="course", cascade="all, delete-orphan")


class Enrollment(Base):
    __tablename__ = "enrollments"
    __table_args__ = (
        UniqueConstraint("course_id", "student_id", name="uq_enrollment_course_student"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    enrolled_at = Column(DateTime, nullable=False, default=utcnow)

    course = relationship("Course", back_populates="enrollments")
    student = relationship("User", back_populates="enrollments")


class LearningMaterial(Base):
    __tablename__ = "learning_materials"
    __table_args__ = (
        Index("idx_materials_course_topic", "course_id", "topic"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(200), nullable=False)
    topic = Column(String(120), nullable=False)
    description = Column(Text, nullable=True)
    material_type = Column(
        Enum("note", "pdf", "text", "link", name="material_type_enum"),
        nullable=False,
        default="note",
    )
    file_path = Column(String(500), nullable=True)
    file_name = Column(String(255), nullable=True)
    external_url = Column(String(500), nullable=True)
    content_text = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=True)
    uploaded_by = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    course = relationship("Course", back_populates="materials")
    uploader = relationship("User", foreign_keys=[uploaded_by])


class Assessment(Base):
    __tablename__ = "assessments"
    __table_args__ = (
        Index("idx_assessments_course_status", "course_id", "status"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    duration_minutes = Column(Integer, nullable=False, default=30)
    passing_percentage = Column(Float, nullable=False, default=50.0)
    total_marks = Column(Float, nullable=False, default=0.0)
    status = Column(
        Enum("draft", "published", "closed", name="assessment_status_enum"),
        nullable=False,
        default="draft",
    )
    results_released = Column(Boolean, nullable=False, default=False)
    due_date = Column(DateTime, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    course = relationship("Course", back_populates="assessments")
    creator = relationship("User", foreign_keys=[created_by])
    questions = relationship("Question", back_populates="assessment", cascade="all, delete-orphan")
    attempts = relationship("AssessmentAttempt", back_populates="assessment", cascade="all, delete-orphan")


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (
        Index("idx_questions_assessment_status", "assessment_id", "approval_status"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    assessment_id = Column(Integer, ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    material_id = Column(Integer, ForeignKey("learning_materials.id", ondelete="SET NULL"), nullable=True)
    topic = Column(String(120), nullable=False, index=True)
    difficulty = Column(
        Enum("easy", "medium", "hard", name="difficulty_enum"),
        nullable=False,
        default="medium",
    )
    question_text = Column(Text, nullable=False)
    option_a = Column(String(500), nullable=False)
    option_b = Column(String(500), nullable=False)
    option_c = Column(String(500), nullable=False)
    option_d = Column(String(500), nullable=False)
    correct_option = Column(Enum("A", "B", "C", "D", name="option_enum"), nullable=False)
    explanation = Column(Text, nullable=True)
    marks = Column(Float, nullable=False, default=1.0)
    is_ai_generated = Column(Boolean, nullable=False, default=False)
    ai_source = Column(String(80), nullable=True)
    approval_status = Column(
        Enum("pending", "approved", "rejected", name="approval_status_enum"),
        nullable=False,
        default="pending",
    )
    reviewed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    assessment = relationship("Assessment", back_populates="questions")
    material = relationship("LearningMaterial", foreign_keys=[material_id])
    reviewer = relationship("User", foreign_keys=[reviewed_by])


class AssessmentAttempt(Base):
    __tablename__ = "assessment_attempts"
    __table_args__ = (
        UniqueConstraint("assessment_id", "student_id", name="uq_attempt_assessment_student"),
        Index("idx_attempts_student_status", "student_id", "status"),
        Index("idx_attempts_assessment_status", "assessment_id", "status"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    assessment_id = Column(Integer, ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    status = Column(
        Enum("in_progress", "submitted", "auto_submitted", name="attempt_status_enum"),
        nullable=False,
        default="in_progress",
    )
    started_at = Column(DateTime, nullable=False, default=utcnow)
    expires_at = Column(DateTime, nullable=False)
    submitted_at = Column(DateTime, nullable=True)
    score = Column(Float, nullable=False, default=0.0)
    total_marks = Column(Float, nullable=False, default=0.0)
    percentage = Column(Float, nullable=False, default=0.0)
    passed = Column(Boolean, nullable=False, default=False)

    assessment = relationship("Assessment", back_populates="attempts")
    student = relationship("User", back_populates="attempts")
    answers = relationship("AttemptAnswer", back_populates="attempt", cascade="all, delete-orphan")


class AttemptAnswer(Base):
    __tablename__ = "attempt_answers"
    __table_args__ = (
        UniqueConstraint("attempt_id", "question_id", name="uq_answer_attempt_question"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    attempt_id = Column(Integer, ForeignKey("assessment_attempts.id", ondelete="CASCADE"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id", ondelete="CASCADE"), nullable=False)
    selected_option = Column(Enum("A", "B", "C", "D", name="selected_option_enum"), nullable=True)
    is_correct = Column(Boolean, nullable=False, default=False)
    marks_awarded = Column(Float, nullable=False, default=0.0)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    attempt = relationship("AssessmentAttempt", back_populates="answers")
    question = relationship("Question")


class LearningRecommendation(Base):
    __tablename__ = "learning_recommendations"
    __table_args__ = (
        UniqueConstraint("student_id", "course_id", "topic", name="uq_rec_student_course_topic"),
        Index("idx_recs_student", "student_id", "is_resolved"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    topic = Column(String(120), nullable=False)
    topic_score_pct = Column(Float, nullable=False)
    priority = Column(
        Enum("high", "medium", "low", name="rec_priority_enum"),
        nullable=False,
        default="high",
    )
    recommendation_text = Column(Text, nullable=False)
    recommended_material_id = Column(Integer, ForeignKey("learning_materials.id", ondelete="SET NULL"), nullable=True)
    is_resolved = Column(Boolean, nullable=False, default=False)
    generated_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    student = relationship("User", back_populates="recommendations")
    course = relationship("Course")
    material = relationship("LearningMaterial", foreign_keys=[recommended_material_id])


class AttemptEvaluation(Base):
    """Generative AI evaluation agent output for one graded attempt."""
    __tablename__ = "attempt_evaluations"
    __table_args__ = (
        UniqueConstraint("attempt_id", name="uq_eval_attempt"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    attempt_id = Column(Integer, ForeignKey("assessment_attempts.id", ondelete="CASCADE"), nullable=False)
    summary = Column(Text, nullable=False)
    strengths = Column(Text, nullable=False, default="[]")
    focus_areas = Column(Text, nullable=False, default="[]")
    study_plan = Column(Text, nullable=False, default="[]")
    question_feedback = Column(Text, nullable=False, default="[]")
    ai_source = Column(String(120), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    attempt = relationship("AssessmentAttempt")
