"""Fast, comprehensive verification of all 7 business rules, API routers,
AI generator (material-grounded + topic bank), CSV export, and MySQL 8.0 DDL.
"""
import base64
import os
import re
import sys
import types
from pathlib import Path

# Compatibility shim strictly for Python 3.10.0b2 local binary (predates types.UnionType)
if not hasattr(types, "UnionType"):
    types.UnionType = type("UnionType", (), {})

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

TEST_DB = BACKEND_DIR / "verify_all.db"
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["AUTO_SEED"] = "true"

from fastapi import HTTPException  # noqa: E402
from sqlalchemy.dialects import mysql  # noqa: E402
from sqlalchemy.schema import CreateTable  # noqa: E402
from app import models, schemas  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.routers import (  # noqa: E402
    admin_router,
    analytics_router,
    assessment_router,
    attempt_router,
    auth_router,
    course_router,
)
from app.security import captcha_manager  # noqa: E402
from app.seed import seed_database  # noqa: E402


def solve_captcha():
    """Issue a CAPTCHA and solve the rendered math challenge for test calls."""
    data = captcha_manager.generate()
    svg = base64.b64decode(data["image_data_url"].split(",", 1)[1]).decode("utf-8")
    plain = re.sub(r"<[^>]+>", "", svg)
    match = re.search(r"(\d+)([+-])(\d+)=", plain)
    assert match, f"Could not parse CAPTCHA SVG text: {plain!r}"
    left, op, right = int(match.group(1)), match.group(2), int(match.group(3))
    answer = str(left + right if op == "+" else left - right)
    return data["captcha_token"], answer


def run_sync_coro(coro):
    """Advance coroutine that resolves without event-loop I/O (zero-key AI mode)."""
    try:
        coro.send(None)
    except StopIteration as stop:
        return stop.value
    raise RuntimeError("Coroutine unexpectedly suspended awaiting I/O")


def expect_http(fn, status_code: int, label: str):
    try:
        fn()
    except HTTPException as exc:
        assert exc.status_code == status_code, f"{label}: expected {status_code}, got {exc.status_code} ({exc.detail})"
        return
    raise AssertionError(f"{label}: expected HTTPException({status_code}) but succeeded!")


