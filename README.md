# ScholarPulse

Student learning and performance analytics platform.


## 1. Project Summary

ScholarPulse is a full-stack web app for course management, learning materials, assessments, performance analytics, and learning recommendations.

Three roles use the app:

- Admin: manages users, courses, and system data.
- Instructor: creates courses and materials, generates and approves AI questions, builds assessments, and checks performance.
- Student: opens enrolled courses and materials, takes timed assessments, and views released results and recommendations.

One service runs the app. React is built into static files. FastAPI serves the API and the built frontend.

## 2. Objective

Build a full-stack web app where instructors manage courses, generate AI assessments, track student performance, and give learning recommendations.

## 3. Functional Requirements

| Requirement | Status |
| :--- | :--- |
| User authentication and role-based access | Done |
| Course and learning material management | Done |
| AI-generated questions from topics, difficulty, or materials | Done |
| Instructor review, edit, and approval of AI questions | Done |
| Online MCQ assessments with configurable duration and passing marks | Done |
| Automatic grading and result generation | Done |
| Dashboards, topic-wise performance, and recommendations based on scores | Done |
| Search, filtering, and reporting | Done |

## 4. Business Rules

| Rule | Status |
| :--- | :--- |
| Students see only enrolled courses | Done |
| Assessment timers continue after page refresh | Done |
| Duplicate submissions are prevented | Done |
| Correct answers stay hidden until results are released | Done |
| AI questions need instructor approval before publishing | Done |
| Performance statistics come from real database records | Done |
| Students below 50% in a topic get recommendations | Done |

## 5. Technology: Required vs Used

| Component | Required | Used |
| :--- | :--- | :--- |
| Frontend | React or Next.js | React 18.3.1, Vite 6.0.5, Tailwind CSS 3.4.17 |
| Backend | Node.js or Python | Python 3.11, FastAPI 0.115.6, Uvicorn 0.34.0 |
| Database | PostgreSQL, MySQL, or MongoDB | MySQL 8.0+ (local or managed cloud MySQL such as TiDB Cloud); SQLite for local preview and tests |
| AI | Any suitable model or API | Gemini optional; built-in zero-key engine is default |
| Version control | GitHub | GitHub |
| UI and deployment | Responsive web design; any hosting | Responsive React UI; Docker on Render |

Notes:

- Python is one of the two allowed backend languages.
- React is one of the two allowed frontend frameworks.
- MySQL is one of the three allowed databases.
- SQLite is only for local preview and tests.
- Render Free has a temporary filesystem. Production on Render must point `DATABASE_URL` to a managed MySQL database. See Section 13.
- AI works without an API key because the built-in engine is the default.

## 6. Architecture

- Frontend: React single-page app built with Vite.
- Backend: Python, FastAPI with SQLAlchemy ORM.
- Database: MySQL 8.0+ in production (local, Docker, or managed cloud MySQL), SQLite for local preview and tests.
- AI: Gemini optional. Built-in engine generates and evaluates questions when no key is set.
- Deployment: Docker image. FastAPI serves the API and built frontend on one port.
- API base path: `/api/v1`.

## 7. Directory Structure

