# Complete Laptop Setup, Connection & Verification Guide

**Project:** BrightInfoTech – AI-Powered Python Examination Portal  
**Folder:** `C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal`

This guide walks you step-by-step through setting up, connecting (including **Google Gemini API**), running, and verifying the entire platform on your Windows laptop.

---

## 1. Prerequisites Check on Your Laptop

Open **PowerShell** and run:

```powershell
cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal
.\check-setup.ps1
```

Or check manually:

```powershell
node --version      # Should be v18+ (verified on v26.13.0)
pnpm --version      # Should be v9+ (or use npm)
```

> **Note:** On Windows, `python` in WindowsApps can point to the Microsoft Store stub. The backend virtual environment (`backend\.venv`) is already configured using Python 3.10.11, so always use `backend\.venv\Scripts\python.exe` when running backend commands.

---

## 2. How to Get & Connect Your Grok API Key

1. Get an API key from **xAI Console** (`https://console.x.ai`, starts with `xai-...`) or **Groq Console** (`https://console.groq.com`, starts with `gsk_...`).
2. Copy the key. **You do NOT put this key in `.env`** — you upload or paste it securely on the **Admin Dashboard -> Settings** page after starting the app (it is encrypted server-side in the database and never exposed back to the browser).
3. Create `.env` (or `backend\.env`) by copying `.env.example`:

```powershell
cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal
copy .env.example .env
```

4. Open `.env` in any editor (e.g., Notepad / VS Code) and confirm these lines:

```env
# --- Security Keys (generate strong random values below) ---
JWT_SECRET_KEY=paste-a-random-32-plus-char-secret-here
ACCESS_CODE_HMAC_SECRET=paste-another-random-32-plus-char-secret-here

# --- Database (SQLite works immediately on your laptop with zero extra install) ---
DATABASE_URL=sqlite:///./brightinfotech_local.db

# --- Grok AI Defaults (API key is uploaded via Admin -> Settings UI) ---
AI_PROVIDER=grok
AI_MODEL=grok-4.7

# --- Local Isolated Python Sandbox (runs Python 3 code safely on your laptop) ---
SANDBOX_MODE=local_isolated

# --- Frontend URL & CORS ---
FRONTEND_URL=http://localhost:5173
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

### Generate Strong Random Secrets in One Command

Run this in PowerShell to generate two random secrets you can paste into `JWT_SECRET_KEY` and `ACCESS_CODE_HMAC_SECRET`:

```powershell
cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal\backend
.venv\Scripts\python.exe -c "import secrets; print('JWT_SECRET_KEY=' + secrets.token_urlsafe(36)); print('ACCESS_CODE_HMAC_SECRET=' + secrets.token_urlsafe(36))"
```

### Optional Connections (Can Be Left Blank for Local Laptop Testing)

- **Email (`RESEND_API_KEY`)**: Leave blank on your laptop if you don't have a verified domain yet. The portal automatically uses **Manual Copy Fallback** so you can copy every student's exam link and unique access code directly from the Admin dashboard.
- **PostgreSQL / Supabase (`DATABASE_URL`)**: Leave `sqlite:///./brightinfotech_local.db` for local laptop use. When moving to cloud hosting, replace `DATABASE_URL` with your Supabase Postgres URI and run `database/migrations/001_schema.sql` + `002_rls_policies.sql`.

---

## 3. Install Dependencies (If Running on a Fresh Machine)

If you move this folder to another laptop, install dependencies once:

```powershell
# Backend
cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal\backend
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements-dev.txt

# Frontend
cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal\frontend
pnpm install
```

*(On your current laptop, both `backend\.venv` and `frontend\node_modules` are already installed.)*

---

## 4. Create Your Admin Account (First-Time Setup)

Run this once to create your Admin login in the local database:

```powershell
cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal\backend
.venv\Scripts\python.exe scripts\seed_admin.py --email admin@brightinfotech.com --name "BrightInfoTech Admin"
```

It will securely prompt you to enter an Admin password (minimum 8 characters).

---

## 5. How to Run the Application (Two Terminals)

You need **two PowerShell windows** running side by side:

### Terminal 1 — Start FastAPI Backend (Port `8000`)

