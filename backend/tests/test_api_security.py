"""API security tests: endpoint auth matrix, RBAC least privilege, validation, versioning, and errors."""
import asyncio
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.config import settings
from app.main import unhandled_exception_handler
from app.models import Assessment, AssessmentAttempt, Course, LearningMaterial, Question, User
from conftest import login_headers


def test_unauthenticated_requests_are_blocked(client, seeded_db):
    protected = [
        ("get", "/api/v1/auth/me"),
        ("get", "/api/v1/admin/users"),
        ("post", "/api/v1/admin/users"),
        ("get", "/api/v1/admin/overview"),
        ("get", "/api/v1/admin/system/logs"),
        ("get", "/api/v1/admin/system/logs/stats"),
        ("post", "/api/v1/admin/system/logs/purge"),
        ("get", "/api/v1/courses"),
        ("post", "/api/v1/courses"),
        ("get", "/api/v1/courses/1/materials"),
        ("get", "/api/v1/assessments"),
        ("post", "/api/v1/assessments"),
        ("post", "/api/v1/assessments/ai-generate"),
        ("get", "/api/v1/attempts/my"),
        ("post", "/api/v1/attempts/start/1"),
        ("get", "/api/v1/attempts/1/session"),
        ("get", "/api/v1/attempts/1/result"),
        ("get", "/api/v1/analytics/student/dashboard"),
        ("get", "/api/v1/analytics/instructor/dashboard"),
        ("get", "/api/v1/analytics/reports/export-csv"),
    ]
    for method, path in protected:
        kwargs = {"json": {}} if method == "post" else {}
        res = getattr(client, method)(path, **kwargs)
        assert res.status_code == 401, f"{method.upper()} {path} returned {res.status_code}: {res.text}"


def test_student_cannot_reach_admin_or_management_endpoints(client, seeded_db):
    headers = login_headers(client, "aarav.sharma@gmail.com", "Student@123")
    blocked = [
        ("get", "/api/v1/admin/users", None),
        ("get", "/api/v1/admin/overview", None),
        ("get", "/api/v1/admin/system/logs", None),
        ("get", "/api/v1/admin/system/logs/stats", None),
        ("post", "/api/v1/admin/users", {"full_name": "Hacker", "email": "h@x.com", "password": "Strong@123", "role": "admin"}),
        ("put", "/api/v1/admin/users/1", {"role": "admin"}),
        ("delete", "/api/v1/admin/users/2", None),
        ("post", "/api/v1/admin/users/2/unlock", {}),
        ("post", "/api/v1/admin/system/logs/purge", {}),
        ("post", "/api/v1/courses", {"code": "X1", "title": "Bad Course", "instructor_id": 2}),
        ("put", "/api/v1/courses/1", {"title": "Hijacked"}),
        ("delete", "/api/v1/courses/1", None),
        ("post", "/api/v1/courses/1/enroll", {"student_id": 3}),
        ("post", "/api/v1/courses/1/materials", {"title": "Fake", "topic": "SQL", "material_type": "note"}),
        ("post", "/api/v1/assessments", {"course_id": 1, "title": "Fake Assessment"}),
        ("post", "/api/v1/assessments/ai-generate", {"assessment_id": 1, "topic": "SQL", "count": 2}),
        ("post", "/api/v1/assessments/1/publish", {}),
        ("post", "/api/v1/assessments/1/toggle-release", {}),
        ("get", "/api/v1/assessments/1/questions", None),
        ("post", "/api/v1/assessments/questions", {"assessment_id": 1, "topic": "SQL", "question_text": "Q?", "option_a": "a", "option_b": "b", "option_c": "c", "option_d": "d", "correct_option": "A"}),
        ("post", "/api/v1/assessments/1/approve-all-pending", {}),
        ("get", "/api/v1/analytics/instructor/dashboard", None),
        ("get", "/api/v1/analytics/reports", None),
        ("get", "/api/v1/analytics/reports/export-csv", None),
    ]
    for method, path, body in blocked:
        kwargs = {"json": body} if body is not None else {}
        res = getattr(client, method)(path, headers=headers, **kwargs)
        assert res.status_code == 403, f"Student {method.upper()} {path} -> {res.status_code}"


def test_instructor_has_no_admin_or_student_permissions(client, seeded_db):
    headers = login_headers(client, "rajesh.kulkarni@scholarpulse.edu", "Instructor@123")
    assert client.get("/api/v1/admin/users", headers=headers).status_code == 403
    assert client.get("/api/v1/admin/overview", headers=headers).status_code == 403
    assert client.get("/api/v1/admin/system/logs", headers=headers).status_code == 403
    assert client.post("/api/v1/admin/users/1/unlock", headers=headers).status_code == 403
    assert client.post(
        "/api/v1/courses",
        json={"code": "X1", "title": "Instructor Course", "instructor_id": 2},
        headers=headers,
    ).status_code == 403
    assert client.get("/api/v1/analytics/student/dashboard", headers=headers).status_code == 403
    assert client.get("/api/v1/analytics/student/recommendations", headers=headers).status_code == 403
    assert client.get("/api/v1/attempts/my", headers=headers).status_code == 403

    tx = seeded_db.query(LearningMaterial).first()
    assert client.post(
        f"/api/v1/attempts/start/{tx.course_id}",
        headers=headers,
    ).status_code == 403


