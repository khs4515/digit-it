# ScholarPulse Installation Guide

This guide shows how to install and run ScholarPulse on Windows or Linux with one script. The script checks the machine for Python, Node.js, and MySQL. If a tool is missing, the script installs it when possible. Then it creates the database, writes secure settings, builds the React user interface, and starts the application.

---

## 1. Prerequisites

| Item | Requirement | Notes |
| :--- | :--- | :--- |
| Operating system | Windows 10/11 (64-bit) or Linux (Debian/Ubuntu, RHEL/Fedora family) | macOS manual setup is possible with Python 3.11+, Node 20+, MySQL 8. |
| Internet | Required during first install | Downloads Python, Node.js, MySQL, Python packages, and npm packages. |
| Permissions | Windows: normal user (admin recommended for Windows service). Linux: `sudo` access. | Package installation needs administrator rights. |
| Disk space | About 2.5 GB free | Portable MySQL (Windows) and `node_modules` use most of this space. |
| Ports | `8000` (web app), `3306` (MySQL) free | Change with `-BackendPort`/`-MysqlPort` (Windows) or `--port`/`--mysql-port` (Linux). |
| Optional | Google Gemini API key | Leave blank to use the built-in offline question engine. |

The scripts automatically check and install what is missing:

| Software | Minimum version | Windows install method | Linux install method |
| :--- | :--- | :--- | :--- |
| Python | 3.11+ | `winget` or official python.org installer | `apt`/`dnf`, with deadsnakes PPA on older Ubuntu |
| Node.js + npm | Node.js 20+ | `winget` or official nodejs.org MSI | `apt`/`dnf`, with NodeSource 20.x repository fallback |
| MySQL | 8.0 | Existing server/service, or portable MySQL 8.0.40 ZIP | `mysql-server` package and service |
| Python packages | `backend/requirements.txt` | Installed into `backend/.venv` | Installed into `backend/.venv` |
| Frontend packages | `frontend/package.json` | `npm ci` + `npm run build` | `npm ci` + `npm run build` |

---

## 2. Windows Deployment

Open PowerShell in the project root folder (the folder that contains `scripts`, `backend`, and `frontend`).

### Step 1: Check the environment (optional, changes nothing)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\deploy-windows.ps1 -CheckOnly
```

This is a read-only check. It reports Python, Node.js, MySQL service status, and whether the `mysql` client exists. It starts no services, installs nothing, and changes no files (including `backend/.env`).

### Step 2: Run the automatic deployment

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\deploy-windows.ps1
```

The script does these steps in order:

1. Finds Python 3.11+. If it is missing, installs Python 3.12.
2. Finds Node.js 20+. If it is missing, installs Node.js LTS.
3. Finds MySQL on port 3306. If no server is running, starts an installed MySQL service. If MySQL is not installed, downloads portable MySQL 8.0.40 into `%LOCALAPPDATA%\ScholarPulse` (or `%ProgramData%\ScholarPulse` when run as Administrator), initializes it, and starts it.
4. Creates database `learnanalytics_db` and a MySQL application user `scholarpulse_app`. The application user can only work inside this database. It has no `DROP`, `GRANT`, `FILE`, `SUPER`, or global privileges. A new portable MySQL instance also gets a random root password saved in `mysql-root-password.txt` in the same install folder. The script verifies root login with the new password after `ALTER USER`. It never changes the root account of an existing manual MySQL server.
5. Prepares `backend/.env`. On a rerun, existing values and secrets (manual or generated) are kept. Missing keys are added, and the script makes a timestamped backup only when the file changes. Strong random JWT and database secrets are generated only for new or missing values, or when you pass explicit database parameters.
6. Creates `backend/.venv` with Python 3.11+ and installs `backend/requirements.txt`.
7. Runs `npm ci` and `npm run build` in `frontend/` with `VITE_API_URL=/api/v1`.
8. Starts FastAPI on `http://127.0.0.1:8000`. FastAPI serves both the API and the built React interface.

### Step 3: Open the application

