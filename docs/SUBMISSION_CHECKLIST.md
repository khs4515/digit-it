# Recruitment Submission & 15-Minute Demo Guide

Use this checklist right before submitting your DIGIT IT assignment on or before **Sunday, 27 December 2026 | 11:59 PM IST**.

## Pre-Submission Checklist
- [ ] Update **Full Name**, **Roll Number**, GitHub repo URL, live URL and demo video link in `README.md`.
- [ ] Verify `.env` files, databases, logs and API keys are **not** committed (`git status` must never show `.env`; see `.gitignore`).
- [ ] Push code to a **private** GitHub repo during development, then switch to **Public** before submitting (confirm `.env` files, databases, logs and uploads are excluded).
- [ ] In production/deployed `.env`, set a strong random `JWT_SECRET_KEY` (32+ chars), `DATABASE_URL` (MySQL 8 with least-privilege user), `CORS_ORIGINS` (frontend URL), `ENVIRONMENT=production`, and `VITE_API_URL` (backend URL + `/api/v1`).
- [ ] Deploy MySQL 8.0, FastAPI backend, and React frontend (or run `scripts/deploy-windows.ps1` / `scripts/deploy-linux.sh` on the host); verify `/api/v1/health` returns `"status": "ok"`.
- [ ] Test all 3 demo accounts on the live URL. Login needs the CAPTCHA answer:
  - Admin: `admin@scholarpulse.edu` / `Admin@123`
  - Instructor: `instructor@scholarpulse.edu` / `Instructor@123`
  - Student: `student@scholarpulse.edu` / `Student@123`
- [ ] Show account lockout (5 wrong passwords -> 423 locked) and Admin unlock from **Users**.
- [ ] Show **System Logs** page with INFO/WARNING/ERROR entries and purge button.
- [ ] Add live URL and demo video link to `README.md` and the submission form.
- [ ] Keep the deployed app running throughout the evaluation period.
- [ ] Test on the deployed URL: CAPTCHA works, AI generation works without an API key (built-in fallback), results stay hidden until release, duplicate submit returns 409, and a weak password is rejected on sign-up.
- [ ] Run from `backend/`: `python -m pytest` (51 tests) and `python tests/verify_e2e.py` (10 suites); run `npm run build` in `frontend/` once more before pushing.
- [ ] Run `docs/OFFICER_DEMO_GUIDE.md` steps once end-to-end as practice.

## Recommended 15-Minute Video Demo Structure (with Audio Narration)
1. **0:00 – 1:30 | Intro & Architecture:** Objective, stack (React + FastAPI + MySQL 8), clean folder structure (`backend/app`, `backend/tests`, `database`, `frontend/src`, `scripts`, `docs`), and `database/schema.sql` constraints.
2. **1:30 – 3:30 | Admin Flow & Hardening:** Log in as Admin (solve CAPTCHA), show global KPIs from SQL, create/filter a user, show locked badge/unlock, manage course enrollments, open **System Logs** and explain INFO/WARNING/ERROR + auto-purge.
3. **3:30 – 7:00 | Instructor & AI Studio:** Upload a note/material, open AI Question Studio, generate MCQs from the material, try clicking **Publish** while pending (show HTTP 400 guard), edit one question, approve all, and publish. Mention another instructor cannot touch this course.
4. **7:00 – 10:30 | Student Exam & Business Rules:** Log in as Student, show only enrolled courses (DS402 hidden), open `MySQL Transactions & Indexing Quiz`, answer one question, **refresh the browser** to prove timer & answer persist, submit, show duplicate submit blocked (409), show **hidden answers** rule.
5. **10:30 – 12:30 | Release Results & `<50%` Recommendations:** Switch to Instructor, click **Release Results**, switch back to Student to reveal graded answer key, topic breakdown, and automatic `<50%` study plan linked to real notes. Explain password-reset token revocation if asked.
6. **12:30 – 14:30 | Reports, API v1 & Code Walkthrough:** Export CSV report (mention formula-injection protection), open `/docs` to show `/api/v1` versioning, briefly walk through `auth.py`, `security.py` (CAPTCHA/lockout), `logging_config.py`, `ai_service.py` (Gemini + Zero-Key fallback), and `attempt_router.py`.
7. **14:30 – 15:00 | Wrap-up:** Mention tests (51 pytest + 10 e2e suites), deployment scripts, assumptions, known limitations, and thank the reviewers.
