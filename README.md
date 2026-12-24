# ScholarPulse — Student Learning & Performance Analytics Platform

A full-stack web application built for the **DIGIT IT Technical Assignment (December 2026)** using **React (Vite + Tailwind CSS)**, **Python FastAPI**, **MySQL 8.0+**, and **AI-powered MCQ generation (Gemini API + Zero-Key Built-in NLP Engine)**.

> **Candidate Details (Update before submission):**
> - **Full Name:** `<Your Full Name>`
> - **Roll Number:** `<Your Roll Number>`
> - **GitHub Repository:** `<Add public GitHub repo URL>`
> - **Live Deployed URL:** `<Add deployed URL>`
> - **Demonstration Video (<=15 min):** `<Add Loom/YouTube/Drive link>`

**Documentation:** [Installation Guide](INSTALLATION.md) · [Security Notes](docs/SECURITY.md) · [Officer Demo Guide](docs/OFFICER_DEMO_GUIDE.md) · [Submission Checklist](docs/SUBMISSION_CHECKLIST.md)

---

## Quick Start (Automatic Deployment)

The deployment scripts check for Python 3.11+, Node.js 20+, and MySQL 8.x. They install missing software automatically when possible, create the MySQL database and a least-privilege application user, generate strong random secrets, build the React UI, and start FastAPI serving both UI and API.

**Windows (PowerShell, from the project root):**

```powershell
# Optional: check only, changes nothing
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\deploy-windows.ps1 -CheckOnly

# Full automatic deployment
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\deploy-windows.ps1
```

**Linux (Debian/Ubuntu or RHEL/Fedora family):**

```bash
chmod +x scripts/deploy-linux.sh
./scripts/deploy-linux.sh --check-only   # optional, changes nothing
sudo ./scripts/deploy-linux.sh           # full automatic deployment
```

Open **http://localhost:8000**. See [INSTALLATION.md](INSTALLATION.md) for prerequisites, options, troubleshooting, and the step-by-step officer explanation.

---

## Demo Test Credentials

All accounts are automatically seeded on an empty database when `AUTO_SEED=true`:

| Role | Email | Password | What to Test |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin@scholarpulse.edu` | `Admin@123` | Manage students, instructors, courses, enrollments, unlock accounts, system logs, global analytics & CSV exports |
| **Instructor** | `instructor@scholarpulse.edu` | `Instructor@123` | Upload PDF/TXT/notes, AI Question Studio, approve/reject gate, release/hide results, reports |
| **Student** | `student@scholarpulse.edu` | `Student@123` | Enrolled-only courses, persistent timer exam, hidden answers rule, `<50%` study plan |

Login and student sign-up require a single-use math **CAPTCHA** (click the refresh icon next to the image to get a new challenge).

*(Additional fictional accounts exist in `backend/app/seed.py` for richer analytics charts: `meera.nair@scholarpulse.edu`, `priya.patel@scholarpulse.edu`, `rohan.verma@scholarpulse.edu`, `sneha.reddy@scholarpulse.edu`, `karthik.iyer@scholarpulse.edu`, `nisha.kapoor@scholarpulse.edu`.)*

---

## Clean Project Structure

```
.
├── backend/
│   ├── app/
│   │   ├── routers/            # auth, admin, courses, assessments, attempts, analytics
│   │   ├── auth.py             # bcrypt, JWT claims, RBAC, enrollment checks
│   │   ├── security.py         # CAPTCHA, rate limiter, sanitization, password policy
│   │   ├── logging_config.py   # rotating logs, secret masking, auto-purge, log viewer
│   │   ├── ai_service.py       # Gemini + built-in NLP fallback
│   │   ├── analytics_service.py
│   │   ├── models.py           # SQLAlchemy models (lockout + token_version fields)
│   │   ├── schemas.py          # Pydantic v2 validation schemas
│   │   ├── config.py           # environment settings and production guard
│   │   ├── time_utils.py       # single shared UTC helper
│   │   └── main.py             # FastAPI app, middleware, error handlers, static UI serving
│   ├── tests/                  # pytest suite (51 tests) + verify_e2e.py
│   ├── requirements.txt        # runtime dependencies only
│   ├── requirements-dev.txt    # test dependencies (pytest)
│   ├── pytest.ini
│   └── .env.example
├── database/schema.sql         # MySQL 8.0 DDL with constraints and indexes
├── docs/                       # SECURITY.md, OFFICER_DEMO_GUIDE.md, SUBMISSION_CHECKLIST.md
├── frontend/src/
│   ├── api/client.js           # central API client, Bearer injection, 401 handling
│   ├── components/             # UI.jsx, Charts.jsx, Layout.jsx, ProtectedRoute.jsx, ErrorBoundary.jsx
│   ├── context/AuthContext.jsx
│   └── pages/                  # login, admin, instructor, student pages
├── scripts/
│   ├── deploy-windows.ps1      # Windows one-command deployment
│   └── deploy-linux.sh         # Linux one-command deployment
├── INSTALLATION.md
├── docker-compose.yml
├── render.yaml
└── README.md
```

---

## Architecture Overview

```
React SPA (Vite + Tailwind + Recharts)
        │  JWT Bearer REST API (/api/v1/*)
        ▼
FastAPI Backend (Python 3.11+ + SQLAlchemy 2.0 + Pydantic v2)
  ├── security.py           → CAPTCHA, rate limiting, sanitization, password policy
  ├── auth.py               → bcrypt hashing, JWT claims/issuer/audience/token version, RBAC
  ├── logging_config.py     → rotating app/error logs with secret masking + auto-purge
  ├── ai_service.py         → Gemini API + Built-in NLP / material-grounded fallback
  ├── analytics_service.py  → SQL aggregations + <50% recommendation engine
  └── routers/              → auth, admin, courses, assessments, attempts, analytics
        │  PyMySQL (primary) / SQLite (offline preview fallback)
        ▼
MySQL 8.0+ Database (database/schema.sql)
  users, courses, enrollments, learning_materials, assessments,
  questions, assessment_attempts, attempt_answers, learning_recommendations
```

The production React build (`frontend/dist`) is served by FastAPI from the same origin. During development, Vite (`npm run dev`) proxies `/api` requests to `http://127.0.0.1:8000`.

---

## Database Schema (MySQL 8.0)

Full DDL with foreign keys, composite indexes, and uniqueness constraints is available in [`database/schema.sql`](database/schema.sql). The `users` table includes `failed_login_attempts`, `locked_until`, and `token_version`.

Key integrity guarantees enforced at the database layer:
- `uq_enrollment_course_student` — prevents duplicate course enrollments.
- `uq_attempt_assessment_student` — **blocks duplicate assessment submissions** even under race conditions.
- `uq_answer_attempt_question` — ensures one autosaved response per question per attempt.
- `uq_rec_student_course_topic` — maintains one study recommendation per weak topic per student.

---

## AI Question Generation (Zero API Key Required)

Requirement 6 specifies that evaluators must **not** need personal API keys or paid subscriptions. ScholarPulse uses a two-tier provider strategy inside `backend/app/ai_service.py`:

1. **Primary (when `GEMINI_API_KEY` is configured):** Calls Google Gemini (`gemini-2.0-flash`) with strict JSON schema instructions grounded in topic, difficulty, and uploaded material text.
2. **Automatic Fallback (Zero-Key Mode):** Runs a built-in deterministic **NLP & Domain Engine** that:
   - Parses uploaded `.pdf`, `.txt`, `.md`, or pasted lecture notes to extract definitions and fill-in-the-blank MCQs with vocabulary-matched distractors.
   - Supplements from a curated CS/DBMS/React/Python/DSA/ML question bank calibrated by difficulty.
   - Displays the exact generation source badge (`Gemini AI` vs `Built-in NLP Engine`) on every question.

Every AI-generated question enters **`pending`** status and **must** be approved or rejected by an instructor before the assessment can be published.

---

## Manual Setup (without deployment scripts)

Use Python 3.11+ (not older 3.10 beta builds).

1. **Database:** create a MySQL 8.0 database and user, then import `database/schema.sql` if you want explicit DDL (the app also creates tables at startup):
   ```bash
   mysql -u root -p < database/schema.sql
   ```
2. **Backend:**
   ```bash
   cd backend
   python -m venv .venv
   # Windows: .venv\Scripts\activate   |   Linux/macOS: source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env
   # Edit backend/.env: set DATABASE_URL, JWT_SECRET_KEY, CORS_ORIGINS
   python run.py
   ```
   Backend runs at `http://localhost:8000`; health at `/api/v1/health`; Swagger docs at `/docs`.
3. **Frontend (development):**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   Frontend runs at `http://localhost:5173` and proxies `/api` to `http://127.0.0.1:8000`.

### Docker Compose

```bash
docker compose up --build
```
- Frontend: `http://localhost:3000`
- Backend API docs: `http://localhost:8000/docs`
- MySQL: `localhost:3306` (`learnanalytics_db`)

---

## Cloud Deployment Guide

1. **MySQL Database:** Create a MySQL 8.0 instance on Aiven, Railway, or another provider; run `database/schema.sql` and create a least-privilege database user.
2. **Backend (FastAPI):** Deploy `backend/` on Render or Railway. Build: `pip install -r requirements.txt`; start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`; health check: `/api/v1/health`. Set `DATABASE_URL`, `JWT_SECRET_KEY`, `CORS_ORIGINS`, `ENVIRONMENT=production`, `AUTO_SEED=true` (optional `GEMINI_API_KEY`).
3. **Frontend (React):** Deploy `frontend/` on Vercel or Netlify with `VITE_API_URL=https://<your-backend-url>/api/v1`.

---

## Hardening Implemented (14 Areas)

| # | Area | Summary |
| :-: | :--- | :--- |
| 1 | Clean structure | Role-based routers, centralized frontend API client/UI components, shared `time_utils`, unused settings removed. |
| 2 | Authentication security | Signed single-use math CAPTCHA on login and sign-up; account lockout after 5 failed attempts for 15 minutes (HTTP 423); admin unlock button/API. |
| 3 | Endpoint security | All business routes require authentication, role checks, and course/enrollment authorization. |
| 4 | Logging & monitoring | Rotating INFO/WARNING/ERROR logs with secret redaction; automatic purge after `LOG_RETENTION_DAYS` (startup, daily, and manual); Admin **System Logs** page and API. |
| 5 | Unit testing | 51 pytest tests covering auth, CAPTCHA, lockout, token revocation, RBAC, validation, versioning, security utilities, logging, and seven business rules over HTTP. |
| 6 | Least privilege | Strict Admin/Instructor/Student separation; MySQL app user grants limited to the app schema (no DROP/GRANT/FILE/SUPER). |
| 7 | UI/UX standards | Reusable `UI.jsx`/`Charts.jsx` components, consistent layout, CAPTCHA refresh, locked badge/unlock, System Logs page, `ErrorBoundary`. |
| 8 | Input validation & sanitization | Strict Pydantic limits/enums, HTML/control-char stripping, http(s)-only URLs, chunked 10 MB uploads, path containment, CSV formula neutralization. |
| 9 | Session & token security | JWT `iss`, `aud`, `jti`, `type`, `ver`, `iat`, `exp` claims validated; `token_version` revokes old sessions on password reset; inactive users rejected. |
| 10 | Password security | bcrypt cost 12 (configurable), strong policy for all new/changed passwords, random deployment secrets, production weak-secret startup guard. |
| 11 | Database security | Parameterized SQLAlchemy queries, foreign keys, unique constraints, indexes, least-privilege app user created by deployment scripts. |
| 12 | Error handling | Consistent JSON errors for 400/401/403/404/409/422/423/429/500; safe generic 500 body; custom validation handler; frontend error boundary. |
| 13 | API versioning | All API routes under `/api/v1`; health at `/api/v1/health`; old `/api/...` paths return 404. |
| 14 | No duplicate code/deps | Shared helpers/modules; runtime deps in `requirements.txt`; pytest isolated in `requirements-dev.txt`. |

See [docs/SECURITY.md](docs/SECURITY.md) for details and trade-offs.

---

## Key API Endpoints (v1)

| Method | Endpoint | Role | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Public | Health and version check |
| `GET` | `/api/v1/auth/captcha` | Public | Get signed single-use CAPTCHA |
| `POST` | `/api/v1/auth/login` | Public + CAPTCHA | Authenticate and issue JWT; lockout 423 after 5 failures |
| `POST` | `/api/v1/auth/register` | Public + CAPTCHA | Student self-registration (always student role) |
| `GET` | `/api/v1/auth/me` | Authenticated | Current profile |
| `GET/POST/PUT/DELETE` | `/api/v1/admin/users` | Admin | Manage users |
| `POST` | `/api/v1/admin/users/{id}/unlock` | Admin | Clear lockout and failed counters |
| `GET` | `/api/v1/admin/system/logs`, `/stats` | Admin | View recent logs and storage stats |
| `POST` | `/api/v1/admin/system/logs/purge` | Admin | Delete expired rotated logs |
| `GET/POST/PUT/DELETE` | `/api/v1/courses` | Scoped | Course CRUD, enrollment, materials, uploads/downloads |
| `POST` | `/api/v1/assessments/ai-generate` | Instructor/Admin | Generate draft AI questions (`pending`) |
| `PATCH` | `/api/v1/assessments/questions/{id}/review` | Instructor/Admin | Approve or reject a question |
| `POST` | `/api/v1/assessments/{id}/publish` | Instructor/Admin | Publish gate (blocks pending AI questions) |
| `POST` | `/api/v1/assessments/{id}/toggle-release` | Instructor/Admin | Release or hide student results & answers |
| `POST` | `/api/v1/attempts/start/{assessment_id}` | Student | Start or resume attempt with persistent timer |
| `POST` | `/api/v1/attempts/{attempt_id}/answer` | Student | Autosave answer, return server remaining seconds |
| `POST` | `/api/v1/attempts/{attempt_id}/submit` | Student | Submit and grade (409 on duplicate) |
| `GET` | `/api/v1/attempts/{attempt_id}/result` | Scoped | Review (answer key hidden until release) |
| `GET` | `/api/v1/analytics/student/dashboard` | Student | KPIs, topic mastery, trend, <50% recommendations |
| `GET` | `/api/v1/analytics/instructor/dashboard` | Instructor/Admin | Class averages, distribution, at-risk alerts |
| `GET` | `/api/v1/analytics/reports/export-csv` | Instructor/Admin | Filtered CSV report with formula protection |

---

## Verification Performed

- **pytest suite:** 51 tests passed (`python -m pytest` from `backend/`), covering CAPTCHA, lockout, admin unlock, password-reset token revocation, JWT claim/expiry/tamper checks, endpoint auth matrix, RBAC denials, cross-instructor/cross-student isolation, validation and XSS/URL/CSV sanitization, rate limiting, logging and log purge, API versioning, error handling, and all seven business rules over HTTP.
- **End-to-end script:** `python tests/verify_e2e.py` passed 10/10 suites (seed, MySQL 8 DDL compilation, auth with CAPTCHA, all seven business rules, AI generation with material grounding, analytics, CSV export, assessment editing).
- **Frontend:** `npm run build` completed successfully (production bundle in `frontend/dist`).
- **MySQL:** `database/schema.sql` imports cleanly into MySQL 8.0 with all 9 tables; SQLAlchemy MySQL DDL compilation passed. An earlier HTTP integration suite (94 checks) passed against MySQL 8.0.40. The post-hardening pytest and e2e runs above used isolated SQLite test databases; the full MySQL run was not repeated after the v1/CAPTCHA changes in this workspace.
- **Deployment scripts:** `scripts/deploy-windows.ps1` and `scripts/deploy-linux.sh` passed syntax checks and `-CheckOnly`/`--check-only` runs on the build machine. Full package installation (Python/Node/MySQL) was not executed on the build machine to avoid changing it.

---

## Assumptions & Known Limitations

- **Assumptions:** Public self-registration assigns the `student` role; instructors and admins are provisioned by an Admin. One attempt is allowed per student per published assessment. Topic mastery `< 50%` is evaluated across graded and released assessments to avoid leaking unreleased performance details. Dashboard statistics count released results for students; instructors and admins can see all graded attempts. Existing seeded passwords are checked normally; the strength policy applies to new and changed passwords.
- **Known Limitations:**
  - Single-choice MCQs are supported (no multi-select or free-text grading).
  - Uploads extract text from text-based PDFs (`.pdf`), `.txt`, and `.md` up to 10 MB; scanned image PDFs would need OCR.
  - Local file storage (`backend/uploads/`) is used; multi-instance hosting should use object storage.
  - Email notifications are not configured.
  - Access tokens expire after 30 minutes by default; there is no refresh-token rotation, so users sign in again after expiry. Password reset by an Admin revokes old tokens immediately.
  - CAPTCHA nonces and rate limits are in-process memory (single worker). Use Redis for multi-worker deployments.
  - Demo accounts use documented passwords for evaluation; change them before real use.

---

## AI Usage Declaration

During development, AI coding assistance was used to accelerate scaffolding, UI polish, and code review. All architectural decisions, MySQL schema design, business-rule enforcement logic, authentication flow, and testing were reviewed and understood individually by the candidate. At runtime, the application integrates Google Gemini API (`gemini-2.0-flash`) with a self-contained deterministic NLP/domain fallback so evaluators never require an API key.