| Item | Address |
| :--- | :--- |
| Application | http://localhost:8000 |
| API health check | http://localhost:8000/api/v1/health |
| Swagger API docs | http://localhost:8000/docs |
| ReDoc | http://localhost:8000/redoc |

### Windows options

| Option | Purpose |
| :--- | :--- |
| `-CheckOnly` | Read-only report. Starts no services, installs nothing, and changes no files. |
| `-SkipInstall` | Fail if software is missing instead of installing it. |
| `-SkipStart` | Prepare everything, but do not start the server. |
| `-UseSqliteFallback` | Preview only: use SQLite if MySQL cannot be started. |
| `-BackendPort 8080` | Use another web port (default 8000). |
| `-MysqlPort 3307` | Use another MySQL port (default 3306). |
| `-BindHost 0.0.0.0` | Allow other computers on the local network to connect. Default is local only. |
| `-DbName`, `-DbUser`, `-DbPassword` | Set custom database name, application user, or password. Explicit database parameters override the matching value stored in `DATABASE_URL`; other `.env` values are kept. |
| `-MysqlRootPassword "..."` | Root password for an existing MySQL server when needed. |

**Rerun safety (Windows):** Run the script again at any time. It keeps existing `backend/.env` values, including `DATABASE_URL`, `JWT_SECRET_KEY`, and `CORS_ORIGINS`. If the existing database login works, the script skips database changes. If `DATABASE_URL` points to SQLite or a remote MySQL host, the script keeps it and skips local MySQL setup. A backup is created only when missing keys are added or an explicit database override updates `DATABASE_URL`.

Example with another port and no server start:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\deploy-windows.ps1 -BackendPort 8080 -SkipStart
```

### Start the server again later

From the project folder:

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Press `Ctrl+C` to stop the server.

If the portable MySQL server was started in the background, it runs as long as the process is alive. On a new login session, run the deployment script again or start the portable `mysqld.exe` from `%LOCALAPPDATA%\ScholarPulse\mysql-8.0.40-winx64\bin` with the same `--basedir`, `--datadir`, `--port`, and `--bind-address` values.

---

## 3. Linux Deployment

Supported package managers: `apt-get` (Debian/Ubuntu) and `dnf`/`yum` (RHEL/Fedora). Use a normal user with `sudo` rights, or run as root.

### Step 1: Check the environment (optional, changes nothing)

```bash
chmod +x scripts/deploy-linux.sh
./scripts/deploy-linux.sh --check-only
```

### Step 2: Run the automatic deployment

```bash
sudo ./scripts/deploy-linux.sh
```

Or, as a normal user with `sudo` rights:

```bash
./scripts/deploy-linux.sh
```

The script does these steps in order:

1. Finds Python 3.11+. If it is missing, installs it with `apt-get`/`dnf`. On older Ubuntu it adds the deadsnakes PPA for Python 3.12.
2. Finds Node.js 20+. If it is missing or older, installs it. If the distribution package is older than 20, the script adds the official NodeSource 20.x repository.
3. Finds MySQL on port 3306. If needed, installs `mysql-server`, enables it with `systemctl`, and starts it.
4. Creates database `learnanalytics_db` and MySQL application user `scholarpulse_app` with least privilege inside that database only (no `DROP`, `GRANT`, `FILE`, `SUPER`, or global privileges).
5. Generates strong random JWT and database secrets and writes `backend/.env` with mode `600`. An old `.env` is backed up with a timestamp.
6. Creates `backend/.venv` with Python 3.11+ and installs `backend/requirements.txt`.
7. Runs `npm ci` and `npm run build` in `frontend/` with `VITE_API_URL=/api/v1`.
8. Starts FastAPI on `http://127.0.0.1:8000`. FastAPI serves both the API and the built React interface.

### Linux options

