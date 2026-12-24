# Officer Explanation & Demo Guide

Use this guide after running `scripts/deploy-windows.ps1` (Windows) or `scripts/deploy-linux.sh` (Linux). It gives a step-by-step explanation for officers and a 15-minute demo plan.

## A. Explain what the deployment script did (2 minutes)

1. **Environment check and auto-install**
   - The script checked for Python 3.11+, Node.js 20+, and MySQL 8.
   - It installed only the missing tools:
     - Windows: `winget` or official installers; portable MySQL 8.0.40 when MySQL is missing.
     - Linux: `apt-get`/`dnf`, with NodeSource 20.x or deadsnakes Python when needed.
2. **Database setup**
   - It created `learnanalytics_db`.
   - It created the MySQL application user `scholarpulse_app` with least privilege (no `DROP`, `GRANT`, `FILE`, `SUPER`, or global rights).
3. **Secrets**
   - It generated a random database password and a 96-character JWT secret and wrote them to `backend/.env`.
   - The `.env` file is ignored by Git and is never sent to the browser.
4. **Dependencies and UI build**
   - Python packages were installed into `backend/.venv`.
   - React was built into `frontend/dist` with `VITE_API_URL=/api/v1`.
5. **Start**
   - FastAPI serves both the built UI and the versioned API at `http://localhost:8000`.
   - Health check: `http://localhost:8000/api/v1/health`.
   - API docs: `http://localhost:8000/docs`.

## B. Show the running application (15 minutes)

### 1. Login page and CAPTCHA (1 minute)
- Open `http://localhost:8000`.
- Point out the math CAPTCHA image. Explain: signed with HMAC, expires after 5 minutes, single use.
- Click the refresh icon to show a new CAPTCHA.
- Mention: after 5 wrong passwords, the account locks for 15 minutes (HTTP 423 with `Retry-After`).

### 2. Admin role (3 minutes)
Sign in with `admin@scholarpulse.edu` / `Admin@123`.

- **Overview:** counts and scores come from SQL queries.
- **Users:** show role badges, active/inactive status, locked badge, and unlock icon. Explain that Admin can unlock a locked account.
- **Courses & Enrollment:** show course creation, enrollment, and removal.
- **System Logs:** show INFO/WARNING/ERROR entries, filters, search, storage size, retention days (7), and **Purge old logs**. Explain automatic rotation and auto-purge, and that secrets are redacted.
- **Security point:** a student or instructor account gets HTTP 403 on admin endpoints. No token gives HTTP 401.

### 3. Instructor role and AI review gate (4 minutes)
Sign out, then sign in with `instructor@scholarpulse.edu` / `Instructor@123`.

- **My Courses:** show a course and its materials. Upload a small TXT/PDF/MD file or add a note. Show that another instructor (`meera.nair@scholarpulse.edu`) cannot open this course.
- **AI Question Studio:** pick a topic or material, generate a few MCQs, and show that each question is **Pending** and marked AI-generated.
- **Assessments:** open an assessment with pending AI questions and try **Publish**. It fails with HTTP 400. This is the mandatory instructor review rule.
- Click **Approve all pending**, then **Publish** again. It succeeds.
- Point out that AI generation works without an API key using the built-in engine, and uses Gemini when `GEMINI_API_KEY` is set.

### 4. Student role and exam rules (4 minutes)
Sign out, then sign in with `student@scholarpulse.edu` / `Student@123`.

- **My Courses:** only the three enrolled courses appear. DS402 (Applied Machine Learning) is absent. Direct access returns HTTP 403.
- Open a published assessment. Answer one question and reload the page. The timer continues and the saved answer is restored from the server.
- Submit. Try to submit again or start again. Both return HTTP 409 (duplicate prevention).
- Open the result before release. The score, answer key, and explanations are hidden.
- **Study Plan:** show topics below 50% with recommended materials from the course.

### 5. Release results and re-check student view (2 minutes)
- Sign in as Instructor again and release results for that assessment.
- Sign in as Student again. The result now shows the score, topic breakdown, correct answers, and explanations.
- Sign in as Instructor or Admin and download the CSV report from **Reports & Export**. Explain that cells beginning with `=`, `+`, `-`, or `@` are neutralized.

### 6. Code and quality walkthrough (1 minute)
- Root folders: `backend/app`, `backend/tests`, `database`, `docs`, `frontend/src`, `scripts`.
- API versioning: all routes are under `/api/v1`; old `/api/...` paths return 404.
- Errors: invalid requests return clean JSON (400/401/403/404/409/422/423/429/500) without stack traces.
- Tests: `cd backend && python -m pytest` (51 tests) and `python tests/verify_e2e.py` (10 suites). Explain that tests use a temporary SQLite database with CAPTCHA enforced.

## C. Questions officers may ask

| Question | Short answer |
| :--- | :--- |
| Where are passwords stored? | As salted bcrypt hashes with cost 12. Plain passwords are never stored or logged. |
| What stops a student from reading answers from the API? | The attempt session schema omits `correct_option` and `explanation`; the result endpoint strips them until `results_released` is true. |
| What stops a student from opening another course? | `verify_course_access()` checks enrollment for every course, material, assessment, attempt, and download request. |
| What stops duplicate submissions? | The API checks `status` and returns 409, and MySQL has `UNIQUE(assessment_id, student_id)`. A race is resolved with the existing attempt. |
| How are old sessions invalidated? | Changing a password as Admin increments `token_version`; older JWTs fail with 401. |
| How is the database protected? | Least-privilege app user created by the script, parameterized SQLAlchemy queries, foreign keys, unique constraints, and least-privilege local connections. |
| What happens to old logs? | Rotating files are purged at startup, daily, and on demand after `LOG_RETENTION_DAYS` (default 7 days). |
| Does AI need a paid key? | No. Gemini is optional; the built-in NLP/domain engine handles generation when no key is set. |
| Is it ready for the internet? | Set real `CORS_ORIGINS`, deploy MySQL/FastAPI/React, use HTTPS, change demo passwords, and keep `.env` secret. |

## D. Final checklist before submission

- [ ] Change demo passwords or make clear they are evaluation data.
- [ ] Confirm `git status` does not show `.env`, databases, logs, uploads, or build output.
- [ ] Update candidate name, roll number, GitHub repo, live URL, and video link in `README.md`.
- [ ] Run `python -m pytest` and `python tests/verify_e2e.py` in `backend/`.
- [ ] Run `npm run build` in `frontend/`.
- [ ] Check `http://localhost:8000/api/v1/health` returns `"status": "ok"`.