def test_instructors_cannot_access_other_instructors_courses(client, seeded_db):
    inst1 = login_headers(client, "rajesh.kulkarni@scholarpulse.edu", "Instructor@123")
    inst2 = login_headers(client, "meera.nair@scholarpulse.edu", "Instructor@123")
    ml = seeded_db.query(Course).filter_by(code="DS402").first()
    ml_material = seeded_db.query(LearningMaterial).filter_by(course_id=ml.id).first()
    assert client.get(f"/api/v1/courses/{ml.id}/materials", headers=inst1).status_code == 403
    assert client.get(f"/api/v1/courses/materials/{ml_material.id}/download", headers=inst1).status_code == 403
    assert client.get(f"/api/v1/courses/{ml.id}/materials", headers=inst2).status_code == 200

    # Instructor 2 cannot approve or publish Instructor 1's assessment
    draft = seeded_db.query(Assessment).filter_by(status="draft").first()
    assert client.post(f"/api/v1/assessments/{draft.id}/approve-all-pending", headers=inst2).status_code == 403
    assert client.post(f"/api/v1/assessments/{draft.id}/publish", headers=inst2).status_code == 403
    assert client.get(f"/api/v1/assessments/{draft.id}/questions", headers=inst2).status_code == 403

    # IT instructor sees only IT subjects and cannot access CS subjects.
    inst3 = login_headers(client, "anirudh@scholarpulse.edu", "Instructor@123")
    it_courses = client.get("/api/v1/courses", headers=inst3).json()
    assert {c["code"] for c in it_courses} == {"IT301", "IT302"}
    cs_course = seeded_db.query(Course).filter_by(code="CS301").first()
    assert client.get(f"/api/v1/courses/{cs_course.id}/materials", headers=inst3).status_code == 403


def test_student_cannot_read_another_students_attempt_or_answers(client, seeded_db):
    student = seeded_db.query(User).filter_by(email="aarav.sharma@gmail.com").first()
    priya = seeded_db.query(User).filter_by(email="priya.patel@gmail.com").first()
    priya_attempt = seeded_db.query(AssessmentAttempt).filter_by(student_id=priya.id).first()
    assert priya_attempt is not None

    stu_headers = login_headers(client, "aarav.sharma@gmail.com", "Student@123")
    assert client.get(f"/api/v1/attempts/{priya_attempt.id}/session", headers=stu_headers).status_code == 404
    assert client.get(f"/api/v1/attempts/{priya_attempt.id}/result", headers=stu_headers).status_code == 403
    assert client.post(f"/api/v1/attempts/{priya_attempt.id}/answer", json={"question_id": 1, "selected_option": "A"}, headers=stu_headers).status_code == 404
    assert client.post(f"/api/v1/attempts/{priya_attempt.id}/submit", json={}, headers=stu_headers).status_code == 404
    assert student.id != priya.id


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("post", "/api/v1/auth/register", {"full_name": "X", "email": "bad-email", "password": "Strong@123"}),
        ("post", "/api/v1/auth/register", {"full_name": "Valid Name", "email": "v@x.com", "password": "Ab@1"}),
        ("post", "/api/v1/auth/register", {"full_name": "A", "email": "v@x.com", "password": "Strong@123"}),
        ("post", "/api/v1/auth/login", {"email": "aarav.sharma@gmail.com"}),
        ("post", "/api/v1/auth/login", {"email": "not-an-email", "password": "x"}),
    ],
)
def test_auth_input_validation_returns_422(client, method, path, body):
    res = getattr(client, method)(path, json=body)
    assert res.status_code == 422, res.text
    data = res.json()
    assert isinstance(data["detail"], list) and data["detail"]
    assert all({"loc", "msg", "type"} <= set(item) for item in data["detail"])


def test_malformed_json_returns_clean_422(client):
    res = client.post(
        "/api/v1/auth/login",
        content=b'{"email": "aarav.sharma@gmail.com", "password": ',
        headers={"Content-Type": "application/json"},
    )
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], list)