def main():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        # 1. Seed DB
        assert seed_database(db) is True
        print("[PASS] 1. Seeded demo data for Admin, 2 Instructors, 6 Students, 4 Courses")

        # 2. Compile MySQL 8.0 DDL for every model
        mysql_dialect = mysql.dialect()
        ddl_names = []
        for tbl in Base.metadata.sorted_tables:
            ddl = str(CreateTable(tbl).compile(dialect=mysql_dialect))
            assert len(ddl) > 40
            ddl_names.append(tbl.name)
        assert "learning_materials" in ddl_names and "LONGTEXT" in str(
            CreateTable(models.LearningMaterial.__table__).compile(dialect=mysql_dialect)
        )
        print(f"[PASS] 2. MySQL 8.0 DDL compiled cleanly ({len(ddl_names)} tables, LONGTEXT verified)")

        # 3. Authentication & bcrypt + JWT
        cap_token, cap_answer = solve_captcha()
        login_res = auth_router.login(
            schemas.LoginRequest(
                email="admin@scholarpulse.edu",
                password="Admin@123",
                captcha_token=cap_token,
                captcha_answer=cap_answer,
            ),
            db,
        )
        assert login_res.access_token and login_res.user.role == "admin"
        bad_token, bad_answer = solve_captcha()
        expect_http(
            lambda: auth_router.login(
                schemas.LoginRequest(
                    email="admin@scholarpulse.edu",
                    password="wrong",
                    captcha_token=bad_token,
                    captcha_answer=bad_answer,
                ),
                db,
            ),
            401,
            "Bad password login",
        )
        admin = db.query(models.User).filter_by(email="admin@scholarpulse.edu").first()
        inst = db.query(models.User).filter_by(email="rajesh.kulkarni@scholarpulse.edu").first()
        stu = db.query(models.User).filter_by(email="2311cs040001@scholarpulse.edu").first()
        print("[PASS] 3. JWT & bcrypt authentication verified (invalid password -> 401)")

        # 4. Business Rule 1: Enrollment-only access
        ml_course = db.query(models.Course).filter_by(code="DS402").first()
        stu_courses = course_router.list_courses(None, None, db, stu)
        assert len(stu_courses) == 3 and all(c.code != "DS402" for c in stu_courses)
        expect_http(lambda: course_router.list_materials(ml_course.id, None, None, db, stu), 403, "Unenrolled materials")
        print("[PASS] 4. Business Rule 1: Student accesses ONLY enrolled courses (DS402 -> 403)")

        # 5. Business Rule 5: AI questions must be reviewed & approved before publish
        draft = db.query(models.Assessment).filter_by(status="draft").first()
        expect_http(lambda: assessment_router.publish_assessment(draft.id, db, inst), 400, "Publish with pending AI Qs")

        # Test material-grounded AI generation (zero-key built-in NLP engine)
        sql_mat = db.query(models.LearningMaterial).filter_by(course_id=draft.course_id, topic="SQL").first()
        gen = run_sync_coro(
            assessment_router.generate_ai_questions_endpoint(
                schemas.AIGenerateRequest(
                    assessment_id=draft.id,
                    topic="SQL",
                    difficulty="medium",
                    count=3,
                    material_id=sql_mat.id,
                ),
                db,
                inst,
            )
        )
        assert gen["generated_count"] == 3
        assert all(q.approval_status == "pending" and q.is_ai_generated for q in gen["questions"])

        # Add manual question + edit assessment settings
        manual = assessment_router.add_manual_question(
            schemas.QuestionCreate(
                assessment_id=draft.id,
                topic="SQL",
                difficulty="easy",
                question_text="Which command removes a table and its schema permanently in MySQL?",
                option_a="DELETE",
                option_b="DROP TABLE",
                option_c="TRUNCATE",
                option_d="REMOVE",
                correct_option="B",
                explanation="DROP TABLE deletes both data and table definition.",
                marks=2.0,
            ),
            db,
            inst,
        )
        assert manual.approval_status == "approved"

        # Still blocked because AI questions are pending!
        expect_http(lambda: assessment_router.publish_assessment(draft.id, db, inst), 400, "Still pending AI Qs")

        # Approve all pending -> publish now succeeds!
        appr = assessment_router.approve_all_pending(draft.id, db, inst)
        assert appr["approved_count"] >= 3
        pub = assessment_router.publish_assessment(draft.id, db, inst)
        assert pub.status == "published" and pub.total_marks > 0
        print(f"[PASS] 5. Business Rule 5: AI gen ({gen['source']}) + manual Q + approval gate verified")

        # 6. Business Rule 2: Persistent timer across refresh & autosave
        tx = db.query(models.Assessment).filter(models.Assessment.title.like("%Transactions%")).first()
        assert tx.results_released is False
        s1 = attempt_router.start_or_resume_attempt(tx.id, db, stu)
        assert not hasattr(s1.questions[0], "correct_option")
        assert not hasattr(s1.questions[0], "explanation")

        attempt_router.save_draft_answer(
            s1.attempt_id,
            schemas.AnswerSaveRequest(question_id=s1.questions[0].id, selected_option="A"),
            db,
            stu,
        )
        s2 = attempt_router.start_or_resume_attempt(tx.id, db, stu)
        assert s2.attempt_id == s1.attempt_id
        assert s2.expires_at == s1.expires_at
        assert s2.remaining_seconds <= s1.remaining_seconds
        assert s2.questions[0].selected_option == "A"
        print("[PASS] 6. Business Rule 2: Server timer (expires_at) & autosave persist across refresh")

        # 7. Business Rule 3: Prevent duplicate submissions
        attempt_router.submit_attempt(s1.attempt_id, schemas.SubmitAttemptRequest(), db, stu)
        expect_http(
            lambda: attempt_router.submit_attempt(s1.attempt_id, schemas.SubmitAttemptRequest(), db, stu),
            409,
            "Duplicate submit",
        )
        expect_http(
            lambda: attempt_router.start_or_resume_attempt(tx.id, db, stu),
            409,
            "Restart after submit",
        )
        print("[PASS] 7. Business Rule 3: Duplicate submissions & restarts blocked (409)")

        # 8. Business Rule 4: Hide correct answers until results released
        hidden = attempt_router.get_attempt_result(s1.attempt_id, db, stu)
        assert hidden["results_released"] is False
        assert hidden["questions"] == [] and "score" not in hidden
        # Instructor can ALWAYS view answers for grading
        inst_view = attempt_router.get_attempt_result(s1.attempt_id, db, inst)
        assert len(inst_view["questions"]) > 0 and "correct_option" in inst_view["questions"][0]
        # Release results -> student can now view score, topic breakdown, & answer key
        assessment_router.toggle_results_release(tx.id, db, inst)
        shown = attempt_router.get_attempt_result(s1.attempt_id, db, stu)
        assert shown["results_released"] is True and len(shown["questions"]) > 0 and "correct_option" in shown["questions"][0]
        print("[PASS] 8. Business Rule 4: Correct answers strictly hidden until instructor releases results")

        # 9. Business Rules 6 & 7: Real DB analytics, <50% recommendations & CSV export
        stu_dash = analytics_router.student_dashboard(db, stu)
        assert stu_dash["kpis"]["enrolled_courses"] == 3
        assert len(stu_dash["recommendations"]) >= 1
        assert all(r["topic_score_pct"] < 50.0 for r in stu_dash["recommendations"])

        inst_dash = analytics_router.instructor_dashboard(db, inst)
        assert inst_dash["kpis"]["total_submissions"] > 0

        admin_ov = admin_router.admin_overview(db, admin)
        assert admin_ov["total_students"] == 6 and admin_ov["total_instructors"] == 2 and admin_ov["total_courses"] == 4

        csv_resp = analytics_router.export_reports_csv(None, None, None, None, db, inst)
        assert csv_resp.media_type == "text/csv"
        print(
            f"[PASS] 9. Business Rules 6 & 7: Real SQL analytics (avg={admin_ov['average_score']}%, "
            f"pass={admin_ov['pass_rate']}%), {len(stu_dash['recommendations'])} <50% recs & CSV export"
        )

        # 10. Verify instructor editing & assessment update endpoint
        updated = assessment_router.update_assessment(
            tx.id,
            schemas.AssessmentUpdate(duration_minutes=25, passing_percentage=55.0),
            db,
            inst,
        )
        assert updated.duration_minutes == 25 and updated.passing_percentage == 55.0
        print("[PASS] 10. Assessment edit & settings persistence verified")

        print("\n=== ALL 10 VERIFICATION SUITES PASSED CLEANLY! ===")
    finally:
        db.close()
        engine.dispose()
        if TEST_DB.exists():
            TEST_DB.unlink()


if __name__ == "__main__":
    main()
