# BrightInfoTech Python Examination Portal — Free Hosting Deployment Guide

Architecture:
- **Frontend**: Vercel (`frontend/`)
- **Backend API**: Render Web Service (`backend/`)
- **Database**: Supabase PostgreSQL
- **Optional Python Sandbox**: Judge0 CE API (`SANDBOX_MODE=judge0`) or separate Docker Sandbox (`sandbox/` + `SANDBOX_MODE=remote_sandbox`)

---

## 1. Prerequisites & Pre-Deployment Blockers

Before deploying on free tiers, verify the following:

1. **No Local SQLite in Production**:
   - `APP_ENV=production` explicitly rejects `sqlite://` URLs at startup in `backend/app/core/config.py`. Render's free container disk is ephemeral and resets on every deploy or sleep cycle.
2. **Code Execution Mode (`SANDBOX_MODE`)**:
   - Untrusted student code never uses `eval()`/`exec()` in FastAPI (`backend/app/code_execution/sandbox.py`).
   - Recommended on Render Free Tier: `SANDBOX_MODE=judge0` with `JUDGE0_API_KEY` (or a separate Docker container deploying `sandbox/Dockerfile` with `SANDBOX_MODE=remote_sandbox`).
   - `local_isolated` works via isolated child `python -I -B` subprocesses if needed for small tests, **but** shares Render's 512 MB RAM container.
3. **Render Free-Tier Sleep & Background AI Generation**:
   - Render Free Web Services sleep after 15 minutes of idle traffic (~30-60s cold start) and interrupt in-process `threading.Thread` jobs on restart/redeploy.
   - Always run **Generate Question Bank / Pre-Generate Papers** (`Admin → Exams → Prepare Papers`) before exam time. If a job stops mid-way, use **Generate Missing Questions** or **Retry Failed Categories** — already validated questions remain preserved in Supabase.
4. **Connection Pooling (`DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=10`)**:
   - Supabase Free Tier limits concurrent DB connections. Keep `DB_POOL_SIZE=5` and `DB_MAX_OVERFLOW=10`, and prefer Supabase's **Transaction Pooler** (`port 6543`, `?sslmode=require`) or **Session Pooler** (`port 5432`).

---

## 2. Step 1 — Set Up Supabase PostgreSQL & Schema