| Option | Purpose |
| :--- | :--- |
| `--check-only` | Report missing software only. Do not change files or install packages. |
| `--skip-install` | Fail if software is missing instead of installing it. |
| `--skip-start` | Prepare everything, but do not start the server. |
| `--use-sqlite-fallback` | Preview only: use SQLite if MySQL cannot be started. |
| `--port 8080` | Use another web port (default 8000). |
| `--mysql-port 3307` | Use another MySQL port (default 3306). |
| `--bind-host 0.0.0.0` | Allow other computers on the network to connect. Default is local only. |
| `--db-name`, `--db-user`, `--db-password` | Set custom database name, application user, or password. |
| `--mysql-root-password "..."` | Root password when `sudo mysql` socket login is not available. |

Example:

```bash
sudo ./scripts/deploy-linux.sh --port 8080 --skip-start
```

### Start the server again later

```bash
cd backend
./.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Press `Ctrl+C` to stop the server. MySQL continues as a system service (`sudo systemctl status mysql` or `sudo systemctl status mysqld`).

---

## 4. Demo Accounts

These fictional accounts are created automatically on an empty database (`AUTO_SEED=true`):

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

Staff emails use the `@scholarpulse.edu` domain. Students use personal email addresses. Student roll numbers use the branch code and a serial number: `cs01`, `cs02`, `cs03` (Computer Science), `it01` (Information Technology), `ds01`, `ds02` (Data Science).

The login page has a Select Profile option with 3 categories: Student, Instructor, and Admin. Select one category, then type its email and password from the table above. The page does not fill the login details for you and does not show any category email.

Login and student sign-up require a CAPTCHA. Read the math question in the image and type the answer. Click the refresh button to get a new question.

**Important:** Change or remove all demo passwords before real use. Keep the generated `.env` files private and never push them to GitHub.

---

## 5. Verify the Installation

Run these checks after the script finishes:

1. Open `http://localhost:8000/api/v1/health`. You must see `"status": "ok"`.
2. Open `http://localhost:8000/docs`. The Swagger page must list endpoints under `/api/v1/...`.
3. Open `http://localhost:8000`. The ScholarPulse login page must load with a CAPTCHA image.
4. Sign in as each demo account:
   - Admin: open Users, Courses & Enrollment, System Logs, and Performance Reports.
   - Instructor: open My Courses, AI Question Studio, and Reports & Export.
   - Student: open Dashboard, Assessments, and Study Plan.
5. Confirm that a student cannot open an unenrolled course. Use `aarav.sharma@gmail.com`: the Applied Machine Learning (DS402) course is not in the student course list.

### Run the automated tests (optional)

```bash
cd backend
# Windows
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe tests\verify_e2e.py

# Linux
./.venv/bin/python -m pip install -r requirements-dev.txt
./.venv/bin/python -m pytest
./.venv/bin/python tests/verify_e2e.py
```

---

## 6. Step-by-Step Explanation for Officers (After Execution)

Use this sequence to explain the running application. Each step takes about one minute.

1. **What the script installed**
   - Say: "The deployment script checked this machine and installed only what was missing: Python 3.11+, Node.js 20+, and MySQL 8. The Python backend is FastAPI with SQLAlchemy, and the frontend is a React single-page application built with Vite."
   - Show `http://localhost:8000/api/v1/health` and explain that the API reports its version and database type.

2. **Secure configuration**
   - Explain that the script generated a strong random 96-character JWT secret and a random MySQL password, and saved them only in `backend/.env`.
   - Explain that the backend uses a MySQL application user with least privilege. It can read and write only the `learnanalytics_db` schema. It cannot drop databases, manage users, read server files, or get global privileges.
   - Mention the deployment scripts: `scripts/deploy-windows.ps1` and `scripts/deploy-linux.sh`.

3. **Clean directory structure**
   - Show the root folders: `backend/app` (API code), `backend/tests` (unit and end-to-end tests), `database` (schema), `frontend/src` (React pages and reusable components), `scripts` (deployment), `docs` (security and demo guides).

4. **Login, CAPTCHA, and account lockout**
   - Open the login page. Point out the CAPTCHA math image and refresh button. Each CAPTCHA is signed, expires after 5 minutes, and works only once.
   - Try a wrong password 5 times for one account. Show the message that the account is locked for 15 minutes. Explain that an Admin can unlock it from Users with the unlock icon.
   - Sign in as Admin (`admin@scholarpulse.edu` / `Admin@123`).

