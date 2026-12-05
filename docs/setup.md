# Local Development Setup Guide

## Prerequisites
- Python 3.10+ (with `uv` or `pip`)
- Node.js 18+ and `pnpm` (or `npm`)

## 1. Environment Variables
Copy `.env.example` to `.env` in `backend/` (and optionally `.env` in `frontend/`):

```powershell
copy .env.example backend\.env
```

Edit `backend\.env` and set `JWT_SECRET_KEY`, `ACCESS_CODE_HMAC_SECRET`, and (optionally) `AI_API_KEY`, `RESEND_API_KEY`, and `JUDGE0_API_KEY`.
For local MVP testing without external Postgres, `DATABASE_URL=sqlite:///./brightinfotech_local.db` works out of the box.

## 2. Backend Setup

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
```

Create your initial Admin account securely:

```powershell
python scripts/seed_admin.py --email admin@brightinfotech.com --name "BrightInfoTech Admin"
```

Start the FastAPI server:

```powershell
uvicorn app.main:app --reload --port 8000
```

## 3. Frontend Setup

```powershell
cd frontend
pnpm install
pnpm dev
```

Open:
- Student Portal: `http://localhost:5173/login`
- Admin Portal: `http://localhost:5173/admin/login`

## 4. Running Tests

```powershell
cd backend
.venv\Scripts\python.exe -m pytest -v

cd ..\frontend
pnpm test
pnpm run build
```