```powershell
cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal\backend
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Wait until you see: `Uvicorn running on http://127.0.0.1:8000`.

### Terminal 2 — Start React + Vite Frontend (Port `5173`)

```powershell
cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal\frontend
pnpm dev
```

*(Optional)* If you change the backend port or deploy it remotely, create `frontend\.env` with `VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1`. By default the frontend already targets `http://localhost:8000/api/v1`.

---

## 6. How to Connect & What to Check (Verification Checklist)

Follow these checks in order to confirm every layer is working on your laptop:

| # | Check | How to Test | Expected Result |
|---|---|---|---|
| 1 | **Backend Health** | Open `http://localhost:8000/health` in your browser | `{"status":"healthy","service":"BrightInfoTech Python Examination Portal","env":"development"}` |
| 2 | **API Docs** | Open `http://localhost:8000/docs` | FastAPI Swagger UI loads all endpoints |
| 3 | **Admin Login** | Open `http://localhost:5173/admin/login` and sign in with your seeded Admin email & password | Redirects to `/admin/overview` |
| 4 | **Grok API Key Upload & Test** | Go to **Settings** -> paste or upload your Grok API key -> click **Save & Test Connection** | Encrypts key in DB, performs a minimal live text-generation check, and displays `"Connected (Verified)"` |
| 5 | **AI Question Generation** | Go to **AI Question Gen** -> click **Generate Questions for Review** -> **Approve & Save All to Bank** | Generates structured JSON Python questions and saves them to **Question Bank** |
| 6 | **Student & Batch Flow** | Go to **Batches** -> create a batch -> **Students** -> add a student (copy username & temp password) | Student appears in table |
| 7 | **Exam & Access Code** | **Examinations** -> **Create Exam** -> **Allocate Papers** -> **Go Live** -> **Invitations & Codes** | Copy the student's exam link & access code (e.g. `BIT-XXXX-XXXX`) |
| 8 | **Student Exam + Monaco + Camera** | Open an **Incognito/Private** browser window -> `http://localhost:5173/login` -> sign in as student -> open exam -> **Enable Camera Preview** -> enter Access Code -> **Start Examination Now** | Browser asks ONLY for Camera permission (never microphone); Monaco Python editor runs code via **Run Code** and scores via **Submit Answer** |
| 9 | **Results & PDF** | Submit the exam -> in Admin **Results & Analytics**, click the exam pill to **Release** -> click **PDF** | Downloads a formatted BrightInfoTech PDF report |

---

## 7. Run Automated Tests Anytime

### Backend Tests (Pytest)
```powershell
cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal\backend
.venv\Scripts\python.exe -m pytest -v
```

### Frontend Tests & Production Build
```powershell
cd C:\Users\deeep\.gemini\antigravity\scratch\brightinfotech-exam-portal\frontend
pnpm test
pnpm run build
```

---

## 8. Common Troubleshooting on Windows Laptops

1. **`No AI API key is configured`**
   - Open **Admin Dashboard -> Settings**, paste your Grok API key (or upload a `.txt` key file), and click **Save & Test Connection**.
2. **Grok / AI returns `404`, `401`, `429`, or `503` error**
   - Make sure **AI Provider** matches your key (`xAI Grok` for `xai-...` with model `grok-4.7`, or `Groq` for `gsk_...` with model `llama-3.3-70b-versatile`) in **Admin Settings**.
   - `401`/`403` means your API key is invalid or lacks permission; `429` means rate-limit/quota exceeded; `503` triggers automatic exponential backoff with jitter and indicates temporary upstream unavailability if all retries fail.
3. **CORS error in browser console**
   - Make sure you open the frontend via `http://localhost:5173` (matching `CORS_ORIGINS` in `backend\.env`), not a random LAN IP unless added to `CORS_ORIGINS`.
4. **Camera preview blocked on laptop**
   - Close Zoom/Teams/OBS if another app holds the webcam lock, and ensure browser site permissions allow Camera on `http://localhost:5173`.
5. **Port `8000` or `5173` already in use**
   - Find and stop the existing process or run uvicorn on `--port 8001` and set `VITE_API_BASE_URL=http://localhost:8001/api/v1` in `frontend\.env`.