5. **Admin flow and least privilege**
   - Show Overview: student, instructor, course, and assessment totals come from SQL queries, not hardcoded values.
   - Show Users: role badges, active status, locked badge, and unlock button.
   - Show Courses & Enrollment: create a course, enroll or remove a student.
   - Show System Logs: INFO, WARNING, and ERROR entries, search and filters, log size, and the automatic purge setting (7 days by default).
   - Explain that every API route checks the JWT token and role. A student or instructor receives HTTP 403 on admin routes, and every protected route returns HTTP 401 without a token.

6. **Instructor, materials, and AI review gate**
   - Sign out and sign in as Instructor (`rajesh.kulkarni@scholarpulse.edu` / `Instructor@123`).
   - Open My Courses, upload a small PDF/TXT/MD or add a note, and show the extracted study text.
   - Open AI Question Studio. Select a topic or material, generate MCQs, and show that every AI question starts as Pending.
   - Open Assessments, try to publish an assessment with pending AI questions, and show the HTTP 400 warning. Approve all pending questions, then publish successfully. This proves the mandatory instructor review rule.
   - Point out that a second instructor (`meera.nair@scholarpulse.edu`) cannot open another instructor's course or approve their questions.

7. **Student exam rules**
   - Sign in as Student (`aarav.sharma@gmail.com` / `Student@123`).
   - Show My Courses: only the three enrolled courses appear. Explain that the DS402 course is hidden and direct API access returns HTTP 403.
   - Open a published assessment, answer a question, and refresh the page. The timer continues from the server value and the saved answer is restored.
   - Submit the assessment. Try to submit again or start again; the API returns HTTP 409.
   - Open the result before release: the score, answer key, and explanations are hidden. Explain that the instructor must release results first.

8. **Results release, analytics, and under-50% study plan**
   - Sign in again as Instructor and open Reports & Export or the assessment list. Release the results for that assessment.
   - Sign in again as Student. Open the result: score, topic breakdown, correct answers, and explanations are now visible. The Study Plan shows recommendations for topics below 50%, linked to real course materials.
   - Show the Admin or Instructor Reports & Export page and download the CSV. Explain that CSV cells are protected against spreadsheet formula injection.

9. **Logging, errors, and API quality**
   - Show the Admin System Logs page again. Point out login events, validation warnings, and role-denial warnings. Explain that old rotated log files are deleted automatically after the retention period, and that passwords and tokens are never written to logs.
   - Open a wrong API path or invalid request in the browser or Swagger. Show the clean JSON error with status 404, 405, 422, or 500, without internal stack traces.
   - Open `/docs` and show that all routes are under `/api/v1`. Old `/api/...` paths return 404.

10. **Tests and evidence**
    - Mention the test commands from Section 5. The test suite includes 51 tests for authentication, CAPTCHA, lockout, token revocation, RBAC, endpoint auth, input validation, security utilities, business rules, and logging.
    - Explain that the tests run against an isolated temporary SQLite database with CAPTCHA enabled, and that MySQL DDL compilation and deployment check mode were also verified.

11. **Next actions before real use**
    - Change demo passwords, set a real `GEMINI_API_KEY` if AI LLM output is wanted, and never commit `backend/.env` or `frontend/.env`.
    - For remote hosting, set `CORS_ORIGINS` to the real frontend URL and `VITE_API_URL` to the backend URL plus `/api/v1`.

---

