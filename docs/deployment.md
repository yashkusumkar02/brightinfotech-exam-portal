# Deployment Guide (Vercel + Render + Supabase)

## Free-Tier MVP vs Paid / Usage-Based Services

| Service | Free Tier Suitability | Limitations & Paid Requirements |
|---|---|---|
| **Vercel (Frontend)** | Free Hobby tier works well for React/Vite SPA | Commercial/high-bandwidth institutes may require Vercel Pro (\$20/mo). |
| **Render (Backend)** | Free Web Service works for MVP testing | Free instances sleep after 15m inactivity (cold start ~30-50s during exams). **Upgrade to Render Starter (\$7/mo)** for live exams so timers/autosaves never hit cold starts. |
| **Supabase (PostgreSQL)** | Free tier (500 MB DB, 2 projects) | Pauses after 7 days of inactivity on free tier; Pro (\$25/mo) removes pausing and adds daily backups. |
| **Judge0 CE (Code Execution)** | RapidAPI Basic free tier (~50 req/day) | **Paid plan or self-hosted Docker `sandbox/` required** for classes where 30+ students run code multiple times. You can deploy `sandbox/Dockerfile` on Render/Fly.io and set `SANDBOX_MODE=remote_sandbox`. |
| **LLM API (OpenAI / Gemini)** | Gemini offers a limited free tier; OpenAI is pay-as-you-go | Usage-based API charges apply per question generation call. |
| **Resend (Email)** | Free tier (3,000 emails/month, 100/day) | Requires verifying your custom sending domain (`EMAIL_FROM`); otherwise use manual copy fallback in the Admin modal. |

---

## Step 1: Supabase Database Setup
1. Create a new Supabase project.
2. Open **SQL Editor** in Supabase and run `database/migrations/001_schema.sql`.
3. Run `database/migrations/002_rls_policies.sql`.
4. Run `database/seed/seed_admin.sql`.
5. Copy the **Transaction Pooler** Postgres URI (`postgresql+psycopg://...`) from Supabase Project Settings -> Database.

## Step 2: Backend Deployment (Render)
1. Push repository to GitHub (ensure `.env` is ignored).
2. In Render, click **New Blueprint** and select `render.yaml` (or create a Web Service pointing to `backend/`).
3. Configure environment variables in Render:
   - `APP_ENV=production`
   - `DATABASE_URL=<your-supabase-postgres-uri>`
   - `JWT_SECRET_KEY=<32+ char random secret>`
   - `ACCESS_CODE_HMAC_SECRET=<32+ char random secret>`
   - `FRONTEND_URL=https://your-portal.vercel.app`
   - `CORS_ORIGINS=https://your-portal.vercel.app`
   - `AI_PROVIDER`, `AI_API_KEY`, `AI_MODEL`
   - `SANDBOX_MODE=judge0` (and `JUDGE0_API_URL`, `JUDGE0_API_KEY`) or `remote_sandbox`
   - `RESEND_API_KEY`, `EMAIL_FROM`
4. Create the initial Admin account using Render Shell:
   ```bash
   python scripts/seed_admin.py --email admin@yourdomain.com --name "Institute Admin"
   ```
5. Verify health check: `GET https://<your-render-service>.onrender.com/health`.

## Step 3: Frontend Deployment (Vercel)
1. Import the repository into Vercel and set **Root Directory** to `frontend`.
2. `frontend/vercel.json` automatically configures SPA routing.
3. Add Environment Variable:
   - `VITE_API_BASE_URL=https://<your-render-service>.onrender.com/api/v1`
4. Deploy and test Admin Login (`/admin/login`) and Student Login (`/login`).