def test_course_material_and_assessment_validation(client, seeded_db):
    admin = login_headers(client, "admin@scholarpulse.edu", "Admin@123")
    instructor = login_headers(client, "rajesh.kulkarni@scholarpulse.edu", "Instructor@123")
    inst = seeded_db.query(User).filter_by(email="rajesh.kulkarni@scholarpulse.edu").first()
    dbms = seeded_db.query(Course).filter_by(code="CS301").first()

    # Course constraints
    res = client.post(
        "/api/v1/courses",
        json={"code": "X", "title": "Ok Title", "instructor_id": inst.id},
        headers=admin,
    )
    assert res.status_code == 422
    res = client.post(
        "/api/v1/courses",
        json={"code": "CS999", "title": "T" * 5000, "instructor_id": inst.id},
        headers=admin,
    )
    assert res.status_code == 422
    res = client.post("/api/v1/courses", json={"code": "CS999", "title": "Ok Title"}, headers=admin)
    assert res.status_code == 422

    # Assessment constraints
    res = client.post(
        "/api/v1/assessments",
        json={"course_id": dbms.id, "title": "Bad Settings", "duration_minutes": 0},
        headers=instructor,
    )
    assert res.status_code == 422
    res = client.post(
        "/api/v1/assessments",
        json={"course_id": dbms.id, "title": "Bad Pass", "passing_percentage": 150},
        headers=instructor,
    )
    assert res.status_code == 422

    draft = seeded_db.query(Assessment).filter_by(status="draft").first()
    res = client.post(
        "/api/v1/assessments/ai-generate",
        json={"assessment_id": draft.id, "topic": "SQL", "count": 999},
        headers=instructor,
    )
    assert res.status_code == 422
    res = client.post(
        "/api/v1/assessments/ai-generate",
        json={"assessment_id": draft.id, "topic": "SQL", "count": 2, "difficulty": "impossible"},
        headers=instructor,
    )
    assert res.status_code == 422

    # Unsafe material URL must be rejected
    res = client.post(
        f"/api/v1/courses/{dbms.id}/materials",
        json={
            "title": "Unsafe Link",
            "topic": "SQL",
            "material_type": "link",
            "external_url": "javascript:alert(document.cookie)",
        },
        headers=instructor,
    )
    assert res.status_code == 400
    assert "http://" in res.json()["detail"]


def test_xss_payloads_are_sanitized_before_storage(client, seeded_db):
    admin = login_headers(client, "admin@scholarpulse.edu", "Admin@123")
    instructor = login_headers(client, "rajesh.kulkarni@scholarpulse.edu", "Instructor@123")
    inst = seeded_db.query(User).filter_by(email="rajesh.kulkarni@scholarpulse.edu").first()
    dbms = seeded_db.query(Course).filter_by(code="CS301").first()

    # Duplicate subject titles are blocked across departments.
    res = client.post(
        "/api/v1/courses",
        json={
            "code": "IT399",
            "title": "database management systems",
            "instructor_id": inst.id,
        },
        headers=admin,
    )
    assert res.status_code == 409
    assert "already exists" in res.json()["detail"]

    res = client.post(
        "/api/v1/courses",
        json={
            "code": "XSS101",
            "title": "<script>alert('xss')</script>Web Security",
            "description": "<img src=x onerror=alert(1)>Safe description",
            "instructor_id": inst.id,
        },
        headers=admin,
    )
    assert res.status_code == 201
    course = res.json()
    assert "<script" not in course["title"].lower()
    assert "<img" not in course["description"].lower()
    assert "Web Security" in course["title"]

    res = client.post(
        f"/api/v1/courses/{dbms.id}/materials",
        json={
            "title": "<b>Injection</b> Notes",
            "topic": "<script>SQL</script>",
            "material_type": "note",
            "content_text": "Normal study content",
        },
        headers=instructor,
    )
    assert res.status_code == 201
    material = res.json()
    assert "<b>" not in material["title"] and "<script" not in material["topic"].lower()


def test_api_versioning_health_and_docs(client, seeded_db):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    health = res.json()
    assert health["status"] == "ok"
    assert health["api_version"] == settings.API_VERSION

    for old_path in ["/api/health", "/api/auth/login", "/api/courses", "/api/assessments"]:
        assert client.get(old_path).status_code == 404, old_path

    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    schema = openapi.json()
    assert schema["info"]["version"] == settings.API_VERSION
    api_paths = [p for p in schema["paths"] if p.startswith("/api")]
    assert api_paths
    assert all(p.startswith("/api/v1/") for p in api_paths)
    assert "/api/v1/health" in api_paths
    assert "/api/v1/auth/captcha" in api_paths
    assert "/api/v1/admin/users/{user_id}/unlock" in api_paths
    assert "/api/v1/admin/system/logs" in api_paths
    assert client.get("/docs").status_code == 200


def test_security_headers_and_error_responses(client, seeded_db):
    res = client.get("/api/v1/health")
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    assert res.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "Permissions-Policy" in res.headers
    assert res.headers["Cache-Control"] == "no-store"

    res = client.get("/api/v1/this-route-does-not-exist")
    assert res.status_code == 404
    assert "detail" in res.json()
    assert res.headers["X-Content-Type-Options"] == "nosniff"

    res = client.post("/api/v1/auth/captcha")
    assert res.status_code == 405
    assert "detail" in res.json()

    res = client.get("/api/v1/auth/me")
    assert res.status_code == 401
    assert res.json()["detail"] == "Authentication token required"
    assert "detail" in res.json() and "Traceback" not in res.text


def test_unhandled_exception_handler_hides_internal_details():
    request = SimpleNamespace(url=SimpleNamespace(path="/api/v1/boom"))
    response = asyncio.run(unhandled_exception_handler(request, RuntimeError("db password=SuperSecret")))
    assert response.status_code == 500
    body = json.loads(response.body)
    assert body["detail"] == "Internal server error. Please try again later."
    assert "SuperSecret" not in response.body.decode()
    assert "Traceback" not in response.body.decode()