```text
.
|-- backend/
|   |-- app/
|   |   |-- routers/          API route modules
|   |   |-- ai_service.py     Question and evaluation agents
|   |   |-- analytics_service.py
|   |   |-- auth.py           Password and token helpers
|   |   |-- config.py         Settings
|   |   |-- database.py       Database connection
|   |   |-- logging_config.py Logging and auto-purge
|   |   |-- main.py           FastAPI app and lifespan
|   |   |-- models.py         SQLAlchemy models
|   |   |-- schemas.py        Pydantic schemas
|   |   |-- security.py       CAPTCHA, lockout, sanitization
|   |   |-- seed.py           Demo data and normalization
|   |   `-- time_utils.py     Shared UTC helpers
|   |-- tests/                pytest suites and end-to-end checks
|   |-- requirements.txt      Runtime dependencies
|   |-- requirements-dev.txt  Test dependencies
|   `-- .env.example          Backend configuration template
|-- database/
|   `-- schema.sql            MySQL schema
|-- docs/
|   |-- OFFICER_DEMO_GUIDE.md
|   |-- PROJECT_OVERVIEW.md
|   |-- SECURITY.md
|   `-- SUBMISSION_CHECKLIST.md
|-- frontend/
|   |-- src/
|   |   |-- api/              API client
|   |   |-- components/       Reusable UI components
|   |   |-- context/          Auth context
|   |   `-- pages/            Role-based pages
|   |-- package.json
|   `-- .env.example          Frontend configuration template
|-- scripts/
|   |-- deploy-windows.ps1    Windows deployment script
|   `-- deploy-linux.sh       Linux deployment script
|-- INSTALLATION.md           Installation and execution guide
|-- render.yaml               Render blueprint
`-- README.md                 This document
```

## 8. Security Hardening

| # | Requirement | Implementation |
| :-: | :--- | :--- |
| 1 | Clean directory structure | `backend/app`, `backend/app/routers`, `backend/tests`, `database`, `frontend/src`, `scripts`, and `docs` are separated. Shared helpers are in `app/time_utils.py`, `app/security.py`, and `app/logging_config.py`. |
| 2 | Authentication security (lockout + CAPTCHA) | Self-hosted signed math CAPTCHA on login and registration. HMAC signature, expiry, single use. Five failed logins lock the account for 15 minutes and return HTTP 423 with `Retry-After`. Admin can unlock accounts. |
| 3 | Endpoint security | Every business endpoint needs a Bearer token except health, CAPTCHA, login, registration, and docs. Role checks use `require_roles`. Course access checks use `verify_course_access`. |
| 4 | Logging and monitoring | Rotating `app.log` and `error.log`. Secrets redacted. Old rotated files purged at startup, daily, and on demand after retention. Admin UI and API expose logs and purge. |
| 5 | Unit testing | pytest suites cover auth, CAPTCHA, lockout, token revocation, RBAC, validation, security utilities, logging, and all seven business rules. `verify_e2e.py` checks business rules directly. |
| 6 | Least privilege | Admin-only routes guard user, course, and log management. Instructors only access their own courses. Students only access enrolled courses, their own attempts, and their own results. MySQL app user has database-level rights only. |
| 7 | UI/UX standards | Reusable components in `frontend/src/components/UI.jsx` and `Charts.jsx`, shared layout, responsive tables, CAPTCHA UI, admin unlock actions, system logs page, error boundary. |
| 8 | Input validation and sanitization | Pydantic v2 schemas enforce types, email format, enums, lengths, and ranges. `sanitize_text` strips HTML tags and control characters. URLs restricted to HTTP and HTTPS. Uploads limited and stored with generated names. CSV cells protected against formula injection. |
| 9 | Session and token security | JWT access tokens carry `sub`, `role`, `email`, `type`, `ver`, `jti`, `iss`, `aud`, `iat`, and `exp`. Decoding requires issuer, audience, expiry, subject, issued-at, and `type=access`. Password changes increment `token_version`, which revokes older tokens. Tokens expire after 30 minutes by default. |
| 10 | Password and credential security | Passwords use salted bcrypt. All new and changed passwords must be 8 to 128 characters with upper, lower, number, and special character. Passwords are never returned or logged. Deployment scripts generate random database passwords and 96-character JWT secrets. |
| 11 | Database security | SQLAlchemy uses parameterized queries. Foreign keys, unique constraints, and indexes are defined. Deployment scripts create a least-privilege MySQL user. `database/schema.sql` matches the models. |
| 12 | Error handling | Consistent JSON errors for 400, 401, 403, 404, 405, 409, 422, 423, 429, and 500. Validation and unhandled exception handlers log details server-side and hide internals. Frontend has an error boundary. |
| 13 | API versioning | All API routes are under `/api/v1/...`. Health is `/api/v1/health`. Frontend default base URL is `/api/v1`. Old `/api/...` routes return 404. |
| 14 | Avoid duplicate code and unnecessary dependencies | Shared helpers and centralized API client. Runtime dependencies stay in `requirements.txt`. Test-only dependencies stay in `requirements-dev.txt`. |



