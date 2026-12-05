# System Architecture

## Components

1. **Frontend (`frontend/`)**
   - React 18 + TypeScript + Vite + Tailwind CSS
   - Monaco Editor (`@monaco-editor/react`) for Python 3 coding questions
   - Strict route separation between `/admin/*` and `/student/*`

2. **Backend (`backend/`)**
   - FastAPI + Pydantic v2 + SQLAlchemy 2.0 + ReportLab
   - Modules:
     - `app/api/`: REST endpoints for auth, admin management, questions/AI, exams/results, and student exam execution
     - `app/ai/`: ChatGPT prompt parser, multi-provider LLM client, strict Pydantic JSON validation
     - `app/exam_engine/`: Deterministic unique paper allocator, MCQ/coding evaluator, PDF report builder
     - `app/code_execution/`: Isolated sandbox dispatcher (`judge0`, `remote_sandbox`, `local_isolated`)
     - `app/email/`: Resend transactional email client with HTML template & manual copy fallback
     - `app/security/`: Bcrypt hashing, JWT RBAC, HMAC-SHA256 access code hashing, sliding-window rate limiter

3. **Sandbox Microservice (`sandbox/`)**
   - Standalone Dockerized FastAPI runner (`runner.py`) with non-root user, `python -I`, `RLIMIT_AS`, `RLIMIT_CPU`, `RLIMIT_NPROC`, and stripped environment variables.

4. **Database (`database/`)**
   - 17-table relational schema for Supabase PostgreSQL with Row Level Security (RLS) policies and indexes.