## 7. Configuration Reference (`backend/.env`)

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `ENVIRONMENT` | `production` in deployed `.env` | Set `production` to enforce the strong JWT secret guard. |
| `DATABASE_URL` | MySQL URL | `mysql+pymysql://user:password@127.0.0.1:3306/learnanalytics_db` |
| `DB_SSL` | `false` | Set `true` for managed MySQL that needs TLS (TiDB Cloud, cloud MySQL) |
| `DB_SSL_CA` | blank | Optional CA certificate file path for TLS |
| `DB_SSL_VERIFY` | `true` | Set `false` only if the provider hostname cannot be verified |
| `JWT_SECRET_KEY` | Random per deployment | HMAC signing key. Must be 32+ characters. |
| `JWT_ACCESS_EXPIRE_MINUTES` | `30` | Access token lifetime. |
| `JWT_ISSUER`, `JWT_AUDIENCE` | `scholarpulse-api`, `scholarpulse-clients` | Token issuer and audience validation. |
| `BCRYPT_ROUNDS` | `12` | Password hashing cost. |
| `MAX_FAILED_LOGIN_ATTEMPTS` | `5` | Wrong passwords before lockout. |
| `ACCOUNT_LOCKOUT_MINUTES` | `15` | Lockout duration. |
| `ENFORCE_CAPTCHA` | `true` | CAPTCHA on login and student sign-up. |
| `CAPTCHA_TTL_SECONDS` | `300` | CAPTCHA lifetime. |
| `AUTH_RATE_LIMIT_PER_MIN` | `20` | Login/register requests per IP per minute. |
| `AI_RATE_LIMIT_PER_MIN` | `15` | AI generation requests per IP per minute. |
| `CORS_ORIGINS` | Local app URLs | Comma-separated allowed browser origins. |
| `LOG_DIR`, `LOG_RETENTION_DAYS` | `logs`, `7` | Log folder and auto-purge age. |
| `UPLOAD_DIR` | `uploads` | Upload storage folder. |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | blank, `gemini-2.0-flash` | Optional AI provider. |
| `AUTO_SEED` | `true` | Seed demo data on first start with an empty database. Existing data is kept. |

---

## 8. Troubleshooting

| Problem | What to do |
| :--- | :--- |
| `winget` is not available or install fails (Windows) | The script falls back to official python.org and nodejs.org installers. For MySQL it uses the portable ZIP; no `winget` is required. |
| MySQL does not start on port 3306 | Check that no other MySQL/MariaDB service uses the port. Use `-MysqlPort 3307` (Windows) or `--mysql-port 3307` (Linux), or stop the other service. |
| Root login failed during MySQL setup | Windows: pass `-MysqlRootPassword "..."`. Linux: run with `sudo` so socket authentication works, or pass `--mysql-root-password "..."`. |
| Python virtual environment creation fails on Linux | Install the venv package: `sudo apt-get install python3-venv` or `python3.12-venv`, then run again. |
| Frontend build fails | Delete `frontend/node_modules` and run the script again. Check that the Node version is 20 or newer with `node -v`. |
| Port 8000 is already in use | Use `-BackendPort 8080` or `--port 8080`, then open `http://localhost:8080`. |
| Login shows "CAPTCHA expired" or "already used" | Click the refresh icon next to the CAPTCHA image and enter the new answer. |
| Login shows "account is locked" | Wait 15 minutes, or sign in as Admin, open Users, and click the unlock icon for that account. |
| Page loads but API calls fail | Confirm the backend is running and open `/api/v1/health`. Check `CORS_ORIGINS` in `backend/.env` when the frontend runs on another origin. |
| Log in at `/admin/logs` shows no entries | Use the application first, then click Refresh. Logs are written in real time. |
| Live Render site resets users, exams, and results after a redeploy or idle time | Render Free has a temporary filesystem. Set `DATABASE_URL` to a managed MySQL database and `DB_SSL=true` in the Render Environment tab, then deploy again. See README Section 13. |

---

## 9. Clean Reinstall Notes

- Windows: stop the backend (`Ctrl+C`), delete `backend/.venv`, `frontend/node_modules`, and `frontend/dist`, then run the script again. Portable MySQL data is in `%LOCALAPPDATA%\ScholarPulse\mysql-data` (or `%ProgramData%\ScholarPulse\mysql-data`). Delete this folder only if you also want to remove all database data.
- Linux: delete `backend/.venv`, `frontend/node_modules`, and `frontend/dist`. To remove MySQL data, use your package manager or drop the `learnanalytics_db` database. Container or cloud databases may need separate cleanup.