## 9. AI Integration

### Generative Question Agent

- Generates MCQ questions from the selected subject only.
- Uses subject-matched topic banks.
- Avoids repeated questions by excluding existing question text.
- Shuffles options on every run.
- Marks new AI questions as pending until instructor approval.

### Evaluation Agent

- Runs after results are visible.
- Creates one evaluation per attempt.
- Returns summary, strengths, focus areas, study plan, and question feedback.
- Stores the result in the `attempt_evaluations` table.

AI works without an API key. Gemini is optional and is enabled only when `GEMINI_API_KEY` is set.

## 10. Database Design

Important tables:

- `users`
- `courses`
- `enrollments`
- `learning_materials`
- `assessments`
- `questions`
- `assessment_attempts`
- `attempt_answers`
- `attempt_evaluations`
- `student_recommendations`

Important constraints:

- Unique enrollment per student and course.
- Unique attempt per student and assessment.
- Unique answer per attempt and question.
- Unique recommendation per student and topic.
- Foreign keys between courses, materials, assessments, questions, attempts, and answers.

## 11. Demo Accounts

These fictional accounts are created automatically on an empty database when `AUTO_SEED=true`.

| Role | Name | Email | Password |
| :--- | :--- | :--- | :--- |
| Admin | Ananya Deshmukh | `admin@scholarpulse.edu` | `Admin@123` |
| Instructor | Rajesh Kulkarni | `rajesh.kulkarni@scholarpulse.edu` | `Instructor@123` |
| Instructor | Meera Nair | `meera.nair@scholarpulse.edu` | `Instructor@123` |
| Instructor | Anirudh | `anirudh@scholarpulse.edu` | `Instructor@123` |
| Student | Aarav Sharma | `aarav.sharma@gmail.com` | `Student@123` |
| Student | Priya Patel | `priya.patel@gmail.com` | `Student@123` |
| Student | Karthik Iyer | `karthik.iyer@gmail.com` | `Student@123` |
| Student | Rohan Verma | `rohan.verma@gmail.com` | `Student@123` |
| Student | Sneha Reddy | `sneha.reddy@gmail.com` | `Student@123` |
| Student | Nisha Kapoor | `nisha.kapoor@gmail.com` | `Student@123` |

Student roll numbers: `cs01`, `cs02`, `cs03` (Computer Science), `it01` (Information Technology), `ds01`, `ds02` (Data Science).

Login requires a CAPTCHA. The login page has a Select Profile option with Student, Instructor, and Admin categories.

Change or remove all demo passwords before real use.

## 12. Installation

Full installation steps are in `INSTALLATION.md`.

Quick start:

### Windows

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\deploy-windows.ps1
```

### Linux

```bash
chmod +x scripts/deploy-linux.sh
sudo ./scripts/deploy-linux.sh
```

The scripts check for Python 3.11+, Node.js 20+, and MySQL 8. They install missing tools when possible. They create the database, write secure settings, build the frontend, and start the application.

After startup, open:

- Application: `http://localhost:8000`
- Health check: `http://localhost:8000/api/v1/health`
- Swagger docs: `http://localhost:8000/docs`

## 13. Deployment Scripts
### Windows: `scripts/deploy-windows.ps1`

Checks and installs:

- Python 3.11+ using winget or the official installer.
- Node.js 20+ using winget or the official installer.
- MySQL 8.0 using an existing service or portable MySQL 8.0.40.

Main actions:

1. Finds Python and installs it if missing.
2. Finds Node.js and installs it if missing.
3. Finds MySQL on port 3306. Starts an installed service or installs portable MySQL.
4. Creates `learnanalytics_db` and the `scholarpulse_app` user with least privilege.
5. Prepares `backend/.env` and keeps existing values.
6. Creates `backend/.venv` and installs Python packages.
7. Builds the frontend with `VITE_API_URL=/api/v1`.
8. Starts FastAPI on `http://127.0.0.1:8000`.

Useful options:

- `-CheckOnly`
- `-SkipInstall`
- `-SkipStart`
- `-UseSqliteFallback`
- `-BackendPort`
- `-MysqlPort`
- `-BindHost`

### Linux: `scripts/deploy-linux.sh`

Checks and installs:

- Python 3.11+ using apt-get or dnf.
- Node.js 20+ using apt-get, dnf, or NodeSource.
- MySQL 8 using mysql-server.

Main actions:

1. Finds Python and installs it if missing.
2. Finds Node.js and installs it if missing.
3. Finds MySQL and installs or starts it if needed.
4. Creates `learnanalytics_db` and the `scholarpulse_app` user with least privilege.
5. Generates secrets and writes `backend/.env` with mode 600.
6. Creates `backend/.venv` and installs Python packages.
7. Builds the frontend with `VITE_API_URL=/api/v1`.
8. Starts FastAPI on `http://127.0.0.1:8000`.

Useful options:

- `--check-only`
- `--skip-install`
- `--skip-start`
- `--use-sqlite-fallback`
- `--port`
- `--mysql-port`
- `--bind-host`

### Render deployment: keep data on every deploy

Render Free services use a temporary filesystem. Any SQLite file inside the container is erased on each deploy, restart, and after 15 minutes without traffic. Demo data is then seeded again, and all users, courses, attempts, answers, and results are lost. This is why the live site resets.

To keep data, point the service at a managed MySQL database:

1. Create a free TiDB Cloud Starter cluster at `https://tidbcloud.com` (MySQL-compatible, no credit card).
2. Open the cluster SQL editor and run: `CREATE DATABASE learnanalytics_db;`
3. Copy the connection host, port (usually `4000`), user, and password.
4. In Render, open the `scholarpulse` service, then Environment.
5. Set `DATABASE_URL` to `mysql+pymysql://<user>:<password>@<host>:<port>/learnanalytics_db`. URL-encode special characters in the password.
6. Set `DB_SSL` to `true`.
7. Save and deploy again.

After this, data stays in the managed database across deploys and restarts. `AUTO_SEED=true` adds demo data only when the database has no users, so existing data is not replaced.

The `/api/v1/health` response shows `data_persistence` as `managed-mysql` when the external database is connected. It shows `container-file-check-disk` when production still uses a SQLite file.

Other options:

- Paid Render plan plus a persistent disk mounted at `/var/data`: set `DATABASE_URL` to `sqlite:////var/data/scholarpulse.db` and `DB_SSL` to `false`.
- Any other managed MySQL 8 provider: use its connection URL and set `DB_SSL` to `true` when it requires TLS.

Uploaded material files are stored in `UPLOAD_DIR`. On Render Free this folder is temporary. The material text and questions stay in the database, but the original uploaded file needs a persistent disk or external file storage to survive a restart.

## 14. Step-by-Step Explanation After Execution

Use this sequence to explain the running application to officers. Each step takes about one minute.

1. What the script installed
   - The script checked the machine and installed only missing tools: Python 3.11+, Node.js 20+, and MySQL 8.
   - The backend is FastAPI with SQLAlchemy. The frontend is a React app built with Vite.
   - Show `http://localhost:8000/api/v1/health` and explain that the API reports its version and database type.

2. Secure configuration
   - The script generated a strong random JWT secret and a random MySQL password.
   - Values are stored only in `backend/.env`.
   - The backend uses a MySQL application user with least privilege.

3. Clean directory structure
   - Show `backend/app`, `backend/tests`, `database`, `frontend/src`, `scripts`, and `docs`.

