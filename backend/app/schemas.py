"""Pydantic v2 request and response schemas for ScholarPulse API."""
from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---------- Auth & Users ----------

class UserBase(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    role: Literal["admin", "instructor", "student"] = "student"
    department: Optional[str] = Field(None, max_length=100)
    roll_number: Optional[str] = Field(None, max_length=50)


class UserCreate(UserBase):
    password: str = Field(..., min_length=8, max_length=128)


class UserRegister(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    department: Literal[
        "Computer Science",
        "Information Technology",
        "Data Science",
    ] = "Computer Science"
    captcha_token: Optional[str] = Field(None, max_length=2000)
    captcha_answer: Optional[str] = Field(None, max_length=20)


class DepartmentOut(BaseModel):
    name: str
    prefix: str
    next_roll_number: str


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=120)
    email: Optional[EmailStr] = None
    role: Optional[Literal["admin", "instructor", "student"]] = None
    department: Optional[str] = Field(None, max_length=100)
    roll_number: Optional[str] = Field(None, max_length=50)
    is_active: Optional[bool] = None
    password: Optional[str] = Field(None, min_length=8, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str
    role: str
    department: Optional[str] = None
    roll_number: Optional[str] = None
    is_active: bool
    is_locked: bool = False
    locked_until: Optional[datetime] = None
    created_at: datetime


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)
    role: Optional[Literal["admin", "instructor", "student"]] = None
    captcha_token: Optional[str] = Field(None, max_length=2000)
    captcha_answer: Optional[str] = Field(None, max_length=20)


class CaptchaOut(BaseModel):
    captcha_token: str
    image_data_url: str
    expires_in_seconds: int
    enabled: bool = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- Courses & Enrollments ----------

class CourseCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=30)
    title: str = Field(..., min_length=3, max_length=180)
    description: Optional[str] = Field(None, max_length=2000)
    category: str = Field("General", max_length=100)
    semester: Optional[str] = Field(None, max_length=40)
    instructor_id: int


class CourseUpdate(BaseModel):
    code: Optional[str] = Field(None, min_length=2, max_length=30)
    title: Optional[str] = Field(None, min_length=3, max_length=180)
    description: Optional[str] = Field(None, max_length=2000)
    category: Optional[str] = Field(None, max_length=100)
    semester: Optional[str] = Field(None, max_length=40)
    instructor_id: Optional[int] = None
    is_active: Optional[bool] = None


class EnrollmentCreate(BaseModel):
    student_id: int


class CourseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    title: str
    description: Optional[str] = None
    category: str
    semester: Optional[str] = None
    instructor_id: int
    instructor_name: Optional[str] = None
    is_active: bool
    student_count: int = 0
    material_count: int = 0
    assessment_count: int = 0
    created_at: datetime


# ---------- Learning Materials ----------

class MaterialCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    topic: str = Field(..., min_length=2, max_length=120)
    description: Optional[str] = Field(None, max_length=2000)
    material_type: Literal["note", "pdf", "text", "link"] = "note"
    external_url: Optional[str] = Field(None, max_length=500)
    content_text: Optional[str] = Field(None, max_length=200000)


class MaterialOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    course_id: int
    course_title: Optional[str] = None
    title: str
    topic: str
    description: Optional[str] = None
    material_type: str
    file_name: Optional[str] = None
    external_url: Optional[str] = None
    content_text: Optional[str] = None
    uploaded_by: int
    uploader_name: Optional[str] = None
    created_at: datetime


# ---------- Assessments ----------

class AssessmentCreate(BaseModel):
    course_id: int
    title: str = Field(..., min_length=3, max_length=200)
    description: Optional[str] = Field(None, max_length=5000)
    duration_minutes: int = Field(default=20, ge=1, le=240)
    passing_percentage: float = Field(default=50.0, ge=1, le=100)
    due_date: Optional[datetime] = None


class AssessmentUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=200)
    description: Optional[str] = Field(None, max_length=5000)
    duration_minutes: Optional[int] = Field(None, ge=1, le=240)
    passing_percentage: Optional[float] = Field(None, ge=1, le=100)
    due_date: Optional[datetime] = None
    status: Optional[Literal["draft", "published", "closed"]] = None
    results_released: Optional[bool] = None


