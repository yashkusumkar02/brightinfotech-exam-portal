# BrightInfoTech – AI-Powered Python Examination Portal

Production-oriented online Python examination platform built for **BrightInfoTech**, featuring separate Admin and Student portals, AI syllabus-based question generation, unique per-student question papers, an integrated Monaco Python IDE, isolated code execution, automated MCQ & weighted coding evaluation, webcam monitoring (no microphone), transactional email invitations, and downloadable PDF result reports.

## Key Features

- **Strict Role Separation**: Admin-only account creation for students (public registration disabled), separate login portals (`/admin/login` and `/login`), and JWT RBAC enforcement.
- **AI Syllabus Question Generator**: Paste a syllabus prompt from ChatGPT or configure parameters manually, validate strict JSON schema, review/edit/regenerate questions, and approve into the reusable Question Bank.
- **Unique Student Papers**: Deterministic paper allocation per `(exam_id, student_id)` balancing topics & difficulty, randomizing question and MCQ option order, and alerting Admin if the Question Bank has insufficient unique questions.
- **Monaco Python IDE & Isolated Sandbox**: Students write Python 3 code with syntax highlighting, provide `stdin` for `input()`, run code safely via Judge0 or an isolated container/subprocess sandbox (never `exec()`/`eval()` in FastAPI), and get evaluated against public & hidden weighted test cases.
- **Proctoring & Server-Side Timer**: Live video-only webcam preview (microphone is never requested), tab/visibility/fullscreen event logging, server-synced countdown timer, autosave, and automatic submission on expiry.
- **Invitations & PDF Reports**: Individual cryptographic access codes (stored strictly hashed), Resend HTML email invitations with one-click manual copy fallback, and ReportLab PDF result sheets.

## Documentation

- [Beginner's Complete Setup, Supabase & Exam Workflow Guide](BEGINNER_COMPLETE_GUIDE.md)
- [Full Laptop Setup, Gemini API & Verification Guide](FULL_LAPTOP_SETUP.md)
- [Architecture Overview](docs/architecture.md)
- [Local Setup Guide](docs/setup.md)
- [Deployment Guide (Vercel, Render, Supabase)](docs/deployment.md)
- [Admin & Student User Guide](docs/user-guide.md)
- [Security Architecture](docs/security.md)