4. Login, CAPTCHA, and account lockout
   - Open the login page and point out the CAPTCHA image and refresh button.
   - Each CAPTCHA is signed, expires after 5 minutes, and works only once.
   - Try a wrong password 5 times to show the 15-minute lockout.
   - Explain that an Admin can unlock the account from Users.

5. Admin flow and least privilege
   - Sign in as Admin.
   - Show Overview, Users, Courses and Enrollment, System Logs, and reports.
   - Explain that every API route checks the JWT token and role.
   - A student or instructor receives HTTP 403 on admin routes. A request without a token receives HTTP 401.

6. Instructor, materials, and AI review gate
   - Sign in as Instructor.
   - Upload a material and show extracted study text.
   - Generate AI questions and show that every question starts as Pending.
   - Try to publish an assessment with pending AI questions and show the HTTP 400 warning.
   - Approve all pending questions and publish successfully.

7. Student exam rules
   - Sign in as Student.
   - Show that only enrolled courses appear.
   - Open a published assessment, answer a question, and refresh the page.
   - The timer continues from the server value and the saved answer is restored.
   - Submit the assessment. Try to submit again or start again. The API returns HTTP 409.
   - Open the result before release. The score, answer key, and explanations are hidden.

8. Results release, analytics, and recommendations
   - Sign in as Instructor and release results.
   - Sign in as Student and open the result.
   - Score, topic breakdown, correct answers, and explanations are now visible.
   - The Study Plan shows recommendations for topics below 50%.

9. Logging, errors, and API quality
   - Show the System Logs page.
   - Point out login events, validation warnings, and role-denial warnings.
   - Explain that old rotated log files are deleted automatically after the retention period.
   - Open a wrong API path or invalid request and show the clean JSON error.
   - Open `/docs` and show that all routes are under `/api/v1`.

10. Tests and evidence
    - Mention the test commands from Section 15.
    - Explain that tests run against an isolated temporary SQLite database with CAPTCHA enabled.

11. Next actions before real use
    - Change demo passwords.
    - Set `GEMINI_API_KEY` if live LLM output is wanted.
    - Never commit `backend/.env` or `frontend/.env`.

## 15. Testing

Backend tests:

```bash
cd backend
python -m pytest
python tests/verify_e2e.py
```

Frontend build:

```bash
cd frontend
npm run build
```

The backend test suite includes 52 tests. The end-to-end script includes 10 suites.

## 16. Configuration Reference

Important backend settings in `backend/.env`:

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `ENVIRONMENT` | `production` in deployed `.env` | Set `production` to enforce the strong JWT secret guard |
| `DATABASE_URL` | MySQL URL | Database connection string. On Render, set it to a managed MySQL URL |
| `DB_SSL` | `false` | Set `true` when the managed MySQL database requires TLS (TiDB Cloud and most cloud MySQL services) |
| `DB_SSL_CA` | blank | Optional CA certificate file path for TLS verification |
| `DB_SSL_VERIFY` | `true` | Set `false` only when the provider gives no verifiable hostname |
| `JWT_SECRET_KEY` | Random per deployment | HMAC signing key, minimum 32 characters |
| `JWT_ACCESS_EXPIRE_MINUTES` | `30` | Access token lifetime |
| `BCRYPT_ROUNDS` | `12` | Password hashing cost |
| `MAX_FAILED_LOGIN_ATTEMPTS` | `5` | Wrong passwords before lockout |
| `ACCOUNT_LOCKOUT_MINUTES` | `15` | Lockout duration |
| `ENFORCE_CAPTCHA` | `true` | CAPTCHA on login and student sign-up |
| `CAPTCHA_TTL_SECONDS` | `300` | CAPTCHA lifetime |
| `AUTH_RATE_LIMIT_PER_MIN` | `20` | Login and registration requests per IP per minute |
| `AI_RATE_LIMIT_PER_MIN` | `15` | AI generation requests per IP per minute |
| `CORS_ORIGINS` | Local app URLs | Comma-separated allowed browser origins |
| `LOG_DIR` | `logs` | Log folder |
| `LOG_RETENTION_DAYS` | `7` | Auto-purge age for rotated logs |
| `UPLOAD_DIR` | `uploads` | Upload storage folder |
| `GEMINI_API_KEY` | blank | Optional AI provider key |
| `GEMINI_MODEL` | `gemini-2.0-flash` | Optional AI model name |
| `AUTO_SEED` | `true` | Seed demo data on first start with an empty database. Existing data is not replaced |