class AssessmentOut(BaseModel):
    id: int
    course_id: int
    course_title: Optional[str] = None
    course_code: Optional[str] = None
    title: str
    description: Optional[str] = None
    duration_minutes: int
    passing_percentage: float
    total_marks: float
    status: str
    results_released: bool
    due_date: Optional[datetime] = None
    created_by: int
    question_count: int = 0
    approved_count: int = 0
    pending_count: int = 0
    rejected_count: int = 0
    attempt_count: int = 0
    my_attempt_id: Optional[int] = None
    my_attempt_status: Optional[str] = None
    my_score_pct: Optional[float] = None
    my_passed: Optional[bool] = None
    created_at: datetime


# ---------- Questions & AI Generation ----------

class QuestionCreate(BaseModel):
    assessment_id: int
    topic: Optional[str] = Field(None, min_length=2, max_length=120)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    question_text: str = Field(..., min_length=5, max_length=5000)
    option_a: str = Field(..., min_length=1, max_length=500)
    option_b: str = Field(..., min_length=1, max_length=500)
    option_c: str = Field(..., min_length=1, max_length=500)
    option_d: str = Field(..., min_length=1, max_length=500)
    correct_option: Literal["A", "B", "C", "D"]
    explanation: Optional[str] = Field(None, max_length=2000)
    marks: float = Field(default=1.0, gt=0, le=100)
    material_id: Optional[int] = None


class QuestionUpdate(BaseModel):
    topic: Optional[str] = Field(None, min_length=2, max_length=120)
    difficulty: Optional[Literal["easy", "medium", "hard"]] = None
    question_text: Optional[str] = Field(None, min_length=5, max_length=5000)
    option_a: Optional[str] = Field(None, min_length=1, max_length=500)
    option_b: Optional[str] = Field(None, min_length=1, max_length=500)
    option_c: Optional[str] = Field(None, min_length=1, max_length=500)
    option_d: Optional[str] = Field(None, min_length=1, max_length=500)
    correct_option: Optional[Literal["A", "B", "C", "D"]] = None
    explanation: Optional[str] = Field(None, max_length=2000)
    marks: Optional[float] = Field(None, gt=0, le=100)
    approval_status: Optional[Literal["pending", "approved", "rejected"]] = None


class QuestionReviewRequest(BaseModel):
    approval_status: Literal["approved", "rejected", "pending"]


class QuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    assessment_id: int
    course_id: int
    material_id: Optional[int] = None
    topic: str
    difficulty: str
    question_text: str
    option_a: str
    option_b: str
    option_c: str
    option_d: str
    correct_option: str
    explanation: Optional[str] = None
    marks: float
    is_ai_generated: bool
    ai_source: Optional[str] = None
    approval_status: str
    reviewed_by: Optional[int] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime


class AIGenerateRequest(BaseModel):
    assessment_id: int
    topic: Optional[str] = Field(None, max_length=120)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    count: int = Field(default=5, ge=1, le=15)
    material_id: Optional[int] = None
    marks_per_question: float = Field(default=2.0, gt=0, le=20)
    custom_context: Optional[str] = Field(None, max_length=20000)


# ---------- Student Attempts ----------

class AnswerSaveRequest(BaseModel):
    question_id: int
    selected_option: Optional[Literal["A", "B", "C", "D"]] = None


class StudentQuestionOut(BaseModel):
    """Sanitized question schema for students during an attempt: NO correct_option or explanation."""
    id: int
    topic: str
    difficulty: str
    question_text: str
    option_a: str
    option_b: str
    option_c: str
    option_d: str
    marks: float
    selected_option: Optional[str] = None


class AttemptSessionOut(BaseModel):
    attempt_id: int
    assessment_id: int
    assessment_title: str
    course_title: str
    course_code: str
    duration_minutes: int
    passing_percentage: float
    status: str
    started_at: datetime
    expires_at: datetime
    server_now: datetime
    remaining_seconds: int
    total_marks: float
    questions: List[StudentQuestionOut]
    results_released: bool


class SubmitAttemptRequest(BaseModel):
    answers: Optional[List[AnswerSaveRequest]] = None