1. Create a new project on [Supabase](https://supabase.com/).
2. Copy the PostgreSQL connection string from **Project Settings → Database → Connection String**:
   ```text
   postgresql+psycopg://postgres.<project-ref>:<DB_PASSWORD>@aws-0-<region>.pooler.supabase.com:6543/postgres?sslmode=require
   ```
   *(The backend automatically normalizes `postgres://` or `postgresql://` to `postgresql+psycopg://` and enables `sslmode=require` + PgBouncer compatibility.)*
3. **Option A (Automatic ORM Bootstrap)**: Starting the FastAPI backend once runs `init_db()` (`Base.metadata.create_all` + additive `_ensure_columns`), creating all 28 tables and columns automatically.
4. **Option B (SQL Migrations)**: Run `database/migrations/001_schema.sql` through `database/migrations/009_recovery_tab_policy_results.sql` in the Supabase SQL Editor.

### Migrate Existing Local SQLite Data (`brightinfotech_local.db`)

To preserve existing students, batches, exams, questions, access codes, attempts, answers, and result reports from local SQLite:

```bash
cd backend
.\.venv\Scripts\python.exe scripts\migrate_sqlite_to_postgres.py --sqlite-path ./brightinfotech_local.db --postgres-url "postgresql+psycopg://postgres.<project-ref>:<PASSWORD>@aws-0-<region>.pooler.supabase.com:6543/postgres?sslmode=require" --dry-run
# If dry-run counts match, run without --dry-run:
.\.venv\Scripts\python.exe scripts\migrate_sqlite_to_postgres.py --sqlite-path ./brightinfotech_local.db --postgres-url "postgresql+psycopg://postgres.<project-ref>:<PASSWORD>@aws-0-<region>.pooler.supabase.com:6543/postgres?sslmode=require"
```

> **Important**: If you migrate encrypted AI provider keys from `brightinfotech_local.db`, keep the same `JWT_SECRET_KEY` and `ACCESS_CODE_HMAC_SECRET` — otherwise re-enter API keys in **Admin → Settings → AI Providers** after deploying.

---

## 3. Step 2 — Push Source Code to GitHub

Confirm `.gitignore` excludes `.env`, `*.db`, `backend/.venv/`, and `frontend/dist/`.

```bash
git status
git add .
git commit -m "Prepare BrightInfoTech portal for Vercel, Render, and Supabase deployment"
git push origin main
```

---

## 4. Step 3 — Deploy Backend to Render (Free Tier)

Either click **New → Blueprint** on [Render](https://render.com/) using `render.yaml`, or create a **Web Service** manually:

- **Root Directory**: `backend`
- **Runtime**: Python 3
- **Build Command**: `pip install -r requirements.txt`
- **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'`
- **Health Check Path**: `/health`

### Required Render Environment Variables

| Variable | Value / Notes |
| --- | --- |
| `APP_ENV` | `production` |
| `APP_TIMEZONE` | `Asia/Kolkata` |
| `DEBUG` | `false` |
| `DATABASE_URL` | Your Supabase PostgreSQL URL (`?sslmode=require`) |
| `DB_POOL_SIZE` | `5` |
| `DB_MAX_OVERFLOW` | `10` |
| `JWT_SECRET_KEY` | Strong random secret (`>= 32` chars) |
| `ACCESS_CODE_HMAC_SECRET` | Strong random secret (`>= 32` chars) |
| `INITIAL_ADMIN_EMAIL` | Your production admin email |
| `INITIAL_ADMIN_PASSWORD` | Strong production admin password |
| `INITIAL_ADMIN_NAME` | `BrightInfoTech Admin` |
| `FRONTEND_URL` | `https://<your-vercel-domain>.vercel.app` |
| `CORS_ORIGINS` | `https://<your-vercel-domain>.vercel.app` (comma-separated if custom domains) |
| `SANDBOX_MODE` | `judge0` (recommended) or `remote_sandbox` |
| `JUDGE0_API_URL` | `https://judge0-ce.p.rapidapi.com` (if using `judge0`) |
| `JUDGE0_API_KEY` | Your RapidAPI Judge0 key (if using `judge0`) |

Wait for Render to report **Live** and verify `https://<your-render-service>.onrender.com/health` returns `{"status":"healthy", ...}`.

---

## 5. Step 4 — Deploy Frontend to Vercel (Free Tier)

1. Import your GitHub repository on [Vercel](https://vercel.com/).
2. Configure **Project Settings**:
   - **Root Directory**: `frontend`
   - **Framework Preset**: Vite
   - **Build Command**: `npm run build` (runs `tsc -b && vite build`)
   - **Output Directory**: `dist`
   - SPA routing rewrite (`/(.*) -> /index.html`) is already configured in `frontend/vercel.json`.
3. Add **Environment Variable** (required before build):
   - `VITE_API_BASE_URL` = `https://<your-render-service>.onrender.com/api/v1`
4. Deploy, copy your Vercel URL (e.g. `https://brightinfotech-exam.vercel.app`), and ensure `FRONTEND_URL` and `CORS_ORIGINS` on Render match it exactly (no trailing slash).

---

## 6. Post-Deployment Checklist

1. Open `https://<your-vercel-domain>/admin/login` and sign in with `INITIAL_ADMIN_EMAIL` / `INITIAL_ADMIN_PASSWORD`.
2. Go to **Admin → Settings → AI Providers**, enter your Groq / OpenRouter / Gemini / Grok / OpenAI API key, and click **Test Connection**.
3. Create a test exam, generate question bank, download Excel access codes, and verify:
   - Student pre-check camera preview works over HTTPS (`vercel.app` provides HTTPS required by `navigator.mediaDevices.getUserMedia`).
   - Run Code executes via Judge0 / remote sandbox.
   - 1st tab switch triggers Final Warning; 2nd tab switch ends & auto-submits exam.
   - Publish Results unlocks the full Scorecard & PDF export on the student portal.