Frontend setting in `frontend/.env`:

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `VITE_API_URL` | `/api/v1` | Backend API base URL |

## 17. Known Limitations

- CAPTCHA nonces and rate-limit counters are kept in process memory. They reset on restart and are not shared across multiple worker processes.
- Access tokens are stored in browser local storage. HttpOnly cookies with CSRF protection would be stronger.
- There are no refresh tokens. After 30 minutes, the user signs in again.
- Demo accounts use documented passwords for evaluation.
- The automatic deployment scripts were checked in check mode and syntax-checked. A full installation of MySQL, Python, and Node was not executed on the build machine.

## 18. Assumptions

- The evaluator has internet access during first installation.
- MySQL 8.0 is available or can be installed by the deployment script.
- The backend and frontend run on the same origin in the default deployment.
- Demo data is acceptable for evaluation.
- The built-in AI engine is acceptable when no Gemini key is provided.

## 19. Response to the PDF Mandatory Submission Requirements

| PDF requirement | Project response |
| :--- | :--- |
| Full name and roll number | Kethinedi Hemanth Sathyanarayana, 2311cs040086 |
| Public GitHub repository URL with complete source code and README containing installation and execution instructions | This README and `INSTALLATION.md` provide installation and execution instructions |
| Working deployed application URL and test login credentials for all three roles | Deployed URL placeholder above; demo accounts listed in Section 11 |
| Requirement completion checklist, AI usage declaration, and known limitations | Sections 3, 4, 17, and 20 |
| Demonstration video link, maximum 15 minutes, with audio narration | Video URL placeholder above; `docs/SUBMISSION_CHECKLIST.md` contains a 15-minute demo structure |
| All links accessible to evaluators | Verify links before submission |
| Deployed application, including AI functionality, works without personal API keys or paid subscriptions | Built-in zero-key AI engine is the default |

## 20. AI Usage Declaration

AI tools were used during development for code generation, refactoring, test generation, and documentation support. All generated code was reviewed, tested, and integrated manually. The final application includes a built-in AI question and evaluation engine so that evaluators do not need a personal API key.

## 21. Evaluation Criteria Alignment

| Evaluation criterion | Project evidence |
| :--- | :--- |
| Functional correctness | All required features and business rules are implemented |
| Completeness | Admin, instructor, and student flows are implemented |
| Instruction compliance | API versioning, documentation, deployment scripts, and demo data are included |
| Usability | Reusable UI components, responsive layout, clear navigation |
| Reliability | Error handling, logging, lockout, duplicate submission prevention, timer persistence |
| Full-stack implementation | React frontend, FastAPI backend, MySQL/SQLite database |
| AI integration | Generative question agent and evaluation agent with zero-key fallback |
| Documentation | README, INSTALLATION.md, and docs folder |
| Demonstration quality | Officer demo guide and 15-minute video structure |
| Individual technical competency | Tests, security controls, and clean architecture |

## 22. Troubleshooting

See `INSTALLATION.md` Section 8 for detailed troubleshooting.

Common checks:

- Health check returns `"status": "ok"`.
- Swagger page lists endpoints under `/api/v1/...`.
- Login page loads with a CAPTCHA image.
- Backend is running on the configured port.
- `CORS_ORIGINS` matches the frontend origin when they are separate.

