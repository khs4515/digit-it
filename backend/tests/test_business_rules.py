"""End-to-end business rule tests over real HTTP endpoints with a seeded database."""
from datetime import datetime, timezone

from app.models import Assessment, AssessmentAttempt, Course, LearningMaterial, Question, User
from app.time_utils import utcnow
from conftest import login_headers


def test_all_seven_business_rules_over_http(client, seeded_db):
    admin = login_headers(client, "admin@scholarpulse.edu", "Admin@123")
    inst1 = login_headers(client, "rajesh.kulkarni@scholarpulse.edu", "Instructor@123")
    student = login_headers(client, "aarav.sharma@gmail.com", "Student@123")
    priya = login_headers(client, "priya.patel@gmail.com", "Student@123")

    # ----- Rule 1: Enrollment-only course access -----
    res = client.get("/api/v1/courses", headers=student)
    assert res.status_code == 200
    courses = res.json()
    assert len(courses) == 3
    assert all(c["code"] != "DS402" for c in courses)
    assert all(c["code"] != "IT301" for c in courses)

    ml = seeded_db.query(Course).filter_by(code="DS402").first()
    assert client.get(f"/api/v1/courses/{ml.id}/materials", headers=student).status_code == 403
    ml_material = seeded_db.query(LearningMaterial).filter_by(course_id=ml.id).first()
    assert client.get(f"/api/v1/courses/materials/{ml_material.id}/download", headers=student).status_code == 403

    # ----- Rule 5: AI output requires instructor review before publish -----
    draft = seeded_db.query(Assessment).filter_by(status="draft").first()
    sql_material = seeded_db.query(LearningMaterial).filter_by(course_id=draft.course_id, topic="SQL").first()
    assert client.post(f"/api/v1/assessments/{draft.id}/publish", headers=inst1).status_code == 400

    res = client.post(
        "/api/v1/assessments/ai-generate",
        json={
            "assessment_id": draft.id,
            "topic": "SQL",
            "difficulty": "medium",
            "count": 2,
            "material_id": sql_material.id,
        },
        headers=inst1,
    )
    assert res.status_code == 200, res.text
    generated = res.json()
    assert generated["generated_count"] == 2
    assert all(q["approval_status"] == "pending" and q["is_ai_generated"] for q in generated["questions"])
    assert generated["source"] in {"Built-in NLP Engine", "Gemini AI"} or generated["source"]

    # Still blocked until every AI question is reviewed
    assert client.post(f"/api/v1/assessments/{draft.id}/publish", headers=inst1).status_code == 400
    assert client.post(f"/api/v1/assessments/{draft.id}/approve-all-pending", headers=student).status_code == 403

    res = client.post(f"/api/v1/assessments/{draft.id}/approve-all-pending", headers=inst1)
    assert res.status_code == 200 and res.json()["approved_count"] >= 2
    res = client.post(f"/api/v1/assessments/{draft.id}/publish", headers=inst1)
    assert res.status_code == 200 and res.json()["status"] == "published"
    assert client.get(f"/api/v1/assessments/{draft.id}/questions", headers=student).status_code == 403

    # ----- Rules 2, 3, 4: Server timer, autosave, duplicate submit, hidden answers -----
    tx = seeded_db.query(Assessment).filter(Assessment.title.like("%Transactions%")).first()
    assert tx is not None and tx.results_released is False

    res = client.post(f"/api/v1/attempts/start/{tx.id}", headers=student)
    assert res.status_code == 200, res.text
    session = res.json()
    attempt_id = session["attempt_id"]
    assert session["questions"]
    assert all("correct_option" not in q and "explanation" not in q for q in session["questions"])
    assert session["remaining_seconds"] > 0 and session["duration_minutes"] == tx.duration_minutes
    first_q = session["questions"][0]["id"]

    res = client.post(
        f"/api/v1/attempts/{attempt_id}/answer",
        json={"question_id": first_q, "selected_option": "A"},
        headers=student,
    )
    assert res.status_code == 200 and res.json()["saved"] is True

    resumed = client.post(f"/api/v1/attempts/start/{tx.id}", headers=student).json()
    assert resumed["attempt_id"] == attempt_id
    parsed_exp1 = datetime.fromisoformat(session["expires_at"])
    parsed_exp2 = datetime.fromisoformat(resumed["expires_at"])
    assert abs((parsed_exp2 - parsed_exp1).total_seconds()) < 1
    assert resumed["remaining_seconds"] <= session["remaining_seconds"]
    assert resumed["questions"][0]["selected_option"] == "A"

    # Other student cannot see this attempt
    assert client.get(f"/api/v1/attempts/{attempt_id}/session", headers=priya).status_code == 404
    assert client.get(f"/api/v1/attempts/{attempt_id}/result", headers=priya).status_code == 403

    # Duplicate submission blocked
    res = client.post(f"/api/v1/attempts/{attempt_id}/submit", json={}, headers=student)
    assert res.status_code == 200 and res.json()["status"] == "submitted"
    res = client.post(f"/api/v1/attempts/{attempt_id}/submit", json={}, headers=student)
    assert res.status_code == 409
    assert client.post(f"/api/v1/attempts/start/{tx.id}", headers=student).status_code == 409

    # Answers hidden from student until instructor releases results
    res = client.get(f"/api/v1/attempts/{attempt_id}/result", headers=student)
    assert res.status_code == 200
    hidden = res.json()
    assert hidden["results_released"] is False
    assert hidden["questions"] == [] and "score" not in hidden

    res = client.get(f"/api/v1/attempts/{attempt_id}/result", headers=inst1)
    assert res.status_code == 200
    inst_view = res.json()
    assert inst_view["questions"] and "correct_option" in inst_view["questions"][0]

    res = client.post(f"/api/v1/assessments/{tx.id}/toggle-release", headers=inst1)
    assert res.status_code == 200 and res.json()["results_released"] is True

    res = client.get(f"/api/v1/attempts/{attempt_id}/result", headers=student)
    assert res.status_code == 200
    shown = res.json()
    assert shown["results_released"] is True
    assert shown["questions"] and "correct_option" in shown["questions"][0]
    assert shown["questions"][0]["explanation"] is not None
    assert "score" in shown and "topic_breakdown" in shown

    # Timer expiry auto-submits saved answers
    res = client.post(f"/api/v1/attempts/start/{draft.id}", headers=student)
    assert res.status_code == 200
    auto_attempt_id = res.json()["attempt_id"]
    seeded_db.expire_all()
    auto_attempt = seeded_db.query(AssessmentAttempt).filter_by(id=auto_attempt_id).first()
    auto_attempt.expires_at = utcnow().replace(microsecond=0)
    seeded_db.commit()

    res = client.get(f"/api/v1/attempts/{auto_attempt_id}/session", headers=student)
    assert res.status_code == 200
    assert res.json()["status"] == "auto_submitted"
    assert client.post(
        f"/api/v1/attempts/{auto_attempt_id}/answer",
        json={"question_id": first_q, "selected_option": "B"},
        headers=student,
    ).status_code == 409

    # ----- Rules 6 & 7: Real analytics, <50% recommendations, CSV export -----
    res = client.get("/api/v1/analytics/student/dashboard", headers=student)
    assert res.status_code == 200
    dash = res.json()
    assert dash["kpis"]["enrolled_courses"] == 3
    assert len(dash["recommendations"]) >= 1
    assert all(r["topic_score_pct"] < 50.0 for r in dash["recommendations"])

    res = client.get("/api/v1/analytics/instructor/dashboard", headers=inst1)
    assert res.status_code == 200
    assert res.json()["kpis"]["total_submissions"] > 0

    res = client.get("/api/v1/admin/overview", headers=admin)
    assert res.status_code == 200
    overview = res.json()
    assert overview["total_students"] == 6
    assert overview["total_instructors"] == 3
    assert overview["total_courses"] == 7

    # CSV export needs CSV formula neutralization
    student_user = seeded_db.query(User).filter_by(email="aarav.sharma@gmail.com").first()
    res = client.put(
        f"/api/v1/admin/users/{student_user.id}",
        json={"full_name": "=HYPERLINK(\"http://evil.example\")"},
        headers=admin,
    )
    assert res.status_code == 200

    res = client.get("/api/v1/analytics/reports/export-csv", headers=inst1)
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    csv_text = res.text
    assert "'=HYPERLINK" in csv_text
    assert "\n=HYPERLINK" not in csv_text

    assert client.get("/api/v1/analytics/reports/export-csv", headers=student).status_code == 403

    # Monitoring endpoint works for admin
    res = client.get("/api/v1/admin/system/logs?limit=20", headers=admin)
    assert res.status_code == 200 and isinstance(res.json()["entries"], list)
    assert client.get("/api/v1/admin/system/logs/stats", headers=admin).status_code == 200